# Adaptive Context Selection for Repository-Level LLM-Based Automated Code Review

## Author
Burhan Uddin Rana

MSc Computer Science and Technology  
Ulster University, Birmingham Campus, United Kingdom

## Project Overview

This research investigates adaptive context selection for repository-level automated code review using Large Language Models (LLMs). The system explores how different context allocation strategies influence code review effectiveness and computational efficiency.

## Research Objectives

- Develop a repository-level automated code review pipeline.
- Retrieve relevant historical repository context.
- Implement and compare four context selection strategies.
- Evaluate review effectiveness and input token consumption.
- Investigate the limitations of adaptive context allocation.

## Dataset

The project uses SWRBench, containing:

- 1,000 pull requests
- 12 Python repositories
- 500 issue-positive instances
- 500 issue-negative instances
- 800 development instances
- 200 held-out instances

Dataset source:
https://github.com/ZZR0/SWRench

## Implemented Context Selection Strategies

1. B1 - Diff Only
2. B2 - Fixed Balanced
3. B3 - Diff First
4. P1 - Adaptive V2

The strategies operate under a shared character-based context budget.

## Technologies

- Python 3.11.4
- Jupyter Notebook
- Visual Studio Code
- Google Gemini API
- Git and GitHub
- Pandas
- NumPy
- Scikit-learn
- Matplotlib

## Project Structure

    adaptive-code-review/
    ├── notebooks/
    ├── src/
    ├── outputs/
    ├── repository_cache/
    ├── SWRench/
    ├── gemini_adapter.py
    ├── requirements.txt
    ├── .gitignore
    └── README.md

Downloaded repositories, credentials and unreviewed experimental outputs are excluded from version control.

## Installation

Install Python 3.11 and Git.

Create a Python virtual environment and install the recorded dependencies:

    python -m pip install -r requirements.txt

Configure a valid Gemini API key locally using an environment file. Never commit API credentials to GitHub.

Obtain the SWRBench dataset from its original repository and prepare the historical repository cache.

## Execution

Open the project folder in Visual Studio Code.

Select the configured Python environment.

Open:

    notebooks/02_repository_context_extraction.ipynb

Execute the relevant notebook sections sequentially, beginning with environment verification and dataset preparation.

Live API experiments require valid credentials, model availability and sufficient API quota.

## Preliminary Experimental Results

The matched pilot evaluation contains nine pull requests and 36 strategy-level observations.

| Strategy | Accuracy | Precision | Recall | F1 Score |
|---|---:|---:|---:|---:|
| Diff Only | 66.67% | 66.67% | 50.00% | 57.14% |
| Fixed Balanced | 88.89% | 80.00% | 100.00% | 88.89% |
| Diff First | 55.56% | 50.00% | 25.00% | 33.33% |
| Adaptive V2 | 44.44% | 33.33% | 25.00% | 28.57% |

Fixed Balanced achieved the highest observed performance in the matched pilot evaluation. However, the small sample prevents strong generalisation.

## Research Limitations

- Limited pilot evaluation sample.
- Potential LLM evaluator bias.
- Incomplete independent manual validation.
- Full held-out evaluation remains outstanding.
- Adaptive heuristic weights require further investigation.
- API availability and quota constraints.
- Clean-environment reproducibility has not yet been independently confirmed.

## Future Work

- Larger held-out evaluation.
- Independent human evaluation.
- Adaptive context allocation refinement.
- Ablation experiments.
- Cross-model evaluation.
- Automated reproducibility testing.

## Academic Purpose

This repository supports an MSc dissertation submitted to Ulster University.

Third-party datasets and repositories remain subject to their respective licences.

## Security

API keys, private environment files and downloaded repository caches must not be committed or publicly distributed.
