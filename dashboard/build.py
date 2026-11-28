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
        numeric = float(value)
        if numeric.is_integer():
            return f"{numeric:,.0f}"
        return f"{numeric:,.2f}".rstrip("0").rstrip(".")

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


def compact_list(items: list[dict[str, Any]], limit: int = 5) -> str:
    return "".join(
        f'<li><span>{html.escape(item["label"])}</span><strong>{item["count"]:,}</strong></li>'
        for item in items[:limit]
    )


def render(payload: dict[str, Any]) -> str:
    total = payload["total_jobs"]
    pay_count = payload["jobs_with_pay"]
    pay_missing = payload["missing_pay_jobs"]
    city_known = payload["rows_with_city"]
    generated_data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")

    return f'''<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="description" content="Observed Thailand tech job postings in a bounded October 2026 snapshot.">
  <link rel="icon" href="data:,">
  <title>Tech jobs in Thailand</title>
  <style>
    :root {{ --ink:#201c30; --muted:#655f72; --paper:#faf9fd; --panel:#ffffff; --rule:#ded9e8; --signal:#57449a; --signal-2:#8b79c5; --aqua:#57449a; --warning:#8a4d28; --display:Georgia,'Times New Roman',serif; --body:system-ui,-apple-system,'Segoe UI',sans-serif; --mono:'SFMono-Regular',Consolas,'Liberation Mono',monospace; }}
    * {{ box-sizing:border-box; }}
    html {{ scroll-behavior:smooth; }}
    body {{ margin:0; color:var(--ink); background:var(--paper); font-family:var(--body); line-height:1.55; }}
    a {{ color:inherit; text-underline-offset:.22em; }}
    button,input {{ font:inherit; }}
    :focus-visible {{ outline:3px solid var(--aqua); outline-offset:3px; }}
    .shell {{ width:min(1080px,calc(100% - 40px)); margin:auto; }}
    .topbar {{ display:flex; align-items:center; justify-content:space-between; gap:24px; padding:16px 0; border-bottom:1px solid var(--rule); }}
    .brand {{ font-weight:750; letter-spacing:-.02em; }}
    .brand span {{ color:var(--signal); }}
    .topbar nav {{ display:flex; gap:22px; font-size:.8rem; color:var(--muted); }}
    .topbar a {{ text-decoration:none; }}
    .hero {{ padding:28px 0 24px; }}
    .eyebrow {{ margin:0 0 9px; color:var(--signal); font:700 .68rem/1.2 var(--mono); letter-spacing:.08em; text-transform:uppercase; }}
    h1,h2 {{ font-family:var(--display); font-weight:500; letter-spacing:-.045em; line-height:.98; }}
    h1 {{ margin:0; font-size:clamp(2.2rem,5vw,4.25rem); }}
    .finding {{ margin:10px 0 0; color:var(--signal); font:500 clamp(1.4rem,3vw,2.35rem)/1.15 var(--display); letter-spacing:-.025em; }}
    .summary-line {{ display:flex; flex-wrap:wrap; gap:8px 22px; margin:18px 0 0; padding-top:14px; border-top:1px solid var(--rule); color:var(--muted); font-size:.78rem; }}
    .summary-line strong {{ color:var(--ink); font-weight:650; }}
    section {{ padding:34px 0; border-top:1px solid var(--rule); }}
    .section-head {{ display:flex; justify-content:space-between; gap:28px; margin-bottom:18px; align-items:end; }}
    h2 {{ margin:0; font-size:clamp(1.75rem,3vw,2.7rem); }}
    .section-note {{ margin:0; color:var(--muted); max-width:560px; font-size:.84rem; }}
    .panel {{ background:var(--panel); border:1px solid var(--rule); padding:20px; }}
    .role-layout {{ display:grid; grid-template-columns:minmax(0,2fr) minmax(210px,.75fr); gap:16px; }}
    .toolbar {{ display:flex; align-items:center; justify-content:space-between; gap:16px; margin-bottom:16px; }}
    .tabs,.measure-toggle {{ display:flex; padding:3px; background:#f1eef6; gap:2px; }}
    .tabs button,.measure-toggle button {{ border:0; background:transparent; color:var(--muted); padding:9px 14px; cursor:pointer; font-size:.82rem; }}
    .tabs button[aria-selected=true],.measure-toggle button.active {{ background:white; color:var(--ink); box-shadow:0 2px 8px rgba(26,36,73,.1); }}
    .bar-list {{ list-style:none; margin:0; padding:0; display:grid; gap:10px; }}
    .bar-row {{ display:grid; grid-template-columns:minmax(145px,1.2fr) minmax(120px,3fr) 66px; gap:16px; align-items:center; }}
    .bar-label {{ font-size:.88rem; overflow-wrap:anywhere; }}
    .bar-track {{ height:8px; background:#eeeaf3; overflow:hidden; }}
    .bar-fill {{ display:block; width:var(--bar); height:100%; background:var(--signal); transform-origin:left; animation:grow .65s ease-out both; }}
    .bar-value {{ text-align:right; font:700 .78rem var(--mono); }}
    .hidden {{ display:none!important; }}
    .tech-peek {{ align-self:start; background:#f1eef6; border:1px solid var(--rule); padding:18px; }}
    .tech-peek h3 {{ margin:0 0 4px; font:500 1.12rem/1.2 var(--display); }}
    .tech-list {{ list-style:none; margin:0; padding:0; }}
    .tech-list li {{ display:flex; justify-content:space-between; gap:14px; padding:6px 0; border-top:1px solid var(--rule); font-size:.82rem; }}
    .tech-list strong {{ font:700 .76rem var(--mono); }}
    .location-grid,.pay-grid,.method-grid {{ display:grid; grid-template-columns:1.45fr .75fr; gap:24px; align-items:start; }}
    .search {{ width:100%; border:1px solid var(--rule); background:white; padding:11px 13px; color:var(--ink); }}
    .location-filter {{ width:min(100%,320px); }}
    .filter-feedback {{ min-height:1.2em; margin:6px 0 0; color:var(--warning); font-size:.76rem; }}
    .coverage {{ background:#f1eef6; padding:18px; }}
    .coverage h3 {{ font:500 1.3rem/1.15 var(--display); margin:0 0 12px; }}
    .coverage dl {{ margin:0; }}
    .coverage dt {{ font-size:.88rem; font-weight:650; }}
    .coverage dd {{ font-size:.82rem; color:var(--muted); margin:2px 0 10px; }}
    .coverage dd:last-child {{ margin-bottom:0; }}
    .pay-grid {{ grid-template-columns:minmax(165px,1fr) minmax(0,3.5fr); }}
    .pay-coverage {{ background:#f1eef6; border:1px solid var(--rule); padding:24px; }}
    .pay-number {{ display:block; color:var(--signal); font:500 3.1rem/.95 var(--display); }}
    .pay-coverage p {{ color:var(--muted); margin:10px 0 0; font-size:.86rem; }}
    .table-wrap {{ overflow-x:auto; background:white; border:1px solid var(--rule); }}
    table {{ width:100%; border-collapse:collapse; min-width:590px; font-size:.84rem; }}
    th,td {{ text-align:right; padding:10px 8px; border-bottom:1px solid var(--rule); }}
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
    @media (max-width:760px) {{
      .shell {{ width:calc(100% - 28px); }}
      .topbar nav {{ display:none; }}
      .section-head {{ align-items:flex-start; flex-direction:column; gap:7px; }}
      .location-grid,.pay-grid,.method-grid,.role-layout {{ grid-template-columns:minmax(0,1fr); }}
      .section-head > *,.location-grid > *,.pay-grid > * {{ min-width:0; }}
      h1 {{ font-size:2.35rem; }}
      .hero {{ padding:18px 0 15px; }}
      .summary-line {{ margin-top:11px; padding-top:10px; gap:5px 16px; }}
      #roles {{ padding-top:20px; }}
      .toolbar {{ align-items:stretch; flex-direction:column; gap:8px; }}
      .tabs button,.measure-toggle button {{ padding:8px 10px; }}
      .bar-row {{ grid-template-columns:minmax(92px,1fr) 1.2fr 46px; gap:8px; }}
      .bar-label {{ font-size:.88rem; }}
      footer {{ flex-direction:column; }}
    }}
    @media (min-width:351px) and (max-width:760px) {{
      .tech-peek {{ grid-row:1; padding:12px 16px; }}
      .tech-list {{ display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); column-gap:20px; }}
      .tech-list li {{ padding:4px 0; }}
      .tech-peek h3 {{ margin-bottom:6px; }}
    }}
    @media (max-width:350px) {{
      .shell {{ width:calc(100% - 24px); }}
      h1 {{ font-size:2rem; }}
      .finding {{ font-size:1.25rem; }}
      .panel {{ padding:14px; }}
    }}
  </style>
</head>
<body>
  <header class="shell topbar"><div class="brand">Thai Tech <span>/ observed</span></div><nav aria-label="Page sections"><a href="#roles">Roles</a><a href="#locations">Locations</a><a href="#pay">Pay</a><a href="#method">Method</a></nav></header>
  <main>
    <div class="shell hero">
      <p class="eyebrow">Observed snapshot · {SNAPSHOT_DATE}</p>
      <h1>Tech jobs in Thailand</h1>
      <p class="finding">{total:,} postings. Only {pay_count:,} listed pay.</p>
      <p class="summary-line"><span class="masthead-role"><strong>Top role</strong> {html.escape(payload['roles'][0]['label'])} · {payload['roles'][0]['count']:,}</span><span class="masthead-tech"><strong>Top title mention</strong> {html.escape(payload['technologies'][0]['label'])} · {payload['technologies'][0]['count']:,}</span></p>
    </div>

    <section id="roles"><div class="shell">
      <div class="section-head"><h2>Role mix</h2><p class="section-note">Roles are grouped by job title. Each technology count is the number of titles that mention it.</p></div>
      <div class="role-layout"><div class="panel"><div class="toolbar"><div class="tabs" role="tablist" aria-label="Title analysis"><button id="role-tab" role="tab" aria-selected="true" aria-controls="role-bars" data-panel="role-bars">Role families</button><button id="tech-tab" role="tab" aria-selected="false" aria-controls="tech-bars" data-panel="tech-bars">Technology mentions</button></div><div class="measure-toggle" aria-label="Bar value"><button class="active" aria-pressed="true" data-measure="count">Count</button><button aria-pressed="false" data-measure="share">Share of 554</button></div></div>
        <ul class="bar-list" id="role-bars" role="tabpanel" aria-labelledby="role-tab">{bars(payload['roles'], limit=12)}</ul>
        <ul class="bar-list hidden" id="tech-bars" role="tabpanel" aria-labelledby="tech-tab">{bars(payload['technologies'], limit=12)}</ul></div>
        <aside class="tech-peek"><h3>Top technologies in titles</h3><ul class="tech-list">{compact_list(payload['technologies'])}</ul></aside>
      </div>
    </div></section>

    <section id="locations"><div class="shell">
      <div class="section-head"><h2>Locations</h2><p class="section-note">Cities use the first listed location and the publisher’s spelling.</p></div>
      <div class="location-grid"><div class="panel"><div class="toolbar"><strong>Top stated cities</strong><div class="location-filter"><input class="search" id="location-search" type="search" placeholder="Filter visible cities" aria-label="Filter visible cities" aria-describedby="location-feedback"><p class="filter-feedback" id="location-feedback" aria-live="polite"></p></div></div><ul class="bar-list" id="location-bars">{bars(payload['locations'], limit=20, searchable=True)}</ul></div>
      <aside class="coverage"><h3>Field coverage</h3><dl>
        <dt>{payload['employers']:,} reported employer names</dt><dd>{payload['missing_employer_jobs']:,} postings omit the employer.</dd>
        <dt>{payload['cities']:,} distinct city values</dt><dd>{city_known:,} postings give a city ({pct(city_known)}). {payload['missing_city_jobs']:,} omit it.</dd>
        <dt>{total - payload['missing_region_jobs']:,} postings give a region</dt><dd>{payload['missing_region_jobs']:,} omit the region.</dd>
      </dl></aside></div>
    </div></section>

    <section id="pay"><div class="shell">
      <div class="section-head"><h2>Pay disclosure</h2><p class="section-note">Published ranges are grouped by their original currency and pay period.</p></div>
      <div class="pay-grid"><aside class="pay-coverage"><strong class="pay-number">{pay_count:,} of {total:,}</strong><p>{pct(pay_count)} pay coverage. {pay_missing:,} postings did not list pay.</p></aside><div><div class="table-wrap" role="region" tabindex="0" aria-label="Pay ranges by unit"><table><thead><tr><th>Currency</th><th>Period</th><th>Range quality</th><th>Jobs</th><th>Low observed</th><th>Median lower</th><th>Median upper</th><th>High observed</th></tr></thead><tbody>{pay_table(payload['pay_units'])}</tbody></table></div><p class="caption">Median lower and upper values summarize the two endpoints separately.</p></div></div>
    </div></section>

    <section id="method"><div class="shell">
      <div class="section-head"><h2>Method and scope</h2></div>
      <div class="method-grid"><article class="method-card"><h3>Source and date</h3><p>The 19 October 2026 release covers jobs on Headcount Labs’ sources with Thailand as their first listed country.</p></article><article class="method-card"><h3>Selection</h3><p>Approximate English title patterns define this subset. Thai-language and unusual titles may be missed.</p></article><article class="method-card"><h3>Published fields</h3><p>Each CSV row represents one publisher job ID and links to its original posting.</p></article></div>
      <div class="panel" style="margin-top:32px"><div class="toolbar"><strong>Source platforms in this snapshot</strong><span class="caption">Top 10 by posting count</span></div><ul class="bar-list">{bars(payload['sources'], limit=10)}</ul></div>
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
