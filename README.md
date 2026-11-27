# Thailand Tech Job Market Intelligence

I wanted to see what a public snapshot could tell me about tech jobs in Thailand. I built a pipeline for 554 postings and a dashboard that shows employers, locations, roles, technologies mentioned in job titles, and pay disclosure. All 554 postings count toward the totals, including the 34 that have no employer name.

Only four postings list pay: two give an hourly range in US dollars, one gives an annual range in US dollars, and one gives a monthly range in baht. I kept the ranges separate and made pay disclosure a dashboard metric instead of turning them into one misleading salary figure.

**Open the dashboard:** [online](https://tasachii.github.io/thailand-tech-job-market/dashboard/) · [as a local HTML file](dashboard/index.html) · [download the data and read its attribution](data/derived/)

![Dashboard showing 554 observed jobs, 135 reported employer names, 51 reported city values and 0.7% pay disclosure](docs/images/dashboard.png)

## What I found

| Finding | What it means |
| --- | --- |
| 554 job IDs and 551 posting URLs | Some URLs belong to more than one publisher job ID, so I do not merge jobs by URL. |
| 135 reported employer names | Another 34 postings have no employer name. They appear as Unknown and still count toward the total of 554. |
| 452 postings state a city and 222 state a region | City is missing from 102 postings and region is missing from 332. The 51 different city values keep the publisher's original spellings. |
| 44 titles mention at least one technology in the project's dictionary | One title can mention several technologies. The other 510 titles do not match the dictionary. |
| 4 postings list pay and 550 do not | Pay coverage is 4 out of 554, or 0.72%. Missing pay stays empty in the CSV. |

## What this snapshot cannot show

This is one snapshot from 19 October 2026, not a trend over time or a count of every tech job in Thailand. Headcount Labs selected jobs with approximate English title patterns, so Thai-language and unusual titles may be missing. The project groups roles and finds technologies from job titles only; it does not have job-description text.

Every row has Thailand as its first listed country. The source URLs show the postings as they appeared in this release. See the [publisher's selection rules](https://huggingface.co/datasets/HeadcountLabs/tech-jobs/blob/ecbc6879abfc723db4fc4cf70ccb19314a923afe/README.md) and the [source check](docs/source-feasibility.md) for the exact revision, fields, and limits.

## Run it locally

You need Python 3.12 and Make on macOS or Linux. The first build downloads one revision-pinned Parquet file of about 49 MB from the publisher's public repository. Later builds verify the saved snapshot and can run offline.

```sh
make install
make build
make test
```

The checked-in dashboard is a normal HTML file, so you can also open [dashboard/index.html](dashboard/index.html) without running a server.

To run the same three stages through Airflow, install its separate environment and start the local DAG test:

```sh
make install-airflow
make airflow-test
```

Airflow uses SQLite for its local metadata and exits after one run.

## How the pipeline works

| Stage | What it does |
| --- | --- |
| Capture | Python checks the publisher revision and Parquet checksum, keeps 18 fields, and reads the Thailand rows in batches of 100. It checks that every job ID is a unique UUID, checks the finished data again, then publishes the JSONL file and its manifest together. |
| Model | dbt builds employer and location tables, one fact row per job ID, and a link between jobs and technologies mentioned in their titles. Its tests check totals, missing values, pay units, and role counts. |
| Publish | The DuckDB models produce the HTML dashboard and a sorted CSV. The release manifest records the source revision and file checksums. A failed dbt test stops the pipeline before it replaces the published files. |

I chose DuckDB so the whole analysis can run on a laptop. Airflow calls the same stage commands as the local build. Raw downloads, database files, and Airflow metadata stay on the local machine.

[Python ingestion](src/thai_jobs/ingest.py) · [dbt models](warehouse/models/) · [Airflow DAG](dags/thailand_tech_snapshot.py) · [release manifest](data/derived/manifest.json)

## Data and licence

Job data: Headcount Labs (https://headcountlabs.com), ODbL 1.0. Job descriptions belong to their employers. Location data © OpenStreetMap contributors and Overture Maps.

The derivative CSV is shared under ODbL 1.0. Headcount Labs licenses its own field values under DbCL 1.0. Employer trademarks and personal data remain subject to their own rights. [Publisher licence](https://headcountlabs.com/license/) · [derivative data notes](data/derived/README.md)
