"""Rebuild the dbt payload twice with opposite physical input orders."""

import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
MARTS = (
    "dashboard_overview", "agg_role_summary", "agg_technology_mentions",
    "agg_location_summary", "agg_salary_disclosure", "agg_source_distribution",
    "data_quality_summary",
)
COUNT_AND_KEYS = {
    "roles": ("observed_jobs", ("role_family", "seniority_group")),
    "technologies": ("jobs_with_title_mention", ("technology",)),
    "locations": ("observed_jobs", ("country", "region", "city", "is_city_missing")),
    "pay_units": ("observed_jobs", ("status", "currency", "interval")),
    "sources": ("observed_jobs", ("source_type",)),
}


def test_tied_groups_keep_exact_order_across_payload_rebuilds(tmp_path):
    sql = (ROOT / "warehouse/target/compiled/thailand_tech_job_market/models/marts/dashboard_payload.sql").read_text()
    # Use the same catalog name as the compiled dbt project. All writes are temporary.
    with duckdb.connect(str(tmp_path / "market.duckdb")) as connection:
        source = str(ROOT / "build/market.duckdb").replace("'", "''")
        connection.execute(f"attach '{source}' as original (read_only)")
        connection.execute("create schema marts")
        baseline = connection.sql("from original.marts.dashboard_payload").fetchall()[0]
        for direction in ("asc", "desc"):
            for table in MARTS:
                connection.execute(f"""
                    create or replace table marts.{table} as
                    select * from original.marts.{table} order by all {direction}
                """)
            result = connection.sql(sql)
            columns = result.columns
            rebuilt = result.fetchall()[0]
            assert rebuilt == baseline
            payload = dict(zip(columns, map(json.loads, rebuilt), strict=True))
            for name, (count, keys) in COUNT_AND_KEYS.items():
                rows = payload[name]
                assert len({row[count] for row in rows}) < len(rows), f"No tied groups in {name}"
                expected = sorted(rows, key=lambda row: (-row[count], *(row[k] for k in keys)))
                assert rows == expected, name
            metrics = [row["metric"] for row in payload["quality"]]
            assert metrics == sorted(set(metrics))
