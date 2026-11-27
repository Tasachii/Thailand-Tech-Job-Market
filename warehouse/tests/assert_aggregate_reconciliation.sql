with checks as (
    select 'role' as aggregate_name, sum(observed_jobs) as observed_jobs
    from {{ ref('agg_role_summary') }}
    union all
    select 'location', sum(observed_jobs)
    from {{ ref('agg_location_summary') }}
    union all
    select 'salary', sum(observed_jobs)
    from {{ ref('agg_salary_disclosure') }}
    union all
    select 'source', sum(observed_jobs)
    from {{ ref('agg_source_distribution') }}
)
select * from checks where observed_jobs != 554
