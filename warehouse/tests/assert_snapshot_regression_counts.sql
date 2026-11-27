with actual as (
    select
        count(*) as total_jobs,
        count(distinct job_id) as distinct_job_ids,
        count(distinct posting_url) as distinct_posting_urls,
        count(*) filter (where employer_name = 'Unknown') as missing_employer_jobs,
        count(distinct employer_name) filter (where employer_name != 'Unknown') as distinct_reported_employers,
        count(*) filter (where is_city_missing) as missing_city_jobs,
        count(*) filter (where is_region_missing) as missing_region_jobs,
        count(*) filter (where has_any_pay) as jobs_with_pay
    from {{ ref('fact_jobs') }}
)
select *
from actual
where total_jobs != 554
   or distinct_job_ids != 554
   or distinct_posting_urls != 551
   or missing_employer_jobs != 34
   or distinct_reported_employers != 135
   or missing_city_jobs != 102
   or missing_region_jobs != 332
   or jobs_with_pay != 4
