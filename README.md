# CriticalCareIQ
### Distributed ICU and hospital intelligence platform

A research-oriented data engineering project that turns MIMIC-IV-compatible clinical records into validated, analytical tables and patient-level prediction features. The platform includes a PySpark/Hadoop execution path and a tested SQLite/scikit-learn reference engine that shares its core SQL transformations.

**Status:** the reference engine is verified end-to-end on 892,044 synthetic clinical source rows; the Spark, Hive, HDFS, Airflow and HBase execution paths are implemented but have not been executed in the original build environment. GitHub Actions is configured to test Spark/Hive and compare the two engines. Full MIMIC-IV is credentialed data and is not included. This is a portfolio prototype, not a clinical decision support tool.

[Architecture and data model](docs/ARCHITECTURE.md) · [Data access and governance](docs/DATA.md) · [Evaluation protocol](docs/EVALUATION.md) · [Synthetic run report](examples/synthetic/dashboard.html) · [Machine-readable results](examples/synthetic/metrics.json)

## What the platform does

- Ingests five relational hospital and ICU tables using an explicit column contract, including timestamp normalization and numeric type conversion.
- Performs Bronze → Silver → Gold processing with Spark SQL, Parquet storage, optional HDFS paths and Hive table registration. The reference implementation stores equivalent tables in SQLite.
- Validates keys, joins, time intervals, measurement units, and broad value bounds; reports input, retained and excluded row counts.
- Builds 37 predictors from nine vital-sign/laboratory measurements and anchor age at a 24-hour ICU landmark; constructs 41 discharge-time predictors for readmission.
- Calculates ICU bed-days, stay duration, admission volumes and in-hospital outcomes by cohort; publishes an offline aggregate-only HTML dashboard.
- Trains logistic regression and random forest models with patient-disjoint training, validation and test sets, train-only imputation, validation-only model/threshold selection and held-out evaluation.
- Provides an Airflow DAG, Docker build, synthetic aggregate-only HBase REST exporter, unit/integration tests and CI parity checks.

## Architecture

```mermaid
flowchart LR
    A[Five MIMIC-compatible CSV tables] --> B[Typed bronze tables]
    B --> C[Validated silver tables]
    C --> D[Gold ICU and hospital cohorts]
    D --> E[24h landmark features]
    D --> F[Discharge-time features]
    D --> G[ICU utilization and admission summaries]
    E --> H[Patient-split ML pipelines]
    F --> H
    G --> I[Aggregate dashboard]
    H --> I
    G -. synthetic aggregates only .-> J[Optional HBase REST]
    K[Airflow orchestration] -.-> A
    K -.-> D
```

The same transformation SQL is executed using Spark or SQLite. In Spark, typed and transformed datasets are persisted as Parquet; the configured warehouse path can point to HDFS. Hive registration is optional. The reference engine is intended for development and reproducibility, not for claiming distributed scale.

## Demonstrated results (synthetic reference engine)

| Source | Rows |
|---|---:|
| Patients | 2,500 |
| Hospital admissions | 5,046 |
| ICU stays | 3,643 |
| Chart events | 843,444 |
| Lab events | 37,411 |
| **Total** | **892,044** |

3,250 chart-event rows were excluded by the unit, bounds and relational checks. The ICU utilization report sums to 12,050.55 bed-days (rounded at the care-unit level). Both tasks selected random forest based on validation average precision.

| Held-out task | Test rows | Average precision | ROC-AUC | F1 | Recall | Brier score |
|---|---:|---:|---:|---:|---:|---:|
| ICU LOS > 72h, at 24h | 525 | 0.7733 | 0.8099 | 0.7331 | 0.9120 | 0.1798 |
| Observed 30-day hospital return, at discharge | 509 | 0.5544 | 0.7380 | 0.6137 | 0.8218 | 0.1932 |

The prevalence-only baseline average precision was 0.4762 and 0.3418, respectively. All records are fictional, with intentionally simulated associations. These metrics establish a functional data science workflow, **not clinical validity or real-world effectiveness**. The verified run used Python 3.13.5, scikit-learn 1.8.0, NumPy 2.3.5 and seed 42. See `examples/synthetic/` for the generated aggregate outputs. Spark uses its native PR-curve area metric, which is not numerically interchangeable with average precision.

## Quick start — reference engine (verified)

Python 3.11–3.13, Git and approximately 250 MB of free space for the large example. For macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m criticalcareiq generate --output data/synthetic --patients 2500 --vital-intervals 48
python -m criticalcareiq run --engine reference --source synthetic --input data/synthetic --output runs/reference
```

Windows PowerShell: use `py -3.11 -m venv .venv`, then `.\.venv\Scripts\Activate.ps1` and run the remaining commands using `python`. Alternatively use WSL Ubuntu. To reduce runtime, try `--patients 350 --vital-intervals 8` for the generator. Open `runs/reference/dashboard.html` in any browser. Models and intermediate SQLite tables stay in the ignored `runs/` directory.

## Distributed Spark path

Install Java 17 and set `JAVA_HOME` if needed. Use Python 3.11 or 3.12 for the Spark path; the CI workflow uses Python 3.11 and Java 17. From the repository root:

```bash
python -m pip install -r requirements-spark.txt -r requirements-dev.txt
# On macOS/Linux if hostname resolution causes Spark startup issues:
export SPARK_LOCAL_IP=127.0.0.1
python -m criticalcareiq generate --output data/synthetic --patients 1200 --vital-intervals 24
python -m criticalcareiq run --engine spark --source synthetic --input data/synthetic --output runs/spark --master 'local[2]' --partitions 8 --hive
```

PowerShell: set `$env:SPARK_LOCAL_IP = '127.0.0.1'` instead of `export`. The `--hive` flag creates external Parquet table metadata in the `criticalcareiq` database. Remove it if you only need Spark SQL. Default local Spark execution uses multiple threads on one machine; a multi-node cluster requires external infrastructure. To run on an existing Spark/HDFS deployment, configure Spark and Hadoop client credentials and ensure executors share the warehouse filesystem:

```bash
python -m criticalcareiq run --engine spark --source synthetic \
  --input hdfs://namenode:8020/cciq/synthetic \
  --observation-end '2152-01-01 00:00:00' \
  --warehouse hdfs://namenode:8020/cciq/run-001 \
  --output runs/hdfs-report --master spark://spark-master:7077 \
  --partitions 32 --hive
