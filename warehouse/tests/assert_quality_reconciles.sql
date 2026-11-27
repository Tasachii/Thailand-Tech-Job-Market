select metric, metric_value
from {{ ref('data_quality_summary') }}
where metric in ('observed_jobs', 'unique_job_ids') and metric_value != 554
