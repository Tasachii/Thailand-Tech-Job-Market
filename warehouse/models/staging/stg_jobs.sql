with typed as (
    select
        trim(cast(job_id as varchar)) as job_id,
        nullif(trim(cast(title as varchar)), '') as title,
        nullif(trim(cast(employer_name as varchar)), '') as employer_name,
        nullif(trim(cast(company_id as varchar)), '') as company_id,
        upper(nullif(trim(cast(location_country as varchar)), '')) as location_country,
        nullif(trim(cast(location_region as varchar)), '') as location_region,
        nullif(trim(cast(location_city as varchar)), '') as location_city,
        try_cast(pay_min as double) as pay_min,
        try_cast(pay_max as double) as pay_max,
        upper(nullif(trim(cast(pay_currency as varchar)), '')) as pay_currency,
        lower(nullif(trim(cast(pay_interval as varchar)), '')) as pay_interval,
        nullif(trim(cast(posting_url as varchar)), '') as posting_url,
        lower(nullif(trim(cast(source_type as varchar)), '')) as source_type,
        try_cast(posted_at as timestamptz) as posted_at,
        lower(nullif(trim(cast(work_arrangement as varchar)), '')) as work_arrangement,
        nullif(trim(cast(employment_type as varchar)), '') as employment_type,
        nullif(trim(cast(job_first_seen_at as varchar)), '') as job_first_seen_at,
        nullif(trim(cast(job_updated_at as varchar)), '') as job_updated_at
    from {{ ref('raw_jobs') }}
)
select
    *,
    coalesce(employer_name, 'Unknown') as employer_name_clean,
    coalesce(location_country, 'Unknown') as country_clean,
    coalesce(location_region, 'Unknown') as region_clean,
    coalesce(location_city, 'Unknown') as city_clean,
    coalesce(work_arrangement, 'unknown') as work_arrangement_clean,
    coalesce(employment_type, 'Unknown') as employment_type_clean,
    pay_min is not null and pay_max is not null as has_complete_pay_range,
    pay_min is not null or pay_max is not null as has_any_pay,
    case
        when pay_min is null and pay_max is null then 'not_disclosed'
        when pay_min is null or pay_max is null then 'partial_range'
        when pay_min <= 0 or pay_max <= 0 or pay_min > pay_max then 'invalid_range'
        when pay_currency is null
          or lower(pay_currency) in ('unknown', 'source_omitted', 'extraction_failed', 'unavailable')
          or pay_interval is null
          or lower(pay_interval) in ('unknown', 'source_omitted', 'extraction_failed', 'unavailable')
          then 'missing_unit'
        else 'complete_range'
    end as pay_quality_status
from typed
