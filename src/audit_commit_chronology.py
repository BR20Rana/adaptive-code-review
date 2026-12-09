
import json
from pathlib import Path
from datetime import datetime
from collections import Counter

ROOT = Path(__file__).resolve().parent.parent
SOURCE_FILE = ROOT / "SWRench" / "data" / "swr_datasets_d5c5.jsonl"
OUTPUT_DIR = ROOT / "outputs"


def load_jsonl(path):
    with path.open("r", encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def parse_date(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None


records = load_jsonl(SOURCE_FILE)

total_pr_commits = 0
total_all_commits = 0
pr_commits_after_creation = 0
all_commits_after_creation = 0
pr_records_with_late_commits = []
all_records_with_late_commits = []
missing_creation_dates = 0
missing_pr_commit_dates = 0
missing_all_commit_dates = 0
pr_commit_counts = Counter()
all_commit_counts = Counter()

for record in records:
    created = parse_date(record.get("created_at"))

    if created is None:
        missing_creation_dates += 1

    pr_commits = record.get("pr_commits", [])
    all_commits = record.get("all_commits", [])

    pr_commit_counts[len(pr_commits)] += 1
    all_commit_counts[len(all_commits)] += 1

    late_pr = []
    for commit in pr_commits:
        total_pr_commits += 1
        commit_date = parse_date(commit.get("date"))

        if commit_date is None:
            missing_pr_commit_dates += 1
        elif created is not None and commit_date > created:
            pr_commits_after_creation += 1
            late_pr.append({
                "sha": commit.get("sha"),
                "date": commit.get("date"),
                "message": commit.get("message"),
            })

    late_all = []
    for commit in all_commits:
        total_all_commits += 1
        commit_date = parse_date(commit.get("date"))

        if commit_date is None:
            missing_all_commit_dates += 1
        elif created is not None and commit_date > created:
            all_commits_after_creation += 1
            late_all.append({
                "sha": commit.get("sha"),
                "date": commit.get("date"),
                "message": commit.get("message"),
            })

    if late_pr:
        pr_records_with_late_commits.append((record, late_pr))

    if late_all:
        all_records_with_late_commits.append((record, late_all))


print("=" * 72)
print("COMMIT CHRONOLOGY AUDIT")
print("=" * 72)
print("PR records:", len(records))
print("PR commits examined:", total_pr_commits)
print("All-history commits examined:", total_all_commits)
print("PR commits dated after PR creation:", pr_commits_after_creation)
print("PRs with at least one such commit:", len(pr_records_with_late_commits))
print("All-history commits dated after PR creation:", all_commits_after_creation)
print("PRs with such all-history commits:", len(all_records_with_late_commits))
print("Missing PR creation dates:", missing_creation_dates)
print("Missing PR commit dates:", missing_pr_commit_dates)
print("Missing all-history commit dates:", missing_all_commit_dates)

print("\nPR commit-count distribution (commits per PR: number of PRs):")
for count, frequency in sorted(pr_commit_counts.items()):
    print(f"  {count}: {frequency}")

print("\nAll-history commit-count distribution:")
for count, frequency in sorted(all_commit_counts.items()):
    print(f"  {count}: {frequency}")

print("\nExamples of PR commits dated after PR creation:")
for record, late_commits in pr_records_with_late_commits[:10]:
    print(f"\n{record.get('instance_id')} | {record.get('created_at')}")
    print("  Title:", record.get("pr_title"))
    for commit in late_commits[:5]:
        print(
            "  ",
            commit.get("date"),
            "|",
            commit.get("sha"),
            "|",
            commit.get("message"),
        )

print("\n" + "=" * 72)
print("AUDIT COMPLETE")
print("Note: timestamps are a screening signal, not proof of leakage.")
print("=" * 72)

summary = {
    "pr_records": len(records),
    "pr_commits_examined": total_pr_commits,
    "all_history_commits_examined": total_all_commits,
    "pr_commits_after_creation": pr_commits_after_creation,
    "prs_with_pr_commits_after_creation": len(pr_records_with_late_commits),
    "all_history_commits_after_creation": all_commits_after_creation,
    "prs_with_all_history_commits_after_creation": len(all_records_with_late_commits),
    "missing_creation_dates": missing_creation_dates,
    "missing_pr_commit_dates": missing_pr_commit_dates,
    "missing_all_commit_dates": missing_all_commit_dates,
}

OUTPUT_DIR.mkdir(exist_ok=True)
summary_file = OUTPUT_DIR / "commit_chronology_audit.json"
summary_file.write_text(
    json.dumps(summary, indent=2),
    encoding="utf-8",
)
print("\nSummary saved to:", summary_file)
