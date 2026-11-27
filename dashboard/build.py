"""Build the offline dashboard from dbt-produced DuckDB marts.

The generated page has no runtime dependency on DuckDB or the network. The
build fails when a required mart or metric is absent so a stale or invented
number cannot quietly enter the published dashboard.
"""

from __future__ import annotations

import argparse
import html
import json
import math
from pathlib import Path
from typing import Any, Iterable


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATABASE = PROJECT_ROOT / "build" / "market.duckdb"
DEFAULT_OUTPUT = Path(__file__).resolve().parent / "index.html"
SNAPSHOT_DATE = "2026-10-19"
EXPECTED_JOBS = 554
EXPECTED_REVISION = "ecbc6879abfc723db4fc4cf70ccb19314a923afe"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    return parser.parse_args()


def find_relation(connection: Any, candidates: Iterable[str]) -> str:
    relations = connection.execute(
        """
        select table_schema, table_name
        from information_schema.tables
        where table_schema not in ('information_schema', 'pg_catalog')
        """
    ).fetchall()
    lookup = {name.lower(): f'"{schema}"."{name}"' for schema, name in relations}
    for candidate in candidates:
        if candidate.lower() in lookup:
            return lookup[candidate.lower()]
    available = ", ".join(sorted(lookup)) or "none"
    raise RuntimeError(
        f"Required dashboard mart not found. Tried {list(candidates)}. "
        f"Available relations: {available}"
    )


def query_rows(connection: Any, candidates: Iterable[str]) -> list[dict[str, Any]]:
    relation = find_relation(connection, candidates)
    cursor = connection.execute(f"select * from {relation}")
    columns = [item[0] for item in cursor.description]
    return [dict(zip(columns, row, strict=True)) for row in cursor.fetchall()]


def pick(row: dict[str, Any], *names: str, default: Any = None) -> Any:
    lowered = {key.lower(): value for key, value in row.items()}
    for name in names:
        if name.lower() in lowered:
            return lowered[name.lower()]
    return default


def require_number(row: dict[str, Any], label: str, *names: str) -> float:
    value = pick(row, *names)
    if value is None:
        raise RuntimeError(f"Missing required metric {label}; expected one of {names}")
    return float(value)


def clean_distribution(
    rows: list[dict[str, Any]],
    label_names: tuple[str, ...],
    count_names: tuple[str, ...] = ("job_count", "jobs", "count"),
) -> list[dict[str, Any]]:
    grouped: dict[str, int] = {}
    for row in rows:
        label = pick(row, *label_names, default="Unknown")
        count = require_number(row, "distribution count", *count_names)
        key = str(label or "Unknown")
        grouped[key] = grouped.get(key, 0) + int(count)
    cleaned = [{"label": label, "count": count} for label, count in grouped.items()]
    return sorted(cleaned, key=lambda item: (-item["count"], item["label"].lower(), item["label"]))


