# Build verification

## Executed in the original environment

- Python 3.13.5; SQLite via Python stdlib; scikit-learn 1.8.0; NumPy 2.3.5; joblib 1.5.3.
- Deterministic synthetic generator, seed 42, 2,500 patients, 48 vital sampling intervals. 892,044 source records.
- Full SQLite reference ingestion, silver/gold transformations, two model comparisons, held-out evaluation, saved models and dashboard generation.
- 19 pytest tests: timestamp leakage, no join fan-out, censoring/competing death and non-ICU return, unit/value exclusions, missingness, ICU landmark boundary, grouped split, feature allowlist, typed parsing, generator determinism, duplicate-key fail-fast, metrics, HBase payload and reference end-to-end test.
- Python source compilation. Sample aggregate report and JSON copied into `examples/synthetic/`.

## Implemented but not executed here

- PySpark 4.0.1 / MLlib and Hive; dependency installation was blocked by unavailable package-network access.
- HDFS multi-node execution; no HDFS cluster available.
- HBase live REST service; only payload/guard validation tested.
- Airflow scheduler and Docker build; no services started.
- Actual MIMIC-IV data and public demo; no dataset access or transfer in build environment.

GitHub Actions includes an independently runnable Spark/Hive smoke/parity workflow. It has not yet run. Treat the Spark path as pending verification until CI succeeds. Do not claim Spark throughput or MLlib results using the reference run's figures.
