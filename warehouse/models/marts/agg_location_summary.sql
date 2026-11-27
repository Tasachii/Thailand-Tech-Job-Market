select
    l.country,
    l.region,
    l.city,
    l.is_city_missing,
    count(*) as observed_jobs,
    round(100.0 * count(*) / sum(count(*)) over (), 2) as share_of_observed_jobs_pct
from {{ ref('fact_jobs') }} f
join {{ ref('dim_locations') }} l using (location_key)
group by 1, 2, 3, 4