def load_payload(database: Path) -> dict[str, Any]:
    try:
        import duckdb
    except ModuleNotFoundError as exc:
        raise RuntimeError("Install project dependencies before building the dashboard") from exc

    if not database.exists():
        raise RuntimeError(f"DuckDB warehouse does not exist: {database}")

    connection = duckdb.connect(str(database), read_only=True)
    try:
        payload_rows = query_rows(connection, ("dashboard_payload",))
        if len(payload_rows) != 1:
            raise RuntimeError("The dashboard payload mart must contain exactly one row")
        packed = {
            key: json.loads(value) if isinstance(value, str) else value
            for key, value in payload_rows[0].items()
        }
        overview = packed["overview"]
        total_jobs = int(require_number(overview, "total jobs", "total_jobs", "job_count", "jobs"))
        if total_jobs != EXPECTED_JOBS:
            raise RuntimeError(f"Expected {EXPECTED_JOBS} jobs, found {total_jobs}")
        snapshot_date = str(pick(overview, "snapshot_date"))
        dataset_revision = str(pick(overview, "dataset_revision"))
        if snapshot_date != SNAPSHOT_DATE:
            raise RuntimeError(f"Expected snapshot {SNAPSHOT_DATE}, found {snapshot_date}")
        if dataset_revision != EXPECTED_REVISION:
            raise RuntimeError(f"Expected dataset revision {EXPECTED_REVISION}, found {dataset_revision}")

        employers = int(
            require_number(overview, "reported employers", "reported_employers", "distinct_reported_employers")
        )
        missing_employer_jobs = int(
            require_number(overview, "missing employer jobs", "missing_employer_jobs")
        )
        jobs_with_pay = int(
            require_number(overview, "jobs with pay", "jobs_with_pay", "pay_disclosed_jobs", "pay_job_count")
        )
        missing_pay_jobs = int(require_number(overview, "missing pay jobs", "missing_pay_jobs"))
        if jobs_with_pay + missing_pay_jobs != total_jobs:
            raise RuntimeError("Pay completeness metrics do not reconcile to total jobs")
        cities = int(
            require_number(overview, "distinct cities", "distinct_cities", "city_count", "cities")
        )
        rows_with_city = int(
            require_number(overview, "rows with city", "jobs_with_city", "rows_with_city", "city_known_count")
        )
        missing_city_jobs = int(
            require_number(overview, "missing city jobs", "missing_city_jobs")
        )
        missing_region_jobs = int(
            require_number(overview, "missing region jobs", "missing_region_jobs")
        )
        if rows_with_city + missing_city_jobs != total_jobs:
            raise RuntimeError("City completeness metrics do not reconcile to total jobs")
        if missing_employer_jobs > total_jobs or missing_region_jobs > total_jobs:
            raise RuntimeError("Missingness metrics cannot exceed total jobs")

        roles = clean_distribution(
            packed["roles"],
            ("role_group", "role_family", "role", "category"),
            ("observed_jobs", "job_count", "jobs", "count"),
        )
        technologies = clean_distribution(
            packed["technologies"],
            ("technology", "technology_name", "mention"),
            ("jobs_with_title_mention", "observed_jobs", "job_count", "jobs", "count"),
        )
        locations = clean_distribution(
            [row for row in packed["locations"] if not bool(pick(row, "is_city_missing", default=False))],
            ("city", "location_city", "location"),
            ("observed_jobs", "job_count", "jobs", "count"),
        )
        sources = clean_distribution(
            packed["sources"],
            ("source_type", "source", "platform"),
            ("observed_jobs", "job_count", "jobs", "count"),
        )
        quality = clean_distribution(
            packed["quality"],
            ("field_name", "field", "metric"),
            ("value", "metric_value", "known_count", "non_null_count", "populated_count", "count"),
        )

        pay_rows = packed["pay_units"]
        pay_units = []
        for row in pay_rows:
            status = str(pick(row, "status", "pay_quality_status", "quality_status", default="")).lower()
            if status in {"not_disclosed", "invalid_range"}:
                continue
            currency = pick(row, "pay_currency", "currency")
            interval = pick(row, "pay_interval", "interval")
            if not currency or not interval:
                continue
            pay_units.append(
                {
                    "currency": str(currency),
                    "interval": str(interval),
                    "count": int(require_number(row, "pay unit count", "observed_jobs", "job_count", "jobs", "count")),
                    "status": status,
                    "minimum": pick(row, "minimum_lower_bound", "minimum_pay", "min_pay"),
                    "median_lower": pick(row, "median_lower_bound", "median_pay", "pay_median"),
                    "median_upper": pick(row, "median_upper_bound"),
                    "maximum": pick(row, "maximum_upper_bound", "maximum_pay", "max_pay"),
                }
            )

        return {
            "snapshot_date": SNAPSHOT_DATE,
            "total_jobs": total_jobs,
            "employers": employers,
            "cities": cities,
            "rows_with_city": rows_with_city,
            "missing_city_jobs": missing_city_jobs,
            "missing_region_jobs": missing_region_jobs,
            "missing_employer_jobs": missing_employer_jobs,
            "jobs_with_pay": jobs_with_pay,
            "missing_pay_jobs": missing_pay_jobs,
            "roles": roles,
            "technologies": technologies,
            "locations": locations,
            "sources": sources,
            "quality": quality,
            "pay_units": sorted(pay_units, key=lambda item: (-item["count"], item["currency"], item["interval"])),
            "dataset_revision": dataset_revision,
        }
    finally:
        connection.close()


