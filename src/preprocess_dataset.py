
import json
from collections import Counter
from pathlib import Path


def count_patch_lines(patch):
    """Count added and removed lines in a unified diff patch."""
    added = 0
    removed = 0

    if not isinstance(patch, str):
        return added, removed

    for line in patch.splitlines():
        # Exclude unified-diff header lines such as +++ and ---
        if line.startswith("+++ ") or line.startswith("--- "):
            continue

        if line.startswith("+"):
            added += 1
        elif line.startswith("-"):
            removed += 1

    return added, removed


def extract_files(commits):
    """
    Extract changed-file information from structured commit diffs.
    Multiple patches for the same file are retained in order.
    """
    files_by_path = {}

    if not isinstance(commits, list):
        return []

    for commit_index, commit in enumerate(commits):
        if not isinstance(commit, dict):
            continue

        diffs = commit.get("diff", [])

        if not isinstance(diffs, list):
            continue

        for diff_item in diffs:
            if not isinstance(diff_item, dict):
                continue

            file_path = diff_item.get("file")
            patch = diff_item.get("patch", "")

            if not isinstance(file_path, str) or not file_path.strip():
                continue

            if not isinstance(patch, str):
                patch = ""

            if file_path not in files_by_path:
                files_by_path[file_path] = {
                    "path": file_path,
                    "patches": [],
                    "added_lines": 0,
                    "removed_lines": 0,
                }

            added, removed = count_patch_lines(patch)

            files_by_path[file_path]["patches"].append({
                "commit_index": commit_index,
                "patch": patch,
            })
            files_by_path[file_path]["added_lines"] += added
            files_by_path[file_path]["removed_lines"] += removed

    return list(files_by_path.values())


def main():
    root = Path(__file__).resolve().parent.parent
    dataset_path = (
        root / "SWRench" / "data" / "swr_datasets_d5c5.jsonl"
    )
    output_dir = root / "outputs"

    output_dir.mkdir(parents=True, exist_ok=True)

    input_output_path = output_dir / "processed_prs.jsonl"
    labels_output_path = output_dir / "evaluation_labels.jsonl"
    summary_output_path = output_dir / "preprocessing_summary.json"

    if not dataset_path.exists():
        raise FileNotFoundError(
            f"Dataset not found: {dataset_path}"
        )

    total = 0
    invalid = 0
    empty_diff_records = 0
    total_files = 0
    total_added = 0
    total_removed = 0
    label_counts = Counter()
    file_extension_counts = Counter()

    # Keep model inputs and evaluation annotations separate.
    with (
        dataset_path.open("r", encoding="utf-8") as source,
        input_output_path.open("w", encoding="utf-8") as inputs_out,
        labels_output_path.open("w", encoding="utf-8") as labels_out,
    ):
        for line_number, line in enumerate(source, start=1):
            if not line.strip():
                continue

            try:
                record = json.loads(line)
            except json.JSONDecodeError as error:
                invalid += 1
                print(
                    f"Skipping invalid JSON on line {line_number}: "
                    f"{error}"
                )
                continue

            if not isinstance(record, dict):
                invalid += 1
                continue

            instance_id = record.get("instance_id")
            if not instance_id:
                invalid += 1
                print(
                    f"Skipping record without instance_id "
                    f"on line {line_number}"
                )
                continue

            files = extract_files(record.get("pr_commits", []))

            if not files:
                empty_diff_records += 1

            for file_info in files:
                total_files += 1
                total_added += file_info["added_lines"]
                total_removed += file_info["removed_lines"]

                suffix = Path(file_info["path"]).suffix.lower()
                file_extension_counts[suffix or "[no extension]"] += 1

            # Only review-relevant PR information is placed in this file.
            # Ground-truth changes, reviewer discussions, and extended
            # commit history are intentionally excluded.
            model_input = {
                "instance_id": instance_id,
                "repo": record.get("repo"),
                "pr_title": record.get("pr_title", ""),
                "pr_statement": record.get("pr_statement", ""),
                "base_commit": record.get("base_commit"),
                "created_at": record.get("created_at"),
                "files": files,
            }

            # Evaluation-only information is written separately.
            evaluation_record = {
                "instance_id": instance_id,
                "change_introduced": record.get("change_introduced"),
                "changes": record.get("changes", []),
            }

            inputs_out.write(
                json.dumps(model_input, ensure_ascii=False) + "\n"
            )
            labels_out.write(
                json.dumps(evaluation_record, ensure_ascii=False) + "\n"
            )

            total += 1
            label_counts[str(record.get("change_introduced"))] += 1

            if total % 100 == 0:
                print(f"Processed {total} PRs...")

    summary = {
        "source_dataset": str(dataset_path),
        "processed_records": total,
        "invalid_or_skipped_records": invalid,
        "records_without_extracted_files": empty_diff_records,
        "label_counts": dict(label_counts),
        "total_unique_file_entries_across_prs": total_files,
        "total_added_lines": total_added,
        "total_removed_lines": total_removed,
        "file_extension_counts": dict(file_extension_counts),
        "model_inputs_file": str(input_output_path),
        "evaluation_labels_file": str(labels_output_path),
        "note": (
            "Labels are stored separately. Verify patch and repository "
            "semantics before using these records for experiments."
        ),
    }

    with summary_output_path.open("w", encoding="utf-8") as output:
        json.dump(summary, output, indent=2, ensure_ascii=False)

    print("\n" + "=" * 65)
    print("PREPROCESSING COMPLETE")
    print("=" * 65)
    print(f"Processed PRs: {total}")
    print(f"Invalid or skipped records: {invalid}")
    print(f"PRs with no extracted files: {empty_diff_records}")
    print(f"File entries across PRs: {total_files}")
    print(f"Added lines: {total_added}")
    print(f"Removed lines: {total_removed}")
    print(f"Model inputs: {input_output_path}")
    print(f"Evaluation labels: {labels_output_path}")
    print(f"Summary: {summary_output_path}")


if __name__ == "__main__":
    main()
