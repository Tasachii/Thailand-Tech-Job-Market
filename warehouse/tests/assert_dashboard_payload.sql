with invalid_payload as (
    select *
    from {{ ref('dashboard_payload') }}
    where overview is null
   or roles is null
   or technologies is null
   or locations is null
   or pay_units is null
   or sources is null
   or quality is null
   or json_extract_string(overview, '$.snapshot_date') != '2026-10-19'
   or json_extract_string(overview, '$.dataset_revision') != 'ecbc6879abfc723db4fc4cf70ccb19314a923afe'
       or cast(json_extract_string(overview, '$.total_jobs') as integer) != 554
), invalid_count as (
    select null as overview, null as roles, null as technologies, null as locations,
           null as pay_units, null as sources, null as quality
    from {{ ref('dashboard_payload') }}
    having count(*) != 1
)
select * from invalid_payload
union all
select * from invalid_count