def pct(value: int, denominator: int = EXPECTED_JOBS) -> str:
    return f"{value / denominator * 100:.1f}%" if denominator else "—"


def bars(items: list[dict[str, Any]], limit: int = 12, searchable: bool = False) -> str:
    shown = items[:limit]
    maximum = max((item["count"] for item in shown), default=1)
    rows = []
    for item in shown:
        label = html.escape(item["label"])
        count = item["count"]
        width = max(2.0, count / maximum * 100)
        search_attr = f' data-search="{label.lower()}"' if searchable else ""
        rows.append(
            f'<li class="bar-row"{search_attr}><span class="bar-label">{label}</span>'
            f'<span class="bar-track"><span class="bar-fill" style="--bar:{width:.2f}%"></span></span>'
            f'<span class="bar-value" data-count="{count}" data-share="{pct(count)}">{count:,}</span></li>'
        )
    return "".join(rows)


def pay_table(rows: list[dict[str, Any]]) -> str:
    def number(value: Any) -> str:
        if value is None or (isinstance(value, float) and math.isnan(value)):
            return "—"
        return f"{float(value):,.0f}"

    rendered = []
    for row in rows:
        rendered.append(
            "<tr>"
            f"<td>{html.escape(row['currency'])}</td>"
            f"<td>{html.escape(row['interval'])}</td>"
            f"<td>{html.escape(row['status'].replace('_', ' '))}</td>"
            f"<td>{row['count']:,}</td>"
            f"<td>{number(row['minimum'])}</td>"
            f"<td>{number(row['median_lower'])}</td>"
            f"<td>{number(row['median_upper'])}</td>"
            f"<td>{number(row['maximum'])}</td>"
            "</tr>"
        )
    return "".join(rendered)


