
import json
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "SWRench" / "data"
OUTPUT_DIR = ROOT / "outputs"

SOURCE_FILE = DATA_DIR / "swr_datasets_d5c5.jsonl"
INPUT_FILE = OUTPUT_DIR / "processed_prs.jsonl"
LABEL_FILE = OUTPUT_DIR / "evaluation_labels.jsonl"


def load_jsonl(path):
    records = []
    with path.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as error:
                raise ValueError(
                    f"Invalid JSON in {path.name}, line {line_number}: {error}"
                )
    return records


source = load_jsonl(SOURCE_FILE)
processed = load_jsonl(INPUT_FILE)
labels = load_jsonl(LABEL_FILE)

errors = []

print("=" * 65)
print("PREPROCESSING VALIDATION")
print("=" * 65)

print(f"Original records:       {len(source)}")
print(f"Processed PR records:   {len(processed)}")
print(f"Evaluation label rows:  {len(labels)}")

if not (len(source) == len(processed) == len(labels)):
    errors.append("The three files have different record counts.")

source_ids = [r.get("instance_id") for r in source]
processed_ids = [r.get("instance_id") for r in processed]
label_ids = [r.get("instance_id") for r in labels]

if len(set(source_ids)) != len(source_ids):
    errors.append("Duplicate instance_id values in the source dataset.")

if len(set(processed_ids)) != len(processed_ids):
    errors.append("Duplicate instance_id values in processed inputs.")

if len(set(label_ids)) != len(label_ids):
    errors.append("Duplicate instance_id values in evaluation labels.")

if source_ids != processed_ids:
    errors.append("Processed PR order or IDs differ from the source.")

if processed_ids != label_ids:
    errors.append("Processed PR IDs do not align with label IDs.")

source_by_id = {r["instance_id"]: r for r in source}
labels_by_id = {r["instance_id"]: r for r in labels}

missing_files = []
empty_patches = []
patch_count = 0
file_count = 0
positive = Counter()

for record in processed:
    if not record.get("files"):
        missing_files.append(record.get("instance_id"))

    for file_record in record.get("files", []):
        file_count += 1
        patches = file_record.get("patches", [])

        if not patches:
            missing_files.append(
                f"{record.get('instance_id')}:{file_record.get('path')}"
            )

        for patch_record in patches:
            patch_count += 1
            if not patch_record.get("patch", "").strip():
                empty_patches.append(
                    f"{record.get('instance_id')}:{file_record.get('path')}"
                )

for original in source:
    instance_id = original.get("instance_id")
    if instance_id not in labels_by_id:
        continue

    label_record = labels_by_id[instance_id]
    if original.get("change_introduced") != label_record.get(
        "change_introduced"
    ):
        errors.append(f"Label mismatch for {instance_id}")

    positive[str(label_record.get("change_introduced"))] += 1

print(f"File entries:           {file_count}")
print(f"Patch entries:           {patch_count}")
print(f"PRs/files missing data:  {len(missing_files)}")
print(f"Empty patches:           {len(empty_patches)}")
print(f"Label counts:            {dict(positive)}")

if missing_files:
    print("\nFirst missing-data examples:")
    for item in missing_files[:5]:
        print(" -", item)

if empty_patches:
    print("\nFirst empty-patch examples:")
    for item in empty_patches[:5]:
        print(" -", item)

print("\nSample processed PR:")
if processed:
    sample = processed[0]
    print("Instance ID:", sample.get("instance_id"))
    print("Repository:", sample.get("repo"))
    print("Title:", sample.get("pr_title"))
    print("Number of changed files:", len(sample.get("files", [])))
    print("First file:", (
        sample["files"][0].get("path")
        if sample.get("files") else "None"
    ))

if missing_files:
    errors.append("Some PRs or files have missing patch data.")

if empty_patches:
    errors.append("Some patch entries are empty.")

print("\n" + "=" * 65)
if errors:
    print(f"VALIDATION NEEDS ATTENTION: {len(errors)} issue(s)")
    for error in errors:
        print(" -", error)
else:
    print("PASS: Structural checks succeeded.")
print("=" * 65)
