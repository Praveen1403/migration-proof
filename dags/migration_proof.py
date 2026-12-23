"""Run the final dbt models on the seed data, then the dbt tests.

The final models are the corrected versions, and the automatic one where that matched. This shows
the project runs; whether its output is right is in reports/summary.md. Start it with
`make airflow`, which sets the paths.
"""

from datetime import timedelta
from pathlib import Path

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

ROOT = Path(__file__).resolve().parents[1]
DBT = f'"{ROOT}/.venv/bin/dbt"'  # dbt has its own environment: its packages clash with Airflow's
ARGS = (f'--project-dir "{ROOT}/dbt" --profiles-dir "{ROOT}/dbt" '
        f'--target-path "{ROOT}/.work/airflow/dbt-target" --log-path "{ROOT}/.work/airflow/dbt-logs"')
RAW = "path:models/raw"
# Only the raw models, kept in the repo as they are, may read files. No converted model may.
STEPS = {"dbt_raw": (f"run --select {RAW}", "true"),
         "dbt_run": (f"run --exclude {RAW}", "false"),
         "dbt_test": ("test", "false")}

with DAG("migration_proof", schedule=None) as dag:
    raw, run, test = (
        BashOperator(task_id=name, bash_command=f"{DBT} {step} {ARGS}", cwd=f"{ROOT}/dbt",
                     env={"PROOF_DB": f"{ROOT}/.work/airflow/migration.duckdb",
                          "PROOF_EXTERNAL_ACCESS": access, "PROOF_MODELS": "final",
                          "DO_NOT_TRACK": "1"},
                     append_env=True, execution_timeout=timedelta(minutes=5))
        for name, (step, access) in STEPS.items())
    raw >> run >> test
