select job_id, pay_min, pay_max, pay_quality_status
from {{ ref('fact_jobs') }}
where pay_min is not null
  and pay_max is not null
  and (pay_min <= 0 or pay_max <= 0 or pay_min > pay_max)
  and pay_quality_status != 'invalid_range'
