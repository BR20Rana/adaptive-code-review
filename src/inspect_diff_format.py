
import json
from pathlib import Path


def preview(value, limit=3500):
    """Display a safe, shortened representation of a value."""
    text = value if isinstance(value, str) else repr(value)

    if len(text) > limit:
        text = text[:limit] + "\n... [truncated]"

    print(text)


def main():
    root = Path(__file__).resolve().parent.parent
    dataset_path = (
        root / "SWRench" / "data" / "swr_datasets_d5c5.jsonl"
    )

    print("=" * 70)
    print("INSPECTING SWRBENCH DIFF FORMAT")
    print("=" * 70)

    inspected = 0

    with dataset_path.open("r", encoding="utf-8") as file:
        for line in file:
            if not line.strip():
                continue

            record = json.loads(line)
            commits = record.get("pr_commits", [])

            if not isinstance(commits, list):
                continue

            for commit in commits:
                if not isinstance(commit, dict):
                    continue

                diff_text = commit.get("diff_text")
                diff = commit.get("diff")

                if not diff_text and not diff:
                    continue

                print("\n" + "=" * 70)
                print("INSTANCE:", record.get("instance_id"))
                print("REPOSITORY:", record.get("repo"))
                print("PR TITLE:", record.get("pr_title"))
                print("COMMIT:", commit.get("sha"))
                print("COMMIT MESSAGE:", commit.get("message"))

                print("\nDIFF_TEXT TYPE:")
                print(type(diff_text).__name__)

                print("\nDIFF_TEXT PREVIEW:")
                preview(diff_text)

                print("\nDIFF FIELD TYPE:")
                print(type(diff).__name__)

                print("\nDIFF FIELD PREVIEW:")
                preview(diff, limit=1800)

                inspected += 1
                if inspected >= 3:
                    print("\nInspection complete.")
                    return

    print("No usable commit diffs were found in the inspected records.")


if __name__ == "__main__":
    main()
