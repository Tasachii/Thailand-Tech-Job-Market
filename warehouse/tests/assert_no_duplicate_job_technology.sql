select job_id, technology_name, count(*) as duplicate_count
from {{ ref('bridge_job_technologies') }}
group by 1, 2
having count(*) > 1
