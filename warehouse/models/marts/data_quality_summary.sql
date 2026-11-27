with jobs as (select * from {{ ref('fact_jobs') }}),
locations as (
    select f.job_id, l.is_city_missing
    from jobs f join {{ ref('dim_locations') }} l using (location_key)
)
select 'observed_jobs' as metric, count(*)::double as metric_value from jobs
union all select 'unique_job_ids', count(distinct job_id)::double from jobs
union all select 'missing_title_jobs', count(*) filter (where title is null)::double from jobs
union all select 'missing_city_jobs', count(*) filter (where is_city_missing)::double from locations
union all select 'jobs_with_any_pay', count(*) filter (where has_any_pay)::double from jobs
union all select 'jobs_with_complete_pay', count(*) filter (where has_complete_pay_range)::double from jobs
union all select 'jobs_with_posted_date', count(*) filter (where posted_at is not null)::double from jobs
union all select 'jobs_with_title_technology_mention', count(distinct job_id)::double from {{ ref('bridge_job_technologies') }}
union all select 'jobs_without_title_technology_mention',
    (select count(*) from jobs) - count(distinct job_id)::double
from {{ ref('bridge_job_technologies') }}
