select
    p.technology_name,
    count(distinct b.job_id) as jobs_with_title_mention,
    round(100.0 * count(distinct b.job_id) / max(t.total_jobs), 2) as share_of_observed_jobs_pct,
    'Technology names are matched only in job titles' as metric_scope
from {{ ref('stg_technology_patterns') }} p
left join {{ ref('bridge_job_technologies') }} b using (technology_name)
cross join (select count(*) as total_jobs from {{ ref('fact_jobs') }}) t
group by 1
