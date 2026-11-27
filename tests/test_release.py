"""Cross-check the downloadable data, its receipt and the local dashboard."""

import csv
import hashlib
import json
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "derived"


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = []
        self.text = []

    def handle_data(self, data):
        self.text.append(data)

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.targets.append(dict(attrs).get("href", ""))


def test_distributed_data_matches_release_receipt():
    manifest = json.loads((DATA / "manifest.json").read_text())
    path = DATA / manifest["derivative_file"]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == manifest["derivative_sha256"]
    with path.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    ids = [row["job_id"] for row in rows]
    assert ids == sorted(set(ids))
    assert len(rows) == manifest["distinct_job_ids"] == 554
    assert {row["dataset_revision"] for row in rows} == {manifest["revision"]}
    assert {row["location_country"] for row in rows} == {"TH"}
    assert len({row["posting_url"] for row in rows}) == 551
    assert sum(bool(row["pay_min"] or row["pay_max"]) for row in rows) == 4
    assert not ({"description", "email", "phone", "locations_json"} & rows[0].keys())


def test_local_dashboard_links_resolve():
    page = ROOT / "dashboard" / "index.html"
    parser = Links()
    parser.feed(page.read_text(encoding="utf-8"))
    local = [urlsplit(target).path for target in parser.targets if not urlsplit(target).scheme]
    assert any(path.endswith(".csv") for path in local)
    assert "../data/derived/attribution.html" in local
    for path in filter(None, local):
        assert (page.parent / path).is_file(), path


def test_publisher_credit_matches_in_both_pages():
    credit = (DATA / "README.md").read_text().splitlines()[2]
    for page in (ROOT / "dashboard/index.html", DATA / "attribution.html"):
        parser = Links()
        parser.feed(page.read_text(encoding="utf-8"))
        assert credit in " ".join("".join(parser.text).split())
        assert any(path.endswith(".csv") for path in parser.targets)


def test_attribution_links_resolve_alongside_the_release():
    page = DATA / "attribution.html"
    parser = Links()
    parser.feed(page.read_text(encoding="utf-8"))
    local = {target for target in parser.targets if not urlsplit(target).scheme}
    assert {"../../dashboard/index.html", "manifest.json", "thailand_tech_jobs_2026-10-19.csv"} <= local
    for target in local:
        assert (page.parent / target).is_file(), target
