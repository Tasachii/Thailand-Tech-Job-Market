select job_id, dataset_name, dataset_revision, snapshot_date
from {{ ref('fact_jobs') }}
where dataset_name != 'HeadcountLabs/tech-jobs'
   or dataset_revision != 'ecbc6879abfc723db4fc4cf70ccb19314a923afe'
   or snapshot_date != date '2026-10-19'
