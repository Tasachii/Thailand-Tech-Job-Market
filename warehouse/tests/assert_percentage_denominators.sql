with percentages as (
    select 'role' as metric, observed_jobs, share_of_observed_jobs_pct
    from {{ ref('agg_role_summary') }}
    union all
    select 'location', observed_jobs, share_of_observed_jobs_pct
    from {{ ref('agg_location_summary') }}
    union all
    select 'salary', observed_jobs, share_of_observed_jobs_pct
    from {{ ref('agg_salary_disclosure') }}
    union all
    select 'source', observed_jobs, share_of_observed_jobs_pct
    from {{ ref('agg_source_distribution') }}
    union all
    select 'technology', jobs_with_title_mention, share_of_observed_jobs_pct
    from {{ ref('agg_technology_mentions') }}
)
select *
from percentages
where abs(share_of_observed_jobs_pct - round(100.0 * observed_jobs / 554, 2)) > 0.001
