# Adaptive Context Selection for Repository-Level LLM-Based Automated Code Review

**Burhan Uddin Rana | MSc Computer Science and Technology | Ulster University**

## Overview

This MSc research prototype compares context allocation policies for repository-level LLM automated code review using SWRBench (1,000 PRs across 12 Python repositories, 500 positive and 500 negative). The split is stratified (seed 42): 800 development and 200 held-out PRs. The four policies share a 10,000-character context ceiling and file-balanced hunk selection:

- B1: Diff Only
- B2: Fixed Balanced
- B3: Diff First
- P1: Adaptive V2

Reviewer: gemini-3.5-flash-lite (temperature 0, 4,096 max output tokens). Evaluator: gemini-3.1-flash-lite (temperature 0, 32,768 max output tokens). The benchmark evaluator uses reference evidence after review generation.

## Results

The held-out experiment prepared all 800 context packages, generated 799 reviews and obtained 798 valid evaluations. Joint exclusion of two incomplete positive PRs left 198 matched PRs (98 positive, 100 negative) and 792 strategy observations.

| Strategy | Accuracy | F1 | Mean reviewer input tokens |
|---|---:|---:|---:|
| B1 Diff Only | 56.06% | 48.52% | 1,183.48 |
| B2 Fixed Balanced | 55.56% | 45.68% | 1,854.95 |
| B3 Diff First | 53.03% | 32.12% | 3,014.76 |
| P1 Adaptive V2 | 55.56% | 34.33% | 2,970.19 |

P1 has the highest observed precision (63.89%) but only 23.47% recall. None of the three paired accuracy comparisons with P1 was significant at the 0.05 level. This does not establish equivalence. B3 and P1 had identical context strings for 152/198 matched PRs, of which 10 produced differing classifications. B1 and B3 selected identical diff context for all 200 prepared PRs. The implemented adaptive policy does not demonstrate a general quality–efficiency advantage. Independent human evaluation and controlled component ablations were not completed.

## Archived aggregate evidence

The checked-in `results/` directory contains the aggregate pilot and held-out metric tables, paired comparisons and held-out figures. Individual PR records, source text, benchmark manifests, raw prompts and responses are deliberately kept out of this update. The offline notebook requires the six local evidence files listed below; the aggregate CSVs alone are not sufficient to rerun it.

## Setup and reproduction

The development environment used Python 3.11.4, Git, VS Code, Jupyter and a local virtual environment. Select the project environment in VS Code, then install the dependencies recorded in `requirements.txt`. No API key belongs in version control.

**Offline results reproduction:** place the six original evidence files in the local ignored `outputs/` directory:

- `heldout_live_results.json`
- `heldout_context_packages.json`
- `heldout_preparation_summary.json`
- `standardised_pilot_results.json`
- `protocol_per_pr_comparison.csv`
- `adaptive_context_package_sample.zip`

Open `notebooks/03_reproducible_analysis.ipynb` (or the location where the notebook is committed) and run its cells. It verifies saved package hashes, dataset split, labels, confusion counts, pilot protocol stability, paired comparisons and hunk audits; regenerated files go to `outputs/reproducible_analysis/`. No live Gemini calls are needed. Numeric analysis was reproduced in an isolated Python 3.12.16 virtual environment without third-party packages; plotting requires matplotlib. Independent end-to-end installation and live execution in a clean Windows environment remain unverified.

**Implementation:** `notebooks/02_repository_context_extraction.ipynb` records the development pipeline. The held-out preparation and inference scripts require the locally prepared benchmark, historical repository cache, archived development packages, feature normalisation data and relevant evaluation manifests. Review their inputs before executing them. Live use also requires authorised Gemini API access, locally configured credentials, model availability and sufficient quota; do not rerun just to regenerate the archived results.

## Data and security

Benchmark: https://github.com/ZZR0/SWRench; reference: https://arxiv.org/abs/2509.01494v1.

SWRench declares an MIT project licence; underlying source repositories and contributor material may have separate conditions. Keep API credentials, private environment files, downloaded repositories, raw prompts/responses and unreviewed evidence out of public source control. Share data and artefacts only within confirmed licence, provider and university permissions. Check Gemini API terms at https://ai.google.dev/gemini-api/terms. Keep authorised assessor access private where appropriate.

## Academic integrity and limitations

ChatGPT assisted planning, coding, debugging, statistical analysis, interpretation, report drafting, revision and documentation. Gemini was used as the experimental reviewer and evaluator. Same-family evaluator bias, possible benchmark contamination, complete-case exclusions, PR-level rather than repository-disjoint splitting, absence of independent human assessment and absence of controlled component ablations limit the conclusions.