```

Use a unique warehouse per run. Model artifacts are stored under `<warehouse>/models/`; the JSON and HTML aggregate reports are written to the local `--output` path. Spark stores training-only imputation medians and selected threshold in `metrics.json`; these must be applied for any offline model reuse. HDFS, Hive and the Spark standalone cluster must be provisioned independently. The full MIMIC event files are large: single gzip streams cannot be efficiently split; decompress or shard into header-bearing CSVs and stage in HDFS before large-scale processing. See [data notes](docs/DATA.md).

### Docker (local Spark)

```bash
docker build -t criticalcareiq .
mkdir -p data runs
docker run --rm -v "$PWD/data:/app/data" criticalcareiq generate --output data/synthetic --patients 1200
docker run --rm -v "$PWD/data:/app/data" -v "$PWD/runs:/app/runs" criticalcareiq run --engine spark --source synthetic --input data/synthetic --output runs/docker --master 'local[2]'
```

Dockerfile provided; image build not verified in the original environment.

## Optional integrations

- **Airflow:** Copy `airflow/dags/criticalcareiq_dag.py` into an existing Airflow 2.10 deployment. Configure variables `cciq_repo` (absolute repository path) and `cciq_runs` (absolute writable output root). Install Python/Java/Spark dependencies on workers. Trigger the DAG manually; it generates synthetic data, runs the pipeline and validates output. Worker and executor storage must be shared for distributed mode.
- **HBase:** On an existing HBase cluster with REST gateway, create the table `criticalcareiq_units` with column family `m`. Run `python -m criticalcareiq.hbase --metrics runs/reference/metrics.json --endpoint http://localhost:8080 --run-id demo-001`. Only synthetic, aggregate care-unit records can be exported. Row key is `run_id|careunit`; PUT upserts are idempotent by key. Do not expose an unsecured gateway. The payload encoder is tested, live service integration is not.
- **Hive:** With `--hive`, query registered tables such as `SELECT * FROM criticalcareiq.gold_unit_utilization` within a Hive-enabled Spark session using the same metastore. The embedded metastore is local; configure an external metastore for shared access.

## Real MIMIC-IV data

The project accepts the MIMIC-IV v3.1 `hosp/` and `icu/` CSV layout or the open 100-patient v2.2 demo. The full database requires PhysioNet credentialing, required training and a data use agreement. It must not be copied into a public repository. The 100-patient demo is useful for schema integration, not reliable prediction evaluation; the code skips training if a split has only one class.

After obtaining the files lawfully, run:

```bash
python -m criticalcareiq run --engine spark --source mimic --input data/mimic --output runs/mimic --master 'local[2]'
```

**Important:** this adapter has not been verified against the actual MIMIC files in this build. MIMIC-IV dates are shifted per patient. Without independently verified follow-up, the readmission target is an observed return to the source hospital, not proof that a negative patient had no readmission elsewhere. Do not infer calendar-wide occupancy or hospital capacity from shifted dates. Read [DATA.md](docs/DATA.md) and [EVALUATION.md](docs/EVALUATION.md) before using real data.

## Repository layout

```text
criticalcareiq/     CLI, data contracts, generator, shared SQL, Spark/reference engines, models, dashboard and HBase adapter
airflow/dags/       optional Airflow orchestration
examples/synthetic/ reproducible aggregate metrics, HTML report and run manifest (no patient rows)
docs/              architecture, data governance, evaluation and verification notes
tests/             data quality, temporal leakage, outcomes, group splits and end-to-end tests
.github/workflows/ CI reference tests and Spark/Hive smoke/parity job
Dockerfile         local Spark container build
```

## Testing and publication checklist

Run `python -m pytest -q`. GitHub Actions automatically runs the reference tests and a Spark/Hive synthetic smoke run after pushing this repository. The parity test checks cohort counts, data-quality counts, patient split totals and aggregate analytics, not equality between the two libraries' trained models. Only make Spark/HDFS/HBase/Airflow performance or deployment claims after verifying those paths. Keep generated raw data, local databases, models and real-data reports out of Git. Review [VERIFICATION.md](docs/VERIFICATION.md) for tested and untested components.

## References

- Johnson, A., et al. (2024). *MIMIC-IV (version 3.1)*. PhysioNet. https://doi.org/10.13026/kpb9-mt58
- Johnson, A., et al. (2023). *MIMIC-IV Clinical Database Demo (version 2.2)*. PhysioNet. https://doi.org/10.13026/dp1f-ex47
- MIMIC-IV documentation: https://mimic.mit.edu/docs/iv/
- Apache Spark: https://spark.apache.org/docs/4.0.1/
- Apache HBase: https://hbase.apache.org/book.html

**Disclaimer:** educational research prototype only. No medical recommendations, patient-facing scores or clinical deployment. Neither MIMIC-IV data nor MIMIC model results are distributed with this code.
