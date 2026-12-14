# Architecture and implementation

## Data contracts and warehouse layers

| Table | Grain | Primary/reference key | Module |
|---|---|---|---|
| patients | patient | subject_id | hosp |
| admissions | hospital encounter | hadm_id; subject_id | hosp |
| icustays | ICU encounter | stay_id; hadm_id; subject_id | icu |
| chartevents | selected ICU measurements | stay_id, itemid, charttime | icu |
| labevents | selected hospital lab results | hadm_id, itemid, charttime | hosp |

Bronze stores typed projections of the five source tables, not untouched byte-for-byte raw files. Invalid numeric/time values become null; source header mismatches and duplicate primary identifiers raise errors. Silver applies adult anchor-age selection, temporal and key integrity, mapped item IDs, required units and broad measurement bounds. Counts are recorded for all five stages of ingestion; exclusions are not synonymous with bad records because unselected item IDs and out-of-cohort rows are also omitted. Events are not deduplicated by measurement timestamp: simultaneous observations may be legitimate. Production-grade event identity/deduplication is future work.

Gold tables include `eligible_icu`, `vital_features`, `lab_features`, `prolonged_icu`, `admission_history`, `icu_summary`, `first_eligible`, `readmission`, `unit_utilization` and `admission_summary`. Vital and lab facts are aggregated separately before joining, preventing an events-by-labs multiplicative join. The reference engine indexes stay/admission identifiers. Spark persists each logical stage as Parquet, enables adaptive query execution, uses configurable shuffle partitions and registers temp views. These are implementation choices; performance improvements are not claimed without benchmarks.

## Feature and outcome flow

```
ICU arrival    first 24 hours     landmark               later ICU discharge
  |----------- measurements --------|------- outcome window ---------|
              storetime <= cutoff    predict total LOS > 72 h

Hospital admission                       hospital discharge         30 days
  |----- early ICU features + completed LOS/history ---|---- return window ----|
                                                       predict observed return
```

`prolonged_icu` contains one row per stay that continues beyond the 24-hour landmark. It uses anchor age and mean/minimum/maximum/count of nine mapped measurements. `readmission` contains one row per qualifying hospital encounter, using the earliest eligible ICU stay, the same early features, completed hospital/ICU duration, ICU stay count and previous admission count. A subsequent admission may be a non-ICU encounter. Both tasks exclude identifiers and outcomes from predictors.

## Computation and storage

- Spark SQL: join, filtering, aggregation and window functions; SQL definitions in `queries.py`.
- HDFS: supported through Hadoop filesystem URIs passed to `--input`/`--warehouse`, requires running external HDFS infrastructure and client config.
- Hive: optional database/table registration in an existing or embedded metastore.
- Spark MLlib: native logistic regression/random forest, patient hash split, distributed training quantiles and aggregate metric calculation.
- Airflow: synthetic generate → Spark ETL/train → verify artifacts, one directory per run, retry once.
- HBase: optional synthetic care-unit aggregate upsert via REST; does not serve individual predictions.
- Offline HTML: aggregate results only; does not require network or a web server.

## Operational limitations

The current batch run overwrites its warehouse paths; use unique run directories. No transactional lakehouse or streaming semantics, distributed resource scheduler, production secrets integration, automated drift alerts or real-service monitoring are included. Local reference runs are not Spark performance benchmarks. Configure access controls, isolation and retention before handling clinical data.
