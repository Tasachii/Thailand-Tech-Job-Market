select job_id, pay_currency, pay_interval, pay_quality_status
from {{ ref('fact_jobs') }}
where pay_quality_status = 'complete_range'
  and (
      pay_currency is null
      or lower(pay_currency) in ('unknown', 'source_omitted', 'extraction_failed', 'unavailable')
      or pay_interval is null
      or lower(pay_interval) in ('unknown', 'source_omitted', 'extraction_failed', 'unavailable')
  )
