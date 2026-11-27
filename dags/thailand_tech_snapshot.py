"""Manually triggered, one run at a time for the October 2026 release."""

import os
from pathlib import Path
import subprocess

import pendulum
from airflow.sdk import DAG, task


@task
def run_stage(stage: str) -> None:
    project = Path(os.environ["THAI_JOBS_ROOT"])
    python = project / ".venv" / "bin" / "python"
    subprocess.run([str(python), str(project / "pipeline.py"), stage], cwd=project, check=True)


with DAG(
    dag_id="thailand_tech_snapshot",
    start_date=pendulum.datetime(2026, 10, 19, tz="UTC"),
    schedule=None,
    catchup=False,
    max_active_runs=1,
    tags=["thailand", "snapshot"],
) as dag:
    capture = run_stage.override(task_id="acquire_or_verify_snapshot")("snapshot")
    model = run_stage.override(task_id="build_and_test_warehouse")("warehouse")
    publish = run_stage.override(task_id="publish_local_dashboard")("publish")
    capture >> model >> publish
