select
    md5(concat_ws('|', country_clean, region_clean, city_clean)) as location_key,
    country_clean as country,
    region_clean as region,
    city_clean as city,
    city_clean = 'Unknown' as is_city_missing,
    count(*) as observed_job_count
from {{ ref('stg_jobs') }}
group by 1, 2, 3, 4, 5
