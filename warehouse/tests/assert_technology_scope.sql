select *
from {{ ref('agg_technology_mentions') }}
where metric_scope != 'Technology names are matched only in job titles'
