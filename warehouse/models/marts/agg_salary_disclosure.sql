select
    pay_quality_status,
    coalesce(pay_currency, 'Unknown') as currency,
    coalesce(pay_interval, 'unknown') as pay_interval,
    count(*) as observed_jobs,
    round(100.0 * count(*) / sum(count(*)) over (), 2) as share_of_observed_jobs_pct,
    min(pay_min) as minimum_published_lower_bound,
    median(pay_min) as median_published_lower_bound,
    median(pay_max) as median_published_upper_bound,
    max(pay_max) as maximum_published_upper_bound
from {{ ref('fact_jobs') }}
group by 1, 2, 3
