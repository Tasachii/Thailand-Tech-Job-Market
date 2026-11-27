"""Rebuild the approved Thailand snapshot from the project root or any directory."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
DATE = "2026-10-19"
RAW = ROOT / "data" / "raw" / DATE
DERIVED = ROOT / "data" / "derived"
STAGES = ("snapshot", "warehouse", "publish")


def run(*args: str) -> None:
    env = {
        **os.environ,
        "THAI_JOBS_ROOT": str(ROOT),
        "PYTHONPATH": str(ROOT / "src"),
        "DBT_SEND_ANONYMOUS_USAGE_STATS": "false",
        "TZ": "UTC",
    }
    subprocess.run(args, check=True, cwd=ROOT, env=env)


def snapshot() -> None:
    args = ("--verify",) if RAW.exists() else ()
    run(sys.executable, "-m", "thai_jobs.ingest", *args)


def warehouse() -> None:
    run(sys.executable, "-m", "thai_jobs.ingest", "--verify")
    (ROOT / "build").mkdir(exist_ok=True)
    dbt = Path(sys.executable).parent / "dbt"
    run(str(dbt), "build", "--project-dir", "warehouse", "--profiles-dir", "warehouse")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def publish() -> None:
    import duckdb

    database = ROOT / "build" / "market.duckdb"
    DERIVED.mkdir(parents=True, exist_ok=True)
    name = f"thailand_tech_jobs_{DATE}.csv"
    # Only replace release files after all queries and the dashboard render succeed.
    with tempfile.TemporaryDirectory(dir=ROOT / "build") as temp:
        stage = Path(temp)
        with duckdb.connect(str(database), read_only=True) as conn:
            conn.execute("SET TimeZone='UTC'")
            summary = conn.execute("""
                select count(*), count(distinct job_id), min(dataset_revision),
                       count(distinct dataset_revision)
                from marts.fact_jobs
            """).fetchall()[0]
            rows, unique_ids, revision, revision_count = summary
            if rows != 554 or unique_ids != rows or revision_count != 1:
                raise ValueError(f"Unexpected release grain or lineage: {summary}")
            query = """
                select j.* exclude (employer_key, location_key),
                       t.title_technology_mentions
                from marts.fact_jobs j
                left join (
                    select job_id, string_agg(technology_name, ' | ' order by technology_name)
                        as title_technology_mentions
                    from marts.bridge_job_technologies group by job_id
                ) t using (job_id)
                order by j.job_id
            """
            conn.sql(query).write_csv(str(stage / name), header=True)
        run(sys.executable, "dashboard/build.py", "--output", str(stage / "index.html"))
        source = json.loads((RAW / "manifest.json").read_text(encoding="utf-8"))
        manifest = {
            "dataset": "HeadcountLabs/tech-jobs",
            "revision": revision,
            "snapshot_date": DATE,
            "filter": "first listed location_country = TH",
            "distinct_job_ids": unique_ids,
            "source_url": source["source_url"],
            "source_parquet_sha256": source["source_sha256"],
            "source_projection_sha256": sha256(RAW / "jobs.jsonl"),
            "derivative_file": name,
            "derivative_sha256": sha256(stage / name),
            "license": "https://opendatacommons.org/licenses/odbl/1-0/",
        }
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        (stage / name).replace(DERIVED / name)
        (stage / "manifest.json").replace(DERIVED / "manifest.json")
        (stage / "index.html").replace(ROOT / "dashboard" / "index.html")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=(*STAGES, "all"), nargs="?", default="all")
    stage = parser.parse_args().stage
    steps = {"snapshot": snapshot, "warehouse": warehouse, "publish": publish}
    for name in STAGES if stage == "all" else (stage,):
        steps[name]()


if __name__ == "__main__":
    main()
