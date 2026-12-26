# Offline held-out preparation: no API calls.
import json, re, math, subprocess
from pathlib import Path, PurePosixPath
from collections import defaultdict, Counter
from functools import lru_cache
project_path = Path.cwd()
if not (project_path / 'outputs' / 'processed_prs.jsonl').exists():
    project_path = project_path.parent
output_path = project_path / 'outputs'
repository_cache = project_path / 'repository_cache'
assert (output_path / 'processed_prs.jsonl').exists(), 'Open the project folder in VS Code first'


def get_repository_files(pr):

    repo_name = pr["repo"].split("/")[-1]
    repo_path = repository_cache / repo_name
    base_commit = pr["base_commit"]

    result = subprocess.run(
        [
            "git", "-C", str(repo_path),
            "ls-tree", "-r", "--name-only",
            base_commit
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60
    )

    if result.returncode != 0:
        raise RuntimeError(result.stderr)

    all_files = result.stdout.splitlines()

    changed_files = []

    for file in pr["files"]:
        changed_files.append(file["path"])

    allowed_types = [
        ".py", ".rst", ".md", ".txt",
        ".json", ".yaml", ".yml",
        ".toml", ".cfg", ".ini",
        ".c", ".h", ".cpp", ".pyx",
        ".html", ".js", ".css"
    ]

    candidate_files = []

    for file in all_files:

        if file in changed_files:
            continue

        if Path(file).suffix.lower() in allowed_types:
            candidate_files.append(file)

    return candidate_files

def get_historical_content(pr, file_path):

    repo_name = pr["repo"].split("/")[-1]
    repo_path = repository_cache / repo_name
    base_commit = pr["base_commit"]

    result = subprocess.run(
        [
            "git", "-C", str(repo_path),
            "show",
            base_commit + ":" + file_path
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=120
    )

    if result.returncode != 0:
        raise RuntimeError(result.stderr)

    return result.stdout

def rank_repository_files(pr, candidates):

    changed_files = []
    diff_text = ""

    for file in pr["files"]:

        changed_files.append(file["path"])

        for patch in file["patches"]:
            diff_text += patch["patch"] + "\n"

    ranked_files = []

    for candidate in candidates:

        candidate_path = PurePosixPath(candidate)
        candidate_name = candidate_path.stem.lower()

        candidate_words = set(
            re.findall(r"[a-z0-9]+", candidate_name)
        )

        score = 0

        for changed_file in changed_files:

            changed_path = PurePosixPath(changed_file)
            changed_name = changed_path.stem.lower()

            changed_words = set(
                re.findall(r"[a-z0-9]+", changed_name)
            )

            current_score = 0

            # Same directory
            if candidate_path.parent == changed_path.parent:
                current_score += 5

            # Matching filename keywords
            common_words = candidate_words & changed_words

            current_score += len(common_words) * 3

            # Same file extension
            if candidate_path.suffix == changed_path.suffix:
                current_score += 2

            # Keep the strongest match
            if current_score > score:
                score = current_score

        # Check filename references in the diff
        if len(candidate_name) >= 4:

            pattern = r"\b" + re.escape(candidate_name) + r"\b"

            if re.search(pattern, diff_text.lower()):
                score += 10

        if score > 0:

            ranked_files.append({
                "file_path": candidate,
                "score": score
            })

    ranked_files.sort(
        key=lambda file: (-file["score"], file["file_path"])
    )

    return ranked_files

def split_into_chunks(content, chunk_size=30):

    lines = content.splitlines(keepends=True)
    chunks = []

    for start in range(0, len(lines), chunk_size):

        end = min(start + chunk_size, len(lines))
        chunk_text = "".join(lines[start:end])

        if chunk_text.strip():

            chunks.append({
                "start_line": start + 1,
                "end_line": end,
                "content": chunk_text,
                "characters": len(chunk_text)
            })

    return chunks

def retrieve_repository_chunks(pr, ranked_files, top_k=5):

    repository_chunks = []
    failed_files = []

    for file in ranked_files[:top_k]:

        file_path = file["file_path"]

        try:

            content = get_historical_content(pr, file_path)

            chunks = split_into_chunks(content)

            for index, chunk in enumerate(chunks):

                chunk["file_path"] = file_path
                chunk["chunk_id"] = index + 1
                chunk["file_score"] = file["score"]

                repository_chunks.append(chunk)

        except (RuntimeError, OSError,
                subprocess.TimeoutExpired) as error:

            failed_files.append(file_path)
            print("Failed:", file_path)
            print(error)

    return repository_chunks, failed_files

stop_words = {
    "self", "none", "true", "false", "return",
    "import", "from", "class", "print", "with",
    "this", "that", "have", "will", "your",
    "file", "files", "line", "lines", "diff"
}

def get_keywords(text):

    words = re.findall(
        r"[a-zA-Z_][a-zA-Z0-9_]*",
        text.lower()
    )

    keywords = set()

    for word in words:

        if len(word) >= 4 and word not in stop_words:
            keywords.add(word)

    return keywords

def rank_repository_chunks(pr, chunks):

    diff_text = ""
    changed_names = set()

    for file in pr["files"]:

        name = PurePosixPath(file["path"]).stem.lower()

        if len(name) >= 4:
            changed_names.add(name)

        for patch in file["patches"]:
            diff_text += patch["patch"] + "\n"

    diff_keywords = get_keywords(diff_text)

    ranked_chunks = []

    for chunk in chunks:

        chunk_keywords = get_keywords(chunk["content"])

        common_words = diff_keywords & chunk_keywords

        keyword_score = min(len(common_words) * 2, 20)

        reference_score = 0

        for name in changed_names:

            pattern = r"\b" + re.escape(name) + r"\b"

            if re.search(pattern, chunk["content"].lower()):
                reference_score += 5

        final_score = (
            chunk["file_score"]
            + keyword_score
            + reference_score
        )

        new_chunk = chunk.copy()

        new_chunk["keyword_score"] = keyword_score
        new_chunk["reference_score"] = reference_score
        new_chunk["final_score"] = final_score
        new_chunk["matched_keywords"] = sorted(common_words)

        ranked_chunks.append(new_chunk)

    ranked_chunks.sort(
        key=lambda chunk: (
            -chunk["final_score"],
            chunk["file_path"],
            chunk["chunk_id"]
        )
    )

    return ranked_chunks

def get_diff_size(pr):

    total = 0

    for file in pr["files"]:
        for patch in file["patches"]:
            total += len(patch["patch"])

    return total

def calculate_adaptive_budget(pr, total_budget=10000):

    diff_size = get_diff_size(pr)

    if diff_size <= 3000:
        category = "Small"
        diff_budget = int(total_budget * 0.5)

    elif diff_size <= 7000:
        category = "Medium"
        diff_budget = int(total_budget * 0.7)

    else:
        category = "Large"
        diff_budget = total_budget

    return {
        "category": category,
        "diff_size": diff_size,
        "total_budget": total_budget,
        "diff_budget": diff_budget,
        "repository_budget": total_budget - diff_budget
    }

def select_repository_chunks(chunks, budget):

    selected_chunks = []
    used = 0

    for chunk in chunks:

        context = (
            f"FILE: {chunk['file_path']}\n"
            f"LINES: {chunk['start_line']}-"
            f"{chunk['end_line']}\n"
            f"{chunk['content']}\n"
        )

        size = len(context)

        if used + size <= budget:

            selected = chunk.copy()
            selected["formatted_content"] = context
            selected["formatted_characters"] = size

            selected_chunks.append(selected)
            used += size

    return selected_chunks, used

def build_baseline_context(
    pr, strategy, total_budget=10000
):

    # Define the initial allocation
    if strategy == "diff_only":

        diff_budget = total_budget

    elif strategy == "fixed_balanced":

        diff_budget = int(total_budget * 0.7)

    elif strategy == "diff_first":

        diff_budget = total_budget

    else:

        raise ValueError("Unknown strategy")


    # Select diff context
    diff_context = build_file_balanced_context(
        pr,
        character_budget=diff_budget
    )

    diff_used = diff_context["used_characters"]

    # Determine repository allocation
    if strategy == "diff_only":

        repository_budget = 0

    elif strategy == "fixed_balanced":

        repository_budget = total_budget - diff_budget

    else:

        repository_budget = total_budget - diff_used


    selected_chunks = []
    repository_used = 0
    failed_files = []

    # Retrieve repository context
    if repository_budget > 0:

        candidates = get_repository_files(pr)

        ranked_files = rank_repository_files(
            pr, candidates
        )

        chunks, failed_files = (
            retrieve_repository_chunks(
                pr, ranked_files, top_k=5
            )
        )

        ranked_chunks = rank_repository_chunks(
            pr, chunks
        )

        selected_chunks, repository_used = (
            select_repository_chunks(
                ranked_chunks,
                repository_budget
            )
        )


    total_used = diff_used + repository_used

    package = {
        "instance_id": pr["instance_id"],
        "repo": pr["repo"],
        "base_commit": pr["base_commit"],
        "strategy": strategy,
        "category": calculate_adaptive_budget(
            pr, total_budget
        )["category"],
        "total_budget": total_budget,
        "initial_diff_budget": diff_budget,
        "diff_used": diff_used,
        "repository_budget": repository_budget,
        "repository_used": repository_used,
        "total_used": total_used,
        "unused_budget": total_budget - total_used,
        "failed_files": failed_files,
        "diff_context": diff_context["selected_hunks"],
        "repository_context": selected_chunks
    }

    assert total_used <= total_budget

    return package

def extract_pr_features(pr):

    changed_files = len(pr["files"])

    added_lines = 0
    removed_lines = 0
    patch_count = 0

    for file in pr["files"]:

        added_lines += file["added_lines"]
        removed_lines += file["removed_lines"]
        patch_count += len(file["patches"])

    total_changed_lines = added_lines + removed_lines

    diff_size = get_diff_size(pr)

    if changed_files > 0:

        average_lines = (
            total_changed_lines / changed_files
        )

    else:

        average_lines = 0

    return {
        "instance_id": pr["instance_id"],
        "repo": pr["repo"],
        "diff_size": diff_size,
        "changed_files": changed_files,
        "added_lines": added_lines,
        "removed_lines": removed_lines,
        "total_changed_lines": total_changed_lines,
        "patch_count": patch_count,
        "average_lines_per_file": round(
            average_lines, 2
        )
    }

def calculate_percentile(values, percentile):

    ordered = sorted(values)

    index = math.ceil(
        len(ordered) * percentile / 100
    ) - 1

    return ordered[max(0, index)]

def normalise_feature(value, limit):

    return min(value / max(limit, 1), 1.0)

def calculate_adaptive_budget_v2(
    pr, ranked_chunks, total_budget=10000
):

    features = extract_pr_features(pr)

    size_score = normalise_feature(
        features["diff_size"],
        feature_limits["diff_size"]
    )

    file_score = normalise_feature(
        features["changed_files"],
        feature_limits["changed_files"]
    )

    line_score = normalise_feature(
        features["total_changed_lines"],
        feature_limits["total_changed_lines"]
    )

    # Estimate demand for diff context

    diff_demand = (
        0.5 * size_score
        + 0.2 * file_score
        + 0.3 * line_score
    )

    # Estimate demand for repository context

    relevance_scores = []

    for chunk in ranked_chunks[:5]:

        score = (
            chunk["keyword_score"]
            + chunk["reference_score"]
        )

        relevance_scores.append(
            min(score / 30, 1.0)
        )

    if relevance_scores:

        repository_demand = (
            sum(relevance_scores)
            / len(relevance_scores)
        )

    else:

        repository_demand = 0


    # Calculate initial budget allocation

    if repository_demand == 0:

        diff_ratio = 1.0

    else:

        diff_ratio = (
            (diff_demand + 0.2)
            / (
                diff_demand
                + repository_demand
                + 0.2
            )
        )

        # Preserve at least half the budget for diffs

        diff_ratio = max(
            0.5, min(diff_ratio, 0.9)
        )


    diff_budget = int(total_budget * diff_ratio)

    repository_budget = total_budget - diff_budget

    return {
        "instance_id": pr["instance_id"],
        "size_score": size_score,
        "file_score": file_score,
        "line_score": line_score,
        "diff_demand": diff_demand,
        "repository_demand": repository_demand,
        "diff_ratio": diff_ratio,
        "diff_budget": diff_budget,
        "repository_budget": repository_budget,
        "total_budget": total_budget
    }

def build_adaptive_context_v2(pr, total_budget=10000):

    # Retrieve and rank historical repository context
    candidates = get_repository_files(pr)

    ranked_files = rank_repository_files(
        pr, candidates
    )

    chunks, failed_files = retrieve_repository_chunks(
        pr, ranked_files, top_k=5
    )

    ranked_chunks = rank_repository_chunks(
        pr, chunks
    )

    # Calculate the multi-signal budget
    budget = calculate_adaptive_budget_v2(
        pr, ranked_chunks, total_budget
    )

    # Select diff hunks
    diff_context = build_file_balanced_context(
        pr,
        character_budget=budget["diff_budget"]
    )

    diff_used = diff_context["used_characters"]

    # Transfer unused diff capacity
    repository_budget = total_budget - diff_used

    selected_chunks, repository_used = (
        select_repository_chunks(
            ranked_chunks,
            repository_budget
        )
    )

    total_used = diff_used + repository_used

    package = {
        "instance_id": pr["instance_id"],
        "repo": pr["repo"],
        "base_commit": pr["base_commit"],
        "strategy": "adaptive_v2",
        "category": calculate_adaptive_budget(
            pr
        )["category"],
        "total_budget": total_budget,
        "initial_diff_budget": budget["diff_budget"],
        "initial_repository_budget": budget[
            "repository_budget"
        ],
        "diff_demand": budget["diff_demand"],
        "repository_demand": budget["repository_demand"],
        "diff_used": diff_used,
        "repository_used": repository_used,
        "total_used": total_used,
        "unused_budget": total_budget - total_used,
        "total_hunks": diff_context["total_hunks"],
        "failed_files": failed_files,
        "diff_context": diff_context["selected_hunks"],
        "repository_context": selected_chunks
    }

    assert total_used <= total_budget

    return package

def context_signature(package):

    diff_text = "".join(
        hunk["content"]
        for hunk in package["diff_context"]
    )

    repository_text = "".join(
        chunk["formatted_content"]
        for chunk in package["repository_context"]
    )

    return diff_text, repository_text

hunk_pattern = re.compile(
    r"^@@ -\d+(?:,\d+)? "
    r"\+\d+(?:,\d+)? @@[^\r\n]*",
    re.MULTILINE
)

def extract_diff_hunks(pr_record):

    all_hunks = []

    for file_record in pr_record["files"]:

        file_path = file_record["path"]

        for patch_index, patch in enumerate(
            file_record["patches"]
        ):

            patch_text = patch.get("patch", "")

            if not isinstance(patch_text, str):
                continue

            commit_index = patch.get("commit_index")

            if type(commit_index) is not int:
                raise ValueError("Invalid commit index")

            # Locate valid hunk headers
            headers = list(
                hunk_pattern.finditer(patch_text)
            )

            for index, header in enumerate(headers):

                start = header.start()

                if index + 1 < len(headers):

                    end = headers[index + 1].start()

                else:

                    end = len(patch_text)

                # Preserve original whitespace
                raw_hunk = patch_text[start:end]

                formatted = (
                    f"FILE: {file_path}\n"
                    f"COMMIT INDEX: {commit_index}\n"
                    f"{raw_hunk}"
                )

                if not formatted.endswith("\n"):
                    formatted += "\n"

                all_hunks.append({
                    "file_path": file_path,
                    "commit_index": commit_index,
                    "patch_index": patch_index,
                    "hunk_index": index,
                    "raw_hunk": raw_hunk,
                    "content": formatted,
                    "characters": len(formatted)
                })

    # Restore chronological commit ordering
    all_hunks.sort(
        key=lambda h: (
            h["commit_index"],
            h["file_path"],
            h["patch_index"],
            h["hunk_index"]
        )
    )

    # Assign consistent hunk identifiers
    for hunk_id, hunk in enumerate(all_hunks):

        hunk["hunk_id"] = hunk_id

    return all_hunks

def select_diff_context(
    pr_record,
    character_budget=10000,
    file_balanced=True
):

    if character_budget < 0:
        raise ValueError("Invalid character budget")

    # Use the validated shared parser
    all_hunks = extract_diff_hunks(pr_record)

    grouped_hunks = defaultdict(list)

    for hunk in all_hunks:

        grouped_hunks[
            hunk["file_path"]
        ].append(hunk)

    selected = []
    selected_ids = set()
    used_characters = 0

    # Rank smaller hunks first
    ranked_hunks = sorted(
        all_hunks,
        key=lambda h: (
            h["characters"],
            h["file_path"],
            h["hunk_id"]
        )
    )

    # Select one representative hunk per file
    if file_balanced:

        representatives = []

        for hunks in grouped_hunks.values():

            smallest = min(
                hunks,
                key=lambda h: (
                    h["characters"],
                    h["hunk_id"]
                )
            )

            representatives.append(smallest)

        representatives.sort(
            key=lambda h: (
                h["characters"],
                h["file_path"],
                h["hunk_id"]
            )
        )

        selection_order = (
            representatives + ranked_hunks
        )

    else:

        selection_order = ranked_hunks

    # Select complete hunks within the budget
    for hunk in selection_order:

        if hunk["hunk_id"] in selected_ids:

            continue

        if (
            used_characters + hunk["characters"]
            <= character_budget
        ):

            selected.append(hunk)

            selected_ids.add(
                hunk["hunk_id"]
            )

            used_characters += hunk["characters"]

    # Restore chronological commit order
    selected.sort(
        key=lambda h: h["hunk_id"]
    )

    changed_files = {
        file["path"]
        for file in pr_record["files"]
    }

    represented_files = {
        hunk["file_path"]
        for hunk in selected
    }

    strategy = (
        "file_balanced"
        if file_balanced
        else "diff_only"
    )

    return {
        "instance_id": pr_record["instance_id"],
        "repo": pr_record["repo"],
        "strategy": strategy,
        "character_budget": character_budget,
        "used_characters": used_characters,
        "unused_characters": (
            character_budget - used_characters
        ),
        "total_hunks": len(all_hunks),
        "selected_hunks": selected,
        "selected_hunk_count": len(selected),
        "changed_files": len(changed_files),
        "represented_files": len(represented_files)
    }

def build_file_balanced_context(
    pr_record,
    character_budget=10000
):

    return select_diff_context(
        pr_record,
        character_budget,
        file_balanced=True
    )

def build_diff_only_context(
    pr_record,
    character_budget=10000
):

    return select_diff_context(
        pr_record,
        character_budget,
        file_balanced=False
    )


def load_lines(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]

def save_json(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    tmp.replace(path)

split = load_lines(output_path / 'evaluation_split_manifest.jsonl')
assert len(split) == 1000 and len({r['instance_id'] for r in split}) == 1000
assert Counter(r['split'] for r in split) == {'development':800,'test':200}
selected_ids = sorted(r['instance_id'] for r in split if r['split']=='test')
processed = {r['instance_id']:r for r in load_lines(output_path / 'processed_prs.jsonl')}
source_path = next(project_path.rglob('swr_datasets_d5c5.jsonl'))
source = {r['instance_id']:r for r in load_lines(source_path)}
assert Counter(source[i]['change_introduced'] for i in selected_ids) == {True:100,False:100}
feature_limits = json.loads((output_path/'adaptive_v2_validation_results.json').read_text(encoding='utf-8'))['feature_limits']
assert feature_limits == {'diff_size':12351,'changed_files':6,'total_changed_lines':159}, feature_limits
strategies = ['diff_only','fixed_balanced','diff_first','adaptive_v2']
# Cache retrieval only within each PR; selection rules unchanged.
original_retrieve = retrieve_repository_chunks
cache = {}
def retrieve_repository_chunks(pr, ranked_files, top_k=5):
    key = (pr['instance_id'],top_k,tuple((r['file_path'],r['score']) for r in ranked_files))
    if key not in cache: cache[key] = original_retrieve(pr,ranked_files,top_k)
    return cache[key]

def validate_package(pr,p,strategy):
    d=p['diff_context']; r=p['repository_context']; h={x['hunk_id']:x for x in extract_diff_hunks(pr)}
    du=sum(len(x['content']) for x in d); ru=sum(len(x['formatted_content']) for x in r)
    ids=[x['hunk_id'] for x in d]; commits=[x['commit_index'] for x in d]
    assert len(ids)==len(set(ids)) and commits==sorted(commits)
    assert all(x==h[x['hunk_id']] for x in d)
    assert not p['failed_files'] and all(x['file_path'] not in {f['path'] for f in pr['files']} for x in r)
    assert du==p['diff_used'] and ru==p['repository_used'] and du+ru==p['total_used']<=10000
    assert p['unused_budget']+du+ru==10000 and du<=p['initial_diff_budget'] and ru<=p['repository_budget']
    if strategy=='diff_only': assert not r and p['repository_budget']==0
    elif strategy=='fixed_balanced': assert p['initial_diff_budget']==7000 and p['repository_budget']==3000
    else: assert p['repository_budget']==10000-du

# Reproduce archived pilot packages before touching the held-out set.
archive=json.loads((output_path/'corrected_pipeline_regression_recovery.json').read_text(encoding='utf-8'))
assert archive['integrity_valid']
def build(pr,s):
    p=build_adaptive_context_v2(pr) if s=='adaptive_v2' else build_baseline_context(pr,s)
    if s=='adaptive_v2': p['repository_budget']=10000-p['diff_used']
    validate_package(pr,p,s)
    return p
for row in archive['results']:
    if not row['passed']: continue
    cache.clear()
    p=build(processed[row['instance_id']],row['strategy'])
    assert p['diff_context']==row['package']['diff_context'] and p['repository_context']==row['package']['repository_context'], (row['instance_id'],row['strategy'],'Pilot reproduction mismatch')
print('Archived development packages reproduced',flush=True)
path=output_path/'heldout_context_packages.json'
records=json.loads(path.read_text(encoding='utf-8')) if path.exists() else []
done={(r['instance_id'],r['strategy']):r for r in records}
assert len(done)==len(records) and all(i in selected_ids and s in strategies for i,s in done)
failures=[]
for index,i in enumerate(selected_ids,1):
    cache.clear()
    pr=processed[i]
    for s in strategies:
        try:
            if (i,s) in done: validate_package(pr,done[i,s]['package'],s); continue
            p=build(pr,s)
            row={'instance_id':i,'strategy':s,'package':p}
            records.append(row); done[i,s]=row
        except Exception as e:
            failures.append({'instance_id':i,'strategy':s,'error':repr(e)})
    save_json(path,records)
    print(f'PR {index}/200 | valid packages {len(records)}/800 | failures {len(failures)}',flush=True)
summary={'planned':800,'valid':len(records),'failures':failures,'api_calls':0}
save_json(output_path/'heldout_preparation_summary.json',summary)
print(summary)