def render(payload: dict[str, Any]) -> str:
    total = payload["total_jobs"]
    pay_count = payload["jobs_with_pay"]
    pay_missing = payload["missing_pay_jobs"]
    city_known = payload["rows_with_city"]
    city_missing = total - city_known
    generated_data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    source_top = payload["sources"][0]["label"] if payload["sources"] else "Unknown"

    return f'''<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="Observed Thailand tech job postings in a bounded October 2026 snapshot.">
  <title>Thailand Tech Job Market — observed snapshot</title>
  <style>
    :root {{ --ink:#17213b; --muted:#65708b; --paper:#f5f7fc; --panel:#ffffff; --rule:#dce2ef; --signal:#6058e8; --signal-2:#9892ff; --aqua:#28b7aa; --warning:#d87232; --display:Georgia,'Times New Roman',serif; --body:'Avenir Next',Avenir,'Segoe UI',sans-serif; --mono:'SFMono-Regular',Consolas,'Liberation Mono',monospace; }}
    * {{ box-sizing:border-box; }}
    html {{ scroll-behavior:smooth; }}
    body {{ margin:0; color:var(--ink); background:var(--paper); font-family:var(--body); line-height:1.55; overflow-x:hidden; }}
    a {{ color:inherit; text-underline-offset:.22em; }}
    button,input {{ font:inherit; }}
    button:focus-visible,input:focus-visible,a:focus-visible {{ outline:3px solid var(--aqua); outline-offset:3px; }}
    .shell {{ width:min(1180px,calc(100% - 40px)); margin:auto; }}
    .topbar {{ display:flex; align-items:center; justify-content:space-between; gap:24px; padding:22px 0 18px; border-bottom:1px solid var(--rule); }}
    .brand {{ font-weight:750; letter-spacing:-.02em; }}
    .brand span {{ color:var(--signal); }}
    .topbar nav {{ display:flex; gap:22px; font-size:.8rem; color:var(--muted); }}
    .topbar a {{ text-decoration:none; }}
    .hero {{ display:grid; grid-template-columns:minmax(0,1.6fr) minmax(280px,.7fr); gap:54px; padding:68px 0 52px; align-items:end; }}
    .eyebrow {{ margin:0 0 16px; color:var(--signal); font:700 .72rem/1.2 var(--mono); letter-spacing:.09em; text-transform:uppercase; }}
    h1,h2 {{ font-family:var(--display); font-weight:500; letter-spacing:-.045em; line-height:.98; }}
    h1 {{ max-width:820px; margin:0; font-size:clamp(3.2rem,7.8vw,7.4rem); }}
    h1 em {{ color:var(--signal); font-style:italic; }}
    .hero-copy {{ max-width:690px; margin:28px 0 0; font-size:1.05rem; color:var(--muted); }}
    .scope-card {{ border-top:5px solid var(--signal); padding:22px 0 0; }}
    .scope-card strong {{ display:block; font:500 2.2rem/1 var(--display); margin-bottom:10px; }}
    .scope-card p {{ margin:0; color:var(--muted); font-size:.9rem; }}
    .signal-band {{ color:white; background:var(--signal); margin-bottom:64px; }}
    .signal-grid {{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); }}
    .signal-cell {{ min-width:0; min-height:172px; padding:27px 28px; border-right:1px solid rgba(255,255,255,.24); display:flex; flex-direction:column; justify-content:space-between; }}
    .signal-cell:last-child {{ border-right:0; }}
    .signal-cell .number {{ font:500 clamp(2.6rem,5vw,4.6rem)/.9 var(--display); letter-spacing:-.05em; }}
    .signal-cell .label {{ font-size:.74rem; opacity:.78; letter-spacing:.06em; text-transform:uppercase; overflow-wrap:anywhere; }}
    .signal-cell.lead {{ background:#4f48ce; }}
    section {{ padding:52px 0; border-top:1px solid var(--rule); }}
    .section-head {{ display:grid; grid-template-columns:1fr 1fr; gap:40px; margin-bottom:34px; align-items:end; }}
    h2 {{ margin:0; font-size:clamp(2.35rem,5vw,4.5rem); }}
    .section-note {{ margin:0; color:var(--muted); max-width:560px; justify-self:end; }}
    .panel {{ background:var(--panel); border:1px solid var(--rule); padding:28px; box-shadow:0 16px 45px rgba(31,44,88,.06); }}
    .toolbar {{ display:flex; align-items:center; justify-content:space-between; gap:20px; margin-bottom:26px; }}
    .tabs,.measure-toggle {{ display:flex; padding:4px; background:#eef1f8; gap:3px; }}
    .tabs button,.measure-toggle button {{ border:0; background:transparent; color:var(--muted); padding:9px 14px; cursor:pointer; font-size:.82rem; }}
    .tabs button[aria-selected=true],.measure-toggle button.active {{ background:white; color:var(--ink); box-shadow:0 2px 8px rgba(26,36,73,.1); }}
    .bar-list {{ list-style:none; margin:0; padding:0; display:grid; gap:15px; }}
    .bar-row {{ display:grid; grid-template-columns:minmax(145px,1.2fr) minmax(120px,3fr) 66px; gap:16px; align-items:center; }}
    .bar-label {{ font-size:.88rem; overflow-wrap:anywhere; }}
    .bar-track {{ height:10px; background:#eef1f8; overflow:hidden; }}
    .bar-fill {{ display:block; width:var(--bar); height:100%; background:linear-gradient(90deg,var(--signal),var(--signal-2)); transform-origin:left; animation:grow .75s ease-out both; }}
    .bar-value {{ text-align:right; font:700 .78rem var(--mono); }}
    .hidden {{ display:none!important; }}
    .location-grid,.pay-grid,.method-grid {{ display:grid; grid-template-columns:1.45fr .75fr; gap:24px; }}
    .search {{ width:100%; border:1px solid var(--rule); background:white; padding:11px 13px; color:var(--ink); }}
    .location-filter {{ width:min(100%,320px); }}
    .filter-feedback {{ min-height:1.2em; margin:6px 0 0; color:var(--warning); font-size:.76rem; }}
    .missingness {{ display:flex; flex-direction:column; justify-content:space-between; background:var(--ink); color:white; padding:28px; min-height:270px; }}
    .missingness .ratio {{ font:500 4rem/.9 var(--display); letter-spacing:-.05em; }}
    .missingness p {{ color:#bdc6dd; margin:12px 0 0; }}
    .split-track {{ display:flex; height:16px; background:#3f4a67; margin-top:28px; }}
    .split-track span {{ background:var(--aqua); width:var(--known); }}
    .coverage-strip {{ grid-column:1/-1; display:grid; grid-template-columns:repeat(3,1fr); border:1px solid var(--rule); background:white; }}
    .coverage-item {{ padding:20px 22px; border-right:1px solid var(--rule); }}
    .coverage-item:last-child {{ border-right:0; }}
    .coverage-item strong {{ display:block; font:500 1.7rem var(--display); }}
    .coverage-item span {{ color:var(--muted); font-size:.78rem; }}
    .pay-coverage {{ --coverage:{pay_count / total * 100:.3f}%; background:var(--panel); border:1px solid var(--rule); padding:32px; }}
    .pay-coverage .ring {{ width:180px; aspect-ratio:1; border-radius:50%; display:grid; place-items:center; margin:10px auto 25px; background:conic-gradient(var(--warning) var(--coverage),#e9edf5 0); position:relative; }}
    .pay-coverage .ring::before {{ content:''; position:absolute; inset:18px; border-radius:50%; background:white; }}
    .pay-coverage .ring strong {{ position:relative; font:500 2.7rem var(--display); }}
    .pay-coverage p {{ color:var(--muted); margin:0; text-align:center; }}
    .table-wrap {{ overflow-x:auto; background:white; border:1px solid var(--rule); }}
    table {{ width:100%; border-collapse:collapse; min-width:630px; font-size:.84rem; }}
    th,td {{ text-align:right; padding:14px 16px; border-bottom:1px solid var(--rule); }}
    th {{ color:var(--muted); font:700 .68rem var(--mono); letter-spacing:.05em; text-transform:uppercase; }}
    th:first-child,th:nth-child(2),th:nth-child(3),td:first-child,td:nth-child(2),td:nth-child(3) {{ text-align:left; }}
    tr:last-child td {{ border-bottom:0; }}
    .caption {{ margin:12px 0 0; font-size:.78rem; color:var(--muted); }}
    .method-card {{ padding:26px 0; border-top:3px solid var(--ink); }}
    .method-card h3 {{ margin:0 0 11px; font-size:1rem; }}
    .method-card p {{ margin:0; color:var(--muted); font-size:.88rem; }}
    .method-grid {{ grid-template-columns:repeat(3,1fr); gap:30px; }}
    footer {{ margin-top:48px; padding:32px 0 50px; border-top:1px solid var(--rule); color:var(--muted); font-size:.78rem; display:flex; justify-content:space-between; gap:24px; }}
    @keyframes grow {{ from {{ transform:scaleX(0); }} }}
    @media (prefers-reduced-motion:reduce) {{ html {{ scroll-behavior:auto; }} .bar-fill {{ animation:none; }} }}
    @media (max-width:760px) {{ .shell {{ width:min(100% - 28px,1180px); }} .topbar nav {{ display:none; }} .hero,.section-head,.location-grid,.pay-grid,.method-grid,.coverage-strip {{ grid-template-columns:minmax(0,1fr); }} .hero > *,.section-head > *,.location-grid > *,.pay-grid > * {{ min-width:0; }} h1 {{ font-size:clamp(2.7rem,13vw,3.2rem); overflow-wrap:break-word; }} .hero {{ gap:34px; padding:48px 0 42px; }} .signal-grid {{ grid-template-columns:repeat(2,minmax(0,1fr)); }} .signal-cell {{ min-height:138px; padding:22px; }} .signal-cell:nth-child(2) {{ border-right:0; }} .section-note {{ justify-self:start; }} .toolbar {{ align-items:stretch; flex-direction:column; }} .bar-row {{ grid-template-columns:minmax(100px,1fr) 1.4fr 54px; gap:9px; }} .coverage-item {{ border-right:0; border-bottom:1px solid var(--rule); }} .coverage-item:last-child {{ border-bottom:0; }} footer {{ flex-direction:column; }} }}
  </style>
</head>
<body>
  <header class="shell topbar"><div class="brand">Thai Tech <span>/ observed</span></div><nav aria-label="Page sections"><a href="#roles">Roles</a><a href="#locations">Locations</a><a href="#pay">Pay</a><a href="#method">Method</a></nav></header>
  <main>
    <div class="shell hero">
      <div><p class="eyebrow">Observed snapshot · {SNAPSHOT_DATE}</p><h1>Tech jobs observed in Thailand, across <em>{total:,} postings.</em></h1><p class="hero-copy">Role, location and published pay patterns from covered employer career sites and hiring systems.</p></div>
      <aside class="scope-card"><strong>Snapshot scope</strong><p>First listed country is Thailand. Title matching is approximate. This is a portfolio analysis of observed postings, not a census of Thailand’s job market.</p></aside>
    </div>
    <div class="signal-band"><div class="shell signal-grid">
      <div class="signal-cell"><span class="number">{payload['employers']:,}</span><span class="label">Reported employer names</span></div>
      <div class="signal-cell"><span class="number">{payload['cities']:,}</span><span class="label">Distinct stated cities</span></div>
      <div class="signal-cell"><span class="number">{pct(pay_count)}</span><span class="label">Published pay coverage</span></div>
    </div></div>

    <section id="roles"><div class="shell">
      <div class="section-head"><h2>Roles and technologies in titles</h2><p class="section-note">Role families and technology names are derived only from job titles. They describe title patterns in this snapshot, not skills required in job descriptions.</p></div>
      <div class="panel"><div class="toolbar"><div class="tabs" role="tablist" aria-label="Title analysis"><button id="role-tab" role="tab" aria-selected="true" aria-controls="role-bars" data-panel="role-bars">Role families</button><button id="tech-tab" role="tab" aria-selected="false" aria-controls="tech-bars" data-panel="tech-bars">Technology mentions</button></div><div class="measure-toggle" aria-label="Bar value"><button class="active" aria-pressed="true" data-measure="count">Count</button><button aria-pressed="false" data-measure="share">Share of 554</button></div></div>
        <ul class="bar-list" id="role-bars" role="tabpanel" aria-labelledby="role-tab">{bars(payload['roles'])}</ul>
        <ul class="bar-list hidden" id="tech-bars" role="tabpanel" aria-labelledby="tech-tab">{bars(payload['technologies'])}</ul>
      </div>
    </div></section>

    <section id="locations"><div class="shell">
      <div class="section-head"><h2>Where postings point</h2><p class="section-note">City reflects the first listed location. Multiple spellings and missing locations remain visible instead of being silently inferred.</p></div>
      <div class="location-grid"><div class="panel"><div class="toolbar"><strong>Top stated cities</strong><div class="location-filter"><input class="search" id="location-search" type="search" placeholder="Filter visible cities" aria-label="Filter visible cities" aria-describedby="location-feedback"><p class="filter-feedback" id="location-feedback" aria-live="polite"></p></div></div><ul class="bar-list" id="location-bars">{bars(payload['locations'], limit=20, searchable=True)}</ul></div>
      <aside class="missingness"><div><span class="ratio">{pct(city_known)}</span><p>{city_known:,} of {total:,} rows state a first-listed city. {city_missing:,} do not.</p></div><div class="split-track" style="--known:{city_known / total * 100:.3f}%" aria-hidden="true"><span></span></div></aside>
      <div class="coverage-strip" aria-label="Field completeness"><div class="coverage-item"><strong>{total - payload['missing_employer_jobs']:,} reported</strong><span>Employer · {payload['missing_employer_jobs']:,} missing</span></div><div class="coverage-item"><strong>{city_known:,} stated</strong><span>City · {payload['missing_city_jobs']:,} missing</span></div><div class="coverage-item"><strong>{total - payload['missing_region_jobs']:,} stated</strong><span>Region · {payload['missing_region_jobs']:,} missing</span></div></div></div>
    </div></section>

    <section id="pay"><div class="shell">
      <div class="section-head"><h2>Pay is sparsely disclosed</h2><p class="section-note">Values remain in the employer-published currency and interval. No exchange-rate conversion or annualization is applied.</p></div>
      <div class="pay-grid"><aside class="pay-coverage"><div class="ring"><strong>{pct(pay_count)}</strong></div><p>{pay_count:,} records include at least one published pay endpoint. {pay_missing:,} records do not.</p></aside><div><div class="table-wrap"><table><thead><tr><th>Currency</th><th>Period</th><th>Range quality</th><th>Jobs</th><th>Low observed</th><th>Median lower</th><th>Median upper</th><th>High observed</th></tr></thead><tbody>{pay_table(payload['pay_units'])}</tbody></table></div><p class="caption">Each row uses its own currency and pay period. Aggregates cannot be compared across rows without a stated conversion method. Partial ranges remain part of disclosure coverage.</p></div></div>
    </div></section>

    <section id="method"><div class="shell">
      <div class="section-head"><h2>How to read this snapshot</h2><p class="section-note">Source lineage and missingness stay visible alongside the aggregates.</p></div>
      <div class="method-grid"><article class="method-card"><h3>Snapshot, not trend</h3><p>One publisher snapshot dated 19 October 2026. Rebuilding it shows reproducibility, not change over time.</p></article><article class="method-card"><h3>Selection, not nationwide coverage</h3><p>Jobs were selected by approximate English title patterns across the publisher’s covered sources. Thai-language and unusual titles may be missed.</p></article><article class="method-card"><h3>Lineage, not invented detail</h3><p>Stable job IDs, source type and original posting URLs are retained. Job descriptions and contact data are excluded.</p></article></div>
      <div class="panel" style="margin-top:32px"><div class="toolbar"><strong>Source platforms in this snapshot</strong><span class="caption">Largest observed source: {html.escape(source_top)}</span></div><ul class="bar-list">{bars(payload['sources'], limit=10)}</ul></div>
    </div></section>
  </main>
  <footer class="shell"><span>Job data: Headcount Labs (<a href="https://headcountlabs.com">https://headcountlabs.com</a>), <a href="https://opendatacommons.org/licenses/odbl/1-0/">ODbL 1.0</a>. Job descriptions belong to their employers. Location data © OpenStreetMap contributors and Overture Maps. Revision <span title="{html.escape(payload['dataset_revision'])}">{html.escape(payload['dataset_revision'][:12])}</span>.</span><span><a href="../data/derived/thailand_tech_jobs_2026-10-19.csv" download>Download derivative CSV</a> · <a href="../data/derived/attribution.html">Data attribution</a> · <a href="../docs/source-feasibility.md">Source notes</a></span></footer>
  <script type="application/json" id="dashboard-data">{generated_data}</script>
  <script>
    const tabs = [...document.querySelectorAll('[role=tab]')];
    const activateTab = tab => {{
      tabs.forEach(item => item.setAttribute('aria-selected', String(item === tab)));
      document.querySelectorAll('#role-bars,#tech-bars').forEach(panel => panel.classList.toggle('hidden', panel.id !== tab.dataset.panel));
    }};
    tabs.forEach((tab, index) => {{
      tab.addEventListener('click', () => activateTab(tab));
      tab.addEventListener('keydown', event => {{
        if (!['ArrowLeft','ArrowRight'].includes(event.key)) return;
        event.preventDefault();
        const offset = event.key === 'ArrowRight' ? 1 : -1;
        const next = tabs[(index + offset + tabs.length) % tabs.length];
        next.focus(); activateTab(next);
      }});
    }});
    document.querySelectorAll('[data-measure]').forEach(button => button.addEventListener('click', () => {{
      document.querySelectorAll('[data-measure]').forEach(item => {{ item.classList.toggle('active', item === button); item.setAttribute('aria-pressed', String(item === button)); }});
      document.querySelectorAll('.bar-value').forEach(value => {{ value.textContent = button.dataset.measure === 'share' ? value.dataset.share : Number(value.dataset.count).toLocaleString(); }});
    }}));
    document.querySelector('#location-search').addEventListener('input', event => {{
      const query = event.target.value.trim().toLowerCase();
      let visible = 0;
      const displayedCities = document.querySelectorAll('#location-bars .bar-row');
      displayedCities.forEach(row => {{
        const matches = row.dataset.search.includes(query);
        row.classList.toggle('hidden', !matches);
        if (matches) visible += 1;
      }});
      document.querySelector('#location-feedback').textContent = visible ? '' : `No matches among the ${{displayedCities.length}} displayed cities. Clear the filter to show all ${{displayedCities.length}}.`;
    }});
  </script>
</body>
</html>'''


def main() -> None:
    args = parse_args()
    payload = load_payload(args.database.resolve())
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render(payload), encoding="utf-8")
    print(f"Built {output} from {payload['total_jobs']} verified jobs")


if __name__ == "__main__":
    main()
