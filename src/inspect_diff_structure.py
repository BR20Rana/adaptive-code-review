
import json
from pathlib import Path


def describe(value, indent="  "):
    """Print a short description of a dataset value."""
    print(f"{indent}Python type: {type(value).__name__}")

    if isinstance(value, dict):
        print(f"{indent}Keys: {list(value.keys())[:30]}")

        for key, item in list(value.items())[:5]:
            if isinstance(item, str):
                preview = item[:180].replace("\n", "\\n")
                print(f"{indent}{key}: {preview!r}")
            elif isinstance(item, (list, dict)):
                print(
                    f"{indent}{key}: {type(item).__name__}, "
                    f"length={len(item)}"
                )
            else:
                print(f"{indent}{key}: {item!r}")

    elif isinstance(value, list):
        print(f"{indent}Length: {len(value)}")
        if value:
            print(f"{indent}First item:")
            describe(value[0], indent + "  ")

    elif isinstance(value, str):
        print(f"{indent}Length: {len(value)}")
        print(f"{indent}Preview: {value[:300]!r}")


def main():
    root = Path(__file__).resolve().parent.parent
    dataset = root / "SWRench" / "data" / "swr_datasets_d5c5.jsonl"

    print("=" * 70)
    print("SWRBENCH DIFF AND CONTEXT STRUCTURE")
    print("=" * 70)

    inspected = 0

    with dataset.open("r", encoding="utf-8") as file:
        for line in file:
            if not line.strip():
                continue

            record = json.loads(line)
            commits = record.get("pr_commits", [])

            if not isinstance(commits, list) or not commits:
                continue

            # Inspect the first record containing a usable commit.
            print("\nRECORD")
            print("Instance:", record.get("instance_id"))
            print("Repository:", record.get("repo"))
            print("Title:", record.get("pr_title"))
            print("Label:", record.get("change_introduced"))

            print("\nPR COMMITS")
            print("Number of commits:", len(commits))
            describe(commits[0])

            print("\nALL COMMITS")
            describe(record.get("all_commits"))

            print("\nPR TIMELINE")
            describe(record.get("pr_timeline"))

            print("\nGROUND-TRUTH CHANGE")
            describe(record.get("changes"))

            inspected += 1
            if inspected >= 2:
                break

    print("\nInspection finished.")


if __name__ == "__main__":
    main()
