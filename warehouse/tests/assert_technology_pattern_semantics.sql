with examples(title, technology_name, should_match) as (
    values
        ('C# Developer', 'C#', true),
        ('.NET Developer', '.NET', true),
        ('.NET Developer', 'C#', false),
        ('Go Engineer', 'Go', true),
        ('Golang Engineer', 'Go', true),
        ('Go-to-market Manager', 'Go', false),
        ('Node.js Developer', 'Node.js', true),
        ('Anode Engineer', 'Node.js', false)
), evaluated as (
    select
        e.*,
        regexp_matches(lower(e.title), p.title_regex) as actual_match
    from examples e
    join {{ ref('stg_technology_patterns') }} p using (technology_name)
)
select *
from evaluated
where actual_match != should_match
