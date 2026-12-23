.PHONY: legacy test seed prove prove-all airflow automatic
# Everything Airflow writes stays in .work/, and nothing is reported to anyone.
AIRFLOW_ENV = AIRFLOW_HOME="$(CURDIR)/.work/airflow" AIRFLOW__CORE__DAGS_FOLDER="$(CURDIR)/dags" \
	AIRFLOW__CORE__LOAD_EXAMPLES=False AIRFLOW__USAGE_DATA_COLLECTION__ENABLED=False \
	SCARF_ANALYTICS=false DO_NOT_TRACK=1
WITH_DB = trap "docker compose down -v" EXIT; docker compose up -d --wait &&

legacy:
	@$(WITH_DB) uv run python -m legacy.run

test:
	@$(WITH_DB) uv run pytest -q

# Postgres is only needed to prepare the data, so it is down before the model is loaded.
# REPLAY=1 uses the recorded model answers.
prove:
	@test -n "$(JOB)" || { echo "usage: make prove JOB=<name>"; exit 2; }
	@$(WITH_DB) uv run python -m proof.run prepare $(JOB)
	@uv run python -m proof.run prove $(JOB)

prove-all:
	@$(WITH_DB) uv run python -m proof.run prepare
	@uv run python -m proof.run prove

# Rewrites the frozen seed data. Not needed to use the project.
seed:
	uv run python -m legacy.seed

# No Docker or model needed. A fresh database each time, so nothing is left over from an older run.
airflow:
	@uv sync -q
	@test -x .work/airflow-venv/bin/airflow || { uv venv -q --python 3.12 .work/airflow-venv && \
		uv pip install -q --python .work/airflow-venv -r requirements-airflow.txt; }
	@rm -rf .work/airflow && mkdir -p .work/airflow
	@$(AIRFLOW_ENV) .work/airflow-venv/bin/airflow db migrate > .work/airflow/migrate.log 2>&1 \
		|| { cat .work/airflow/migrate.log; exit 1; }
	@$(AIRFLOW_ENV) .work/airflow-venv/bin/airflow dags test migration_proof

# The same dbt tests on the automatic conversions, in their own database. They pass, although the
# proof finds differences: a green dbt test is not a match.
automatic: export PROOF_DB = $(CURDIR)/.work/automatic/migration.duckdb
automatic: export PROOF_MODELS = automatic
automatic: export DO_NOT_TRACK = 1
automatic: DBT = cd dbt && uv run dbt
automatic: DIRS = --profiles-dir . --target-path ../.work/automatic/target --log-path ../.work/automatic/logs
automatic:
	@rm -rf .work/automatic && mkdir -p .work/automatic
	@export PROOF_EXTERNAL_ACCESS=true; $(DBT) run --select path:models/raw $(DIRS)
	@$(DBT) run --exclude path:models/raw $(DIRS)
	@$(DBT) test $(DIRS)
