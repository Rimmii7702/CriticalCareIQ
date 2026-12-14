"""Airflow 2.10 DAG; mount the repository and install requirements-spark.txt on worker.
Each run uses its own output directory. No patient data is exported by default.
"""
from datetime import datetime, timedelta, timezone
from airflow import DAG
from airflow.operators.bash import BashOperator

with DAG('criticalcareiq_synthetic',start_date=datetime(2024,1,1,tzinfo=timezone.utc),schedule=None,catchup=False,max_active_runs=1,default_args={'retries':1,'retry_delay':timedelta(minutes=2)},tags=['spark','healthcare']) as dag:
    generate=BashOperator(task_id='generate',bash_command='set -eu; cd "$CCIQ_REPO"; python -m criticalcareiq generate --output "$RUN_DIR/data" --patients 1200',env={'RUN_DIR':'{{ var.value.cciq_runs }}/{{ ts_nodash }}','CCIQ_REPO':'{{ var.value.cciq_repo }}'},append_env=True)
    etl=BashOperator(task_id='etl_and_train',bash_command='set -eu; cd "$CCIQ_REPO"; python -m criticalcareiq run --engine spark --source synthetic --input "$RUN_DIR/data" --output "$RUN_DIR/report" --master "${CCIQ_SPARK_MASTER:-local[2]}"',env={'RUN_DIR':'{{ var.value.cciq_runs }}/{{ ts_nodash }}','CCIQ_REPO':'{{ var.value.cciq_repo }}'},append_env=True)
    verify=BashOperator(task_id='verify_outputs',bash_command='set -eu; test -s "$RUN_DIR/report/metrics.json"; test -s "$RUN_DIR/report/dashboard.html"; python -c \'import json,sys; r=json.load(open(sys.argv[1])); assert all(m["status"]=="trained" for m in r["models"].values())\' "$RUN_DIR/report/metrics.json"',env={'RUN_DIR':'{{ var.value.cciq_runs }}/{{ ts_nodash }}'},append_env=True)
    generate >> etl >> verify
