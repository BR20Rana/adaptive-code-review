
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "SWRench" / "data" / "swr_datasets_d5c5.jsonl"


def load_records(path):
    with path.open("r", encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def shorten(value, limit=180):
    text = str(value or "").replace("\n", " ").strip()
    return text[:limit] + ("..." if len(text) > limit else "")


records = load_records(DATA_FILE)

print("=" * 75)
print("COMMIT HISTORY AND TIMELINE INSPECTION")
print("=" * 75)
print("Total records:", len(records))

# Inspect a few records with different amounts of commit history.
selected = records[:3]

for record in selected:
    print("\n" + "-" * 75)
    print("PR:", record.get("instance_id"))
    print("Repository:", record.get("repo"))
    print("Title:", record.get("pr_title"))
    print("Base commit:", record.get("base_commit"))
    print("Created at:", record.get("created_at"))
    print("Label (kept separate from model input):",
          record.get("change_introduced"))

    for field in ("pr_commits", "all_commits", "pr_timeline"):
        items = record.get(field, [])
        print(f"\n{field}: {len(items) if isinstance(items, list) else 'not a list'}")

        if not isinstance(items, list):
            print("  Value type:", type(items).__name__)
            continue

        for index, item in enumerate(items[:5]):
            if not isinstance(item, dict):
                print(f"  [{index}] Non-dictionary item:", shorten(item))
                continue

            print(f"  [{index}] fields:", list(item.keys()))

            for key in (
                "type", "sha", "commit_id", "message", "date",
                "created_at", "author", "diff_text"
            ):
                if key in item:
                    value = item[key]
                    if key == "diff_text":
                        value = f"<diff text length={len(str(value or ''))}>"
                    print(f"       {key}: {shorten(value)}")

            if isinstance(item.get("diff"), list):
                print("       diff files:",
                      [d.get("file") for d in item["diff"][:5]
                       if isinstance(d, dict)])

    # Summarise commit metadata across the full PR.
    commits = record.get("pr_commits", [])
    if isinstance(commits, list):
        print("\nPR commit summary:")
        print("  Number of commits:", len(commits))
        print("  Commit messages:")
        for index, commit in enumerate(commits):
            if isinstance(commit, dict):
                print(
                    f"    {index}: "
                    f"sha={shorten(commit.get('sha'), 14)} | "
                    f"type={shorten(commit.get('type'), 30)} | "
                    f"message={shorten(commit.get('message'), 120)}"
                )

print("\n" + "=" * 75)
print("END OF INSPECTION")
print("=" * 75)
