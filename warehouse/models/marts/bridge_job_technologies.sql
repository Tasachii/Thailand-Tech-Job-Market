select
    j.job_id,
    p.technology_name,
    'title_pattern' as match_method
from {{ ref('stg_jobs') }} j
cross join {{ ref('stg_technology_patterns') }} p
where regexp_matches(lower(j.title), p.title_regex)
