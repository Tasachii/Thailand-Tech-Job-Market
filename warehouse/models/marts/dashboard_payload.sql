select
    (select to_json(o) from {{ ref('dashboard_overview') }} o) as overview,
    (select to_json(list(struct_pack(
        role_family := role_family,
        seniority_group := seniority_group,
        observed_jobs := observed_jobs,
        share_pct := share_of_observed_jobs_pct
    ) order by observed_jobs desc, role_family, seniority_group))
     from {{ ref('agg_role_summary') }}) as roles,
    (select to_json(list(struct_pack(
        technology := technology_name,
        jobs_with_title_mention := jobs_with_title_mention,
        share_pct := share_of_observed_jobs_pct
    ) order by jobs_with_title_mention desc, technology_name))
     from {{ ref('agg_technology_mentions') }}
     where jobs_with_title_mention > 0) as technologies,
    (select to_json(list(struct_pack(
        country := country,
        region := region,
        city := city,
        is_city_missing := is_city_missing,
        observed_jobs := observed_jobs,
        share_pct := share_of_observed_jobs_pct
    ) order by observed_jobs desc, country, region, city, is_city_missing))
     from {{ ref('agg_location_summary') }}) as locations,
    (select to_json(list(struct_pack(
        status := pay_quality_status,
        currency := currency,
        interval := pay_interval,
        observed_jobs := observed_jobs,
        share_pct := share_of_observed_jobs_pct,
        minimum_lower_bound := minimum_published_lower_bound,
        median_lower_bound := median_published_lower_bound,
        median_upper_bound := median_published_upper_bound,
        maximum_upper_bound := maximum_published_upper_bound
    ) order by observed_jobs desc, pay_quality_status, currency, pay_interval))
     from {{ ref('agg_salary_disclosure') }}) as pay_units,
    (select to_json(list(struct_pack(
        source_type := source_type,
        observed_jobs := observed_jobs,
        share_pct := share_of_observed_jobs_pct
    ) order by observed_jobs desc, source_type))
     from {{ ref('agg_source_distribution') }}) as sources,
    (select to_json(list(struct_pack(metric := metric, value := metric_value) order by metric))
     from {{ ref('data_quality_summary') }}) as quality
