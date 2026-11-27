select
    md5(lower(employer_name_clean)) as employer_key,
    employer_name_clean as employer_name,
    max(company_id) as publisher_company_id,
    count(*) as observed_job_count
from {{ ref('stg_jobs') }}
group by 1, 2
