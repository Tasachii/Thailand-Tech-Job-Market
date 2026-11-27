select
    count(*) as total_jobs,
    count(distinct employer_name) filter (where employer_name != 'Unknown') as reported_employers,
    count(distinct employer_name) filter (where employer_name != 'Unknown') as distinct_employers,
    count(distinct posting_url) as distinct_posting_urls,
    count(*) filter (where employer_name = 'Unknown') as missing_employer_jobs,
    count(distinct location_city) filter (where not is_city_missing) as distinct_cities,
    count(*) filter (where not is_city_missing) as jobs_with_city,
    count(*) filter (where is_city_missing) as missing_city_jobs,
    count(*) filter (where is_region_missing) as missing_region_jobs,
    count(*) filter (where has_any_pay) as jobs_with_pay,
    count(*) filter (where not has_any_pay) as missing_pay_jobs,
    max(snapshot_date) as snapshot_date,
    max(dataset_revision) as dataset_revision
from {{ ref('fact_jobs') }}
