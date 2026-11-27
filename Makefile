PYTHON ?= python3.12
export THAI_JOBS_ROOT := $(CURDIR)
export AIRFLOW_HOME := $(CURDIR)/.airflow
export AIRFLOW__CORE__DAGS_FOLDER := $(CURDIR)/dags
export AIRFLOW__CORE__LOAD_EXAMPLES := False
export AIRFLOW__CORE__EXECUTOR := LocalExecutor
export AIRFLOW__CORE__PARALLELISM := 1
export AIRFLOW__CORE__MAX_ACTIVE_TASKS_PER_DAG := 1
export AIRFLOW__METRICS__STATSD_ON := False
export AIRFLOW__USAGE_DATA_COLLECTION__ENABLED := False
export PYTHONPATH := $(CURDIR)/src
ifeq ($(shell uname -s),Darwin)
export SSL_CERT_FILE ?= /etc/ssl/cert.pem
endif

.PHONY: install build test install-airflow airflow-test
install:
	$(PYTHON) -m venv .venv
	.venv/bin/python -m pip install -r requirements.txt

build:
	.venv/bin/python pipeline.py all

test:
	.venv/bin/python -m pytest -q tests dashboard/test_build.py

install-airflow:
	$(PYTHON) -m venv .venv-airflow
	.venv-airflow/bin/python -m pip install apache-airflow==3.4.0 --constraint https://raw.githubusercontent.com/apache/airflow/constraints-3.4.0/constraints-3.12.txt

airflow-test:
	.venv-airflow/bin/airflow db migrate
	.venv-airflow/bin/airflow dags test thailand_tech_snapshot
