# Hotel Booking Demand – analysis of cancelled bookings

Semester project for the course **4IZ457 – Interpretable Methods** (Prague University of Economics and Business, winter semester 2026/27).

## Project goal

The goal is to find out what characterises bookings with a **high share of cancellations**
(market segment, distribution channel, deposit type, lead time between booking and arrival,
season, customer type) and how these patterns **differ between the city hotel and the resort
hotel**.

**Main segmentation:**

- City Hotel
- Resort Hotel

**Practical benefit:** the results can help reservation managers identify segments with a higher
share of cancelled bookings and support capacity planning.

Planned methods:

- 4ft-Miner
- SD4ft-Miner
- CF-Miner
- KL-Miner
- SDCF-Miner
- Contingency tables
- Explainable AI on a shared Random Forest model (PFI, ALE, SHAP, ICE, global surrogate, counterfactuals, ...)

Analyses are implemented in Python, primarily with the [CleverMiner](https://pypi.org/project/cleverminer/) library
(first part) and [scikit-learn](https://scikit-learn.org/) (second part).
No Python library implements KL-Miner, so `analyses/kl-miner/klminer.py` is our own
implementation of the GUHA procedure (KL-relations `R ≈ C / χ` with the `SUM` and Kendall's `TauB` quantifiers).
SDCF-Miner is not in CleverMiner either; `analyses/sdcf-miner/` runs CF-Miner once on each of the two
sets and evaluates the SDCF-quantifier on the paired histograms. That task also derives the timing of
a cancellation from `reservation_status_date`, so it reads `data/raw/` with the cleaning rules of
`scripts/prepare_data.py` instead of changing the shared dataset.

## Dataset

Publicly available **Hotel Booking Demand** dataset from Kaggle:
<https://www.kaggle.com/datasets/jessemostipak/hotel-booking-demand>

The original file is stored in `data/raw/`, data prepared for analyses in `data/processed/`.
Both directories are versioned in Git so that every team member works with the same data
without downloading it manually.

## Technologies

- Python 3.12
- [uv](https://docs.astral.sh/uv/) – Python environment and dependency management
- Git + GitHub – version control and team collaboration

## Repository structure

```
.
├── data/
│   ├── raw/          # original, unmodified dataset
│   └── processed/    # shared prepared data for all analyses
├── scripts/          # data preparation and transformation scripts
├── analyses/         # individual analytical tasks, one folder per method
│   ├── 4ft-miner/
│   ├── sd4ft-miner/
│   ├── cf-miner/
│   ├── kl-miner/     # own KL-Miner implementation (klminer.py) and its analyses
│   ├── sdcf-miner/   # SDCF-Miner via paired CF-Miner runs (late_cancellations_city_vs_resort.ipynb)
│   ├── contingency-tables/
│   └── xai/          # second part: explainable AI on one shared model
│       ├── ale/      # accumulated local effects of the same model (cancellation_effect_shape.ipynb)
│       ├── models/   # shared Random Forest (rf_model.ipynb) and its checks
│       ├── pfi/      # permutation feature importance (cancellation_importance.ipynb)
│       ├── shap/     # SHAP explanations of the same model (cancellation_drivers.ipynb)
│       ├── ice/      # ICE curves for special requests (special_requests_ice.ipynb)
│       ├── surrogate/ # global surrogate tree of the same model (cancellation_rules_surrogate.ipynb)
│       └── counterfactuals/ # DiCE counterfactuals for a risky booking profile (cancellation_counterfactuals.ipynb)
├── reports/          # interim and final project presentations
├── pyproject.toml    # project metadata and dependency list
├── .python-version   # Python version for uv (3.12)
├── .gitignore
└── README.md
```

Each analysis lives in the folder of its method and is named after its topic
(e.g. `analyses/sd4ft-miner/city_vs_resort_cancellations.ipynb`). Analyses only read the
prepared data from `data/processed/`; notebooks load it via `../../data/processed/...`.

### XAI tasks: shared Random Forest model

All tasks of the second part explain the same model, `analyses/xai/models/rf_model.ipynb`
(features, leakage decisions, group train/test split, encoding and model quality are documented there;
supporting checks are in `analyses/xai/models/model_checks.ipynb`).

1. Put your notebook into its own folder directly under `analyses/xai/`
   (e.g. `analyses/xai/shap/cancellation_drivers.ipynb`) – the relative paths only work at this depth.
2. Load the model in the first cells:

   ```python
   %run ../models/rf_model.ipynb
   ```

   This retrains the model deterministically (about 20 s) and provides `pipeline`, `X_train`, `X_test`,
   `y_train`, `y_test`, `df`, `FEATURES` and more – see the table at the top of `rf_model.ipynb`.
   Do not modify these variables.

## Local setup

1. Install `uv` (if you don't have it yet) following <https://docs.astral.sh/uv/getting-started/installation/>.
   On macOS, `brew install uv` is enough.
2. Clone the repository and enter its directory:

   ```bash
   git clone https://github.com/jindrak02/4IZ460-hotel-booking-demand.git
   cd 4IZ460-hotel-booking-demand
   ```

3. Create the virtual environment and install dependencies:

   ```bash
   uv sync
   ```

   `uv` downloads Python 3.12 on its own (according to `.python-version`), creates `.venv/`
   and installs everything from `pyproject.toml`.

4. Run scripts inside the project environment:

   ```bash
   uv run python scripts/script_name.py
   ```

### Adding a dependency

```bash
uv add cleverminer
```

The command records the library in `pyproject.toml` and updates `uv.lock`. Commit both files
so that others get the same versions after `uv sync`.

## Team workflow with Git

- The `main` branch is shared and should always be in a working state.
- Do each task on its own branch, e.g. `analysis-4ft-seasonality` or `data-preparation`.
- Before starting work, pull the latest state: `git pull`.
- Commit and push finished work, then open a **pull request** into `main` on GitHub.
  Others review it and merge it after approval.
- Commit messages follow the conventions in `CLAUDE.md`.
- Remember to commit `pyproject.toml` and `uv.lock` after every `uv add`.
- Do not commit `.venv/` or caches – `.gitignore` takes care of that.

Basic work cycle:

```bash
git checkout main
git pull
git checkout -b branch-name
# ... work ...
git add .
git commit -m "feat(analysis): describe the change"
git push -u origin branch-name
```
