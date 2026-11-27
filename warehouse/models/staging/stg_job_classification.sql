select
    job_id,
    case
        when regexp_matches(lower(title), '(data engineer|analytics engineer|data platform|etl engineer)') then 'Data Engineering'
        when regexp_matches(lower(title), '(data scientist|machine learning|\bml engineer|\bai engineer|computer vision)') then 'Data Science & AI'
        when regexp_matches(lower(title), '(cyber|security engineer|security analyst|information security|iam )') then 'Cybersecurity'
        when regexp_matches(lower(title), '(devops|site reliability|\bsre\b|cloud engineer|platform engineer|infrastructure engineer)') then 'Cloud, Platform & DevOps'
        when regexp_matches(lower(title), '(qa engineer|quality assurance|test automation|\bsdet\b)') then 'Quality Engineering'
        when regexp_matches(lower(title), '(mobile|android|\bios\b)') then 'Mobile Engineering'
        when regexp_matches(lower(title), '(software|developer|programmer|full[ -]?stack|front[ -]?end|back[ -]?end|web engineer)') then 'Software Engineering'
        when regexp_matches(lower(title), '(network engineer|system administrator|systems administrator|database administrator|\bdba\b|it support|it specialist)') then 'IT Operations'
        when regexp_matches(lower(title), '(solutions? architect|technical program manager|engineering manager|head of engineering|cto)') then 'Technology Leadership & Architecture'
        else 'Other / Unmatched'
    end as role_family,
    case
        when regexp_matches(lower(title), '(intern|trainee|graduate|junior|entry[ -]?level|associate)') then 'Entry / Early Career'
        when regexp_matches(lower(title), '(principal|staff|lead|head|director|vp|vice president|chief|manager)') then 'Lead / Management'
        when regexp_matches(lower(title), '(senior|\bsr\.?\b)') then 'Senior'
        else 'Unspecified'
    end as seniority_group
from {{ ref('stg_jobs') }}
