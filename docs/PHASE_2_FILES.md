# Phase 2 file changes

All files remain untracked because this local repository has no commits. This inventory describes changes made during the current Phase 2 work, not a Git diff against a commit.

Created code and scripts:

- `backend/app/datasets/__init__.py`
- `backend/app/datasets/config.py`
- `backend/app/datasets/synthetic.py`
- `backend/app/datasets/validation.py`
- `backend/app/datasets/storage.py`
- `backend/app/datasets/audit.py`
- `backend/app/datasets/cli.py`
- `backend/app/datasets/uci.py`
- `backend/tests/test_datasets.py`
- `experiments/scenarios/corruption.py`
- `scripts/download-uci.ps1`

Created documentation: `docs/SYNTHETIC_DATA_GENERATION.md`, `DATA_DICTIONARY.md`, `SCENARIO_CATALOG.md`, `DATASET_VALIDATION.md`, `REAL_WORLD_DATASET.md`, `GROUND_TRUTH_ISOLATION.md`, `PHASE_2_VERIFICATION.md`, and this file.

Modified documentation: `README.md`, `AGENTS.md`, `docs/DATA_MODEL.md`, `DATASET_STRATEGY.md`, `METRIC_DEFINITIONS.md`, `EXPERIMENTAL_DESIGN.md`, `IMPLEMENTATION_STATUS.md`, `ACCEPTANCE_CRITERIA.md`, `LOCAL_DEVELOPMENT.md`, `TESTING.md`, and `SECURITY.md`.

Modified configuration: `backend/pyproject.toml` sets a consistent first-party import classification for Ruff; no new dependency was installed.

Generated, ignored local artifacts include synthetic and UCI Parquet snapshots and manifests under `data/processed/`, the downloaded UCI archive/workbook and retrieval metadata under `data/raw/uci/`, and offline answers under `experiments/evaluator/ground_truth/`. Superseded defective snapshots remain on disk and are listed in `data/processed/revoked.json`; no datasets were deleted.
