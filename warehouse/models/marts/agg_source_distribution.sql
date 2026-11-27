select
    coalesce(source_type, 'unknown') as source_type,
    count(*) as observed_jobs,
    round(100.0 * count(*) / sum(count(*)) over (), 2) as share_of_observed_jobs_pct
from {{ ref('fact_jobs') }}
group by 1
