# Verified synthetic reference run

The files in this directory are aggregate outputs only, produced using the SQLite/scikit-learn reference engine. No patient rows, raw clinical data, predictions or model artifacts are included. Open `dashboard.html` locally for an offline report. `manifest.json` records the generator settings, and `metrics.json` contains the exact held-out metrics. The generator uses fictional data with deliberately simulated associations; these metrics do not establish clinical performance.

Reproduce from the repository root using the command in the main README. The reference run was tested with Python 3.13.5, scikit-learn 1.8.0 and NumPy 2.3.5.
