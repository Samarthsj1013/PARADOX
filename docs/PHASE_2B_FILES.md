# Phase 2B file changes

All project files remain untracked in the local repository, which has no commits. This list is based on this execution's edits rather than a Git commit diff.

Created: `backend/app/datasets/registry.py`, `backend/app/datasets/access.py`, `docs/SNAPSHOT_LIFECYCLE.md`, `docs/BUSINESS_PROCESS_SIMULATION.md`, `docs/PHASE_2B_VERIFICATION.md`, and this inventory.

Modified implementation and tests: `backend/app/datasets/synthetic.py`, `validation.py`, `storage.py`, `audit.py`, `cli.py`, `uci.py`; `backend/tests/test_datasets.py`, `test_foundation.py`; and `experiments/scenarios/corruption.py`.

Modified documentation: `README.md`, `docs/IMPLEMENTATION_STATUS.md`, `PHASE_2_VERIFICATION.md`, `DATA_MODEL.md`, `DATA_DICTIONARY.md`, `DATASET_STRATEGY.md`, `SYNTHETIC_DATA_GENERATION.md`, `DATASET_VALIDATION.md`, `GROUND_TRUTH_ISOLATION.md`, `EXPERIMENTAL_DESIGN.md`, `METRIC_DEFINITIONS.md`, `ACCEPTANCE_CRITERIA.md`, `SECURITY.md`, `TESTING.md`, and `LOCAL_DEVELOPMENT.md`.

Generated ignored artifacts: three approved baseline snapshots, four approved experimental variants, their manifests and validation results, and local approval/revocation records. Existing UCI raw data and processed snapshot were verified without downloading again; obsolete snapshots were revoked, not deleted. Generated files and evaluator truth are excluded from Git.
