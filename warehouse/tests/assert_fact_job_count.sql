select count(*) as actual_count
from {{ ref('fact_jobs') }}
having count(*) != 554
