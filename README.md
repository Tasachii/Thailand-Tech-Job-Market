# Thailand Tech Job Market Intelligence

Only four of the 554 jobs in this snapshot disclosed pay. Two gave an hourly range in US dollars, one gave an annual range in US dollars, and one gave a monthly range in baht. I kept those units separate and made disclosure itself a dashboard metric. With a sample this thin, a single salary figure would tell a misleading story.

The project follows tech jobs from Headcount Labs’ **19 October 2026** release through Python ingestion, a DuckDB warehouse, dbt tests and an offline dashboard. Every row has Thailand as its first listed country. Open the dashboard locally or inspect the row behind a chart in the downloadable CSV. [Live dashboard](https://tasachii.github.io/thailand-tech-job-market/dashboard/) · [Dashboard](dashboard/index.html) · [Downloadable data and attribution](data/derived/)

![Dashboard showing 554 observed jobs, 135 reported employer names, 51 reported city values and 0.7% pay disclosure](docs/images/dashboard.png)

## What the postings show

| Observation | Reading the number |
| --- | --- |
| 554 distinct job IDs, 551 distinct posting URLs | A URL can appear under more than one publisher job ID. Deduplicating by URL would lose jobs. |
| 135 distinct reported employer names | 34 jobs have an unknown employer. Those jobs stay in every overall denominator. |
| 452 jobs state a city, 222 state a region | 102 city values and 332 region values are missing. The 51 distinct city values retain the publisher’s spellings. |
| 44 titles mention a technology in the project’s dictionary | A title can match several technologies. The other 510 titles provide no match to these patterns. |
| 4 jobs disclose pay, 550 omit it | Coverage is 4 ÷ 554, or 0.72%. Missing bounds remain empty in the CSV. |

The publisher selected tech jobs using approximate English title patterns. That affects which Thai-language and uncommon titles enter the dataset. Role families and technology mentions are derived from the titles that survived this selection. The release contains one observation date, and the source URLs identify postings as they appeared then. [Publisher’s selection rules](https://huggingface.co/datasets/HeadcountLabs/tech-jobs/blob/ecbc6879abfc723db4fc4cf70ccb19314a923afe/README.md) · [Source feasibility check](docs/source-feasibility.md)

## Rebuild it

The checked-in HTML opens directly in a browser. A rebuild uses Python 3.12 and Make on macOS or Linux. The first build downloads one revision-pinned Parquet file, about 49 MB, from the public publisher repository. Subsequent builds verify the local snapshot and run offline.

```sh
make install
make build
make test
```

To exercise the three stages as a real Airflow DAG, install its constraints in the separate environment and run the local DAG test. It uses SQLite for orchestration metadata and exits after one run.

```sh
make install-airflow
make airflow-test
```

## From source to dashboard

| Stage | What happens |
| --- | --- |
| Capture | Python checks the publisher revision and Parquet checksum, selects 18 fields and reads the Thailand rows in batches of 100. It checks UUID uniqueness and a second checksum before publishing the JSONL and its manifest together. |
| Model | dbt builds employer and location dimensions, one fact per job ID, and a bridge from jobs to title-mentioned technologies. Tests reconcile source totals, pay units, missing fields and role counts. |
| Publish | The same DuckDB marts feed the HTML and the sorted CSV. The release manifest records the publisher revision and checksums. A failed dbt test stops the normal pipeline before publication. |

I use DuckDB because a reviewer can reproduce the whole analysis on a laptop. Airflow runs the same stage commands as the local build. Raw captures, database files and orchestration metadata stay local. [Ingestion](src/thai_jobs/ingest.py) · [dbt models](warehouse/models/) · [Airflow DAG](dags/thailand_tech_snapshot.py) · [Release manifest](data/derived/manifest.json)

## Data licence

Job data: Headcount Labs (https://headcountlabs.com), ODbL 1.0. Job descriptions belong to their employers. Location data © OpenStreetMap contributors and Overture Maps. The derivative CSV is shared under ODbL 1.0. Headcount Labs licenses its own field values under DbCL 1.0. [Publisher licence](https://headcountlabs.com/license/) · [Derivative data notes](data/derived/README.md)
