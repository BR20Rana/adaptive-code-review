import json
from collections import Counter
from pathlib import Path


def main():
    # Locate the project and benchmark dataset.
    project_root = Path(__file__).resolve().parent.parent
    dataset_path = (
        project_root
        / "SWRench"
        / "data"
        / "swr_datasets_d5c5.jsonl"
    )

    print("=" * 70)
    print("SWRBENCH DATASET INSPECTION")
    print("=" * 70)
    print(f"Dataset: {dataset_path}")

    if not dataset_path.exists():
        print("\nERROR: Dataset file was not found.")
        print("Check the folder and filename above.")
        return

    total = 0
    invalid_lines = 0
    label_counts = Counter()
    repo_counts = Counter()
    key_counts = Counter()
    commit_types = Counter()
    change_types = Counter()
    sample_records = []

    with dataset_path.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue

            try:
                record = json.loads(line)
            except json.JSONDecodeError as error:
                invalid_lines += 1
                print(
                    f"WARNING: Invalid JSON on line {line_number}: "
                    f"{error}"
                )
                continue

            if not isinstance(record, dict):
                invalid_lines += 1
                print(
                    f"WARNING: Line {line_number} is not a JSON object."
                )
                continue

            total += 1
            key_counts.update(record.keys())

            repo = record.get("repo", "UNKNOWN")
            repo_counts[str(repo)] += 1

            label = record.get("change_introduced", "MISSING")
            label_counts[str(label)] += 1

            commits = record.get("pr_commits", [])
            if isinstance(commits, list):
                commit_types[f"list ({len(commits)} items)"] += 1
            else:
                commit_types[type(commits).__name__] += 1

            changes = record.get("changes", [])
            if isinstance(changes, list):
                for change in changes:
                    if isinstance(change, dict):
                        change_type = change.get(
                            "change_type", "UNKNOWN"
                        )
                        change_types[str(change_type)] += 1

            if len(sample_records) < 3:
                sample_records.append(record)

    print("\n" + "=" * 70)
    print("1. DATASET SUMMARY")
    print("=" * 70)
    print(f"Valid records: {total}")
    print(f"Invalid records: {invalid_lines}")
    print(f"Unique repositories: {len(repo_counts)}")

    print("\n" + "=" * 70)
    print("2. LABEL COUNTS")
    print("=" * 70)
    for label, count in label_counts.most_common():
        print(f"{label}: {count}")

    print("\n" + "=" * 70)
    print("3. TOP-LEVEL FIELD NAMES")
    print("=" * 70)
    for field, count in key_counts.most_common():
        print(f"{field}: present in {count} records")

    print("\n" + "=" * 70)
    print("4. REPOSITORY COUNTS")
    print("=" * 70)
    for repo, count in repo_counts.most_common():
        print(f"{repo}: {count}")

    print("\n" + "=" * 70)
    print("5. PR COMMIT STRUCTURE")
    print("=" * 70)
    for kind, count in commit_types.most_common():
        print(f"{kind}: {count} records")

    print("\n" + "=" * 70)
    print("6. GROUND-TRUTH CHANGE CATEGORIES")
    print("=" * 70)
    if change_types:
        for change_type, count in change_types.most_common(15):
            print(f"{change_type}: {count}")
    else:
        print("No change categories were found.")

    print("\n" + "=" * 70)
    print("7. THREE SAMPLE RECORDS")
    print("=" * 70)

    for index, record in enumerate(sample_records, start=1):
        print(f"\nSample {index}")
        print(f"  Repository: {record.get('repo')}")
        print(f"  Instance ID: {record.get('instance_id')}")
        print(f"  PR title: {record.get('pr_title')}")
        print(
            "  Has introduced change: "
            f"{record.get('change_introduced')}"
        )

        commits = record.get("pr_commits", [])
        print(
            "  Number of PR commits: "
            f"{len(commits) if isinstance(commits, list) else 'not a list'}"
        )

        changes = record.get("changes", [])
        print(
            "  Number of ground-truth changes: "
            f"{len(changes) if isinstance(changes, list) else 'not a list'}"
        )

        if isinstance(commits, list) and commits:
            first_commit = commits[0]
            if isinstance(first_commit, dict):
                print(
                    "  First commit field names: "
                    f"{list(first_commit.keys())}"
                )
                print(
                    "  First commit sample (truncated): "
                    f"{str(first_commit)[:500]}"
                )

    # Save a compact summary for later project use.
    output_dir = project_root / "outputs"
    output_dir.mkdir(parents=True, exist_ok=True)
    summary_path = output_dir / "dataset_summary.json"

    summary = {
        "dataset_path": str(dataset_path),
        "valid_records": total,
        "invalid_records": invalid_lines,
        "unique_repositories": len(repo_counts),
        "label_counts": dict(label_counts),
        "repository_counts": dict(repo_counts),
        "top_level_fields": dict(key_counts),
        "commit_structure": dict(commit_types),
        "change_categories": dict(change_types),
    }

    with summary_path.open("w", encoding="utf-8") as output_file:
        json.dump(summary, output_file, indent=2, ensure_ascii=False)

    print("\n" + "=" * 70)
    print("INSPECTION COMPLETE")
    print(f"Summary saved to: {summary_path}")
    print("=" * 70)


if __name__ == "__main__":
    main()