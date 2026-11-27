# Local release handoff

## Reproduction

From the repository root, run the commands below with Python 3.12 and Make. The first build needs anonymous HTTPS access to Hugging Face. An existing verified capture supports offline rebuilds after dependency installation. For a separate checkout with a verified copy of the original Parquet, use the alternate capture command below before running the build.

```sh
make install
make build
make test
make install-airflow
make airflow-test
git diff --exit-code -- dashboard/index.html data/derived
```

```sh
PYTHONPATH=src .venv/bin/python -m thai_jobs.ingest --source-parquet /path/to/part-0.parquet
```

| Item | Location |
| --- | --- |
| Source release | HeadcountLabs/tech-jobs, `ecbc6879abfc723db4fc4cf70ccb19314a923afe`, `data/part-0.parquet` |
| Local immutable capture and receipt | `data/raw/2026-10-19/jobs.jsonl` and `manifest.json` in the same directory |
| Local warehouse | `build/market.duckdb`, schemas `raw`, `staging`, `marts` |
| Public derivative and checksums | [CSV](data/derived/thailand_tech_jobs_2026-10-19.csv) · [Release receipt](data/derived/manifest.json) |
| Browser entry | [dashboard/index.html](dashboard/index.html). For Pages, serve `dashboard/`, `data/derived/` and `docs/` as siblings under the same site root. The dashboard links to the [full credit](data/derived/attribution.html) and CSV. |
| Airflow entry | DAG `thailand_tech_snapshot` in [dags/thailand_tech_snapshot.py](dags/thailand_tech_snapshot.py). Manual trigger, three sequential tasks, one active run. |

## Acceptance evidence

The five-row anonymous viewer check and the complete pinned Parquet agree on **554** first-location Thailand jobs. The 48,962,572-byte Parquet has SHA-256 `12c8391439d58ce24698c17e88b7c63bcccfdfbf7a1001cafce55a663c084a1e`. The sorted 18-field JSONL has SHA-256 `9afaba6a09f8b0673662e3d85eeaea9f227d2ce96ab43c2fa444a1b7ce0d9fc0`. A larger viewer page timed out during feasibility testing, so production acquisition verifies the publisher revision API and its immutable file. It reads the selected rows in six local batches.

The full dbt build produced 16 models and passed 32 tests. Eleven Python tests passed, including a regression that rebuilds the payload from real tied groups in opposite physical orders and checks every array’s exact order. The real DAG completed snapshot verification, dbt build/tests and the local release. Browser checks cover the 390 px layout, keyboard tab navigation, share toggling and location filtering. An unmatched city search gives a visible, politely announced recovery hint. Clearing the search restores the 20 displayed cities. The checked-in workflow runs the pipeline and the DAG and compares the regenerated release files with Git. [CI workflow](.github/workflows/verify.yml)

Use 554 distinct job IDs as the denominator. Independently verified totals are 551 distinct posting URLs, 135 reported employer names, 34 jobs without employer, 102 without city, 332 without region, and four with pay. The four pay rows span three currency/interval combinations. Technology counts cover dictionary matches in titles. Refer to the [source gate](docs/source-feasibility.md) for coverage, excluded fields and licence terms.
