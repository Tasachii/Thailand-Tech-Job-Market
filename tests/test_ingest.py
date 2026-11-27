from __future__ import annotations

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import duckdb
import pytest

from thai_jobs.ingest import (
    DATASET_REVISION,
    SAFE_FIELDS,
    SnapshotError,
    create_snapshot,
    verify_snapshot,
)


def _source_parquet(path: Path) -> None:
    connection = duckdb.connect(":memory:")
    values = {
        "job_id": [
            "00000000-0000-4000-8000-000000000002",
            "00000000-0000-4000-8000-000000000001",
            "00000000-0000-4000-8000-000000000003",
        ],
        "title": ["Data Engineer", "Software Engineer", "Cloud Engineer"],
        "employer_name": ["B", "A", "C"],
        "company_id": [None, "company-a", None],
        "location_country": ["TH", "TH", "SG"],
        "location_region": [None, "Bangkok", None],
        "location_city": ["Bangkok", "Bangkok", "Singapore"],
        "pay_min": [None, 50_000.0, None],
        "pay_max": [None, 80_000.0, None],
        "pay_currency": [None, "THB", None],
        "pay_interval": [None, "month", None],
        "posting_url": ["https://example.com/2", "https://example.com/1", "https://example.com/3"],
        "source_type": ["greenhouse", "workable", "lever"],
        "posted_at": ["2026-10-01", "2026-10-02", "2026-10-03"],
        "work_arrangement": [None, "hybrid", None],
        "employment_type": ["Full time", "Full time", "Full time"],
        "job_first_seen_at": ["2026-10-03", "2026-10-03", "2026-10-03"],
        "job_updated_at": ["2026-10-19", "2026-10-19", "2026-10-19"],
    }
    definitions = ", ".join(
        f'"{field}" {"double" if field in {"pay_min", "pay_max"} else "varchar"}'
        for field in SAFE_FIELDS
    )
    connection.execute(f"create table jobs ({definitions})")
    for index in range(3):
        connection.execute(
            f"insert into jobs values ({', '.join('?' for _ in SAFE_FIELDS)})",
            [values[field][index] for field in SAFE_FIELDS],
        )
    connection.execute("copy jobs to ? (format parquet)", [str(path)])
    connection.close()


def test_create_verify_and_idempotent_rerun(tmp_path: Path) -> None:
    source = tmp_path / "source.parquet"
    output = tmp_path / "raw" / "2026-10-19"
    _source_parquet(source)

    first = create_snapshot(source, output, expected_count=2)
    jobs_mtime = (output / "jobs.jsonl").stat().st_mtime_ns
    second = create_snapshot(source, output, expected_count=2)

    assert first == second == verify_snapshot(output, expected_count=2)
    assert (output / "jobs.jsonl").stat().st_mtime_ns == jobs_mtime
    assert first["dataset_revision"] == DATASET_REVISION
    rows = [json.loads(line) for line in (output / "jobs.jsonl").read_text().splitlines()]
    assert [row["job_id"] for row in rows] == [
        "00000000-0000-4000-8000-000000000001",
        "00000000-0000-4000-8000-000000000002",
    ]
    assert all(tuple(row) == SAFE_FIELDS for row in rows)


def test_verification_detects_tampering(tmp_path: Path) -> None:
    source = tmp_path / "source.parquet"
    output = tmp_path / "raw" / "2026-10-19"
    _source_parquet(source)
    create_snapshot(source, output, expected_count=2)
    with (output / "jobs.jsonl").open("a", encoding="utf-8") as handle:
        handle.write("{}\n")

    with pytest.raises(SnapshotError, match="checksum"):
        verify_snapshot(output, expected_count=2)


def test_manifest_checksum_is_the_jsonl_checksum(tmp_path: Path) -> None:
    source = tmp_path / "source.parquet"
    output = tmp_path / "raw" / "2026-10-19"
    _source_parquet(source)
    manifest = create_snapshot(source, output, expected_count=2)

    expected = hashlib.sha256((output / "jobs.jsonl").read_bytes()).hexdigest()
    assert manifest["output_sha256"] == expected
    assert manifest["description_text_included"] is False
    assert manifest["read_page_count"] == 1


def test_simultaneous_replays_publish_one_complete_directory(tmp_path: Path) -> None:
    source = tmp_path / "source.parquet"
    _source_parquet(source)
    output = tmp_path / "snapshot"
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = list(pool.map(lambda _: create_snapshot(source, output, 2), range(2)))
    assert first == second == verify_snapshot(output, 2)


def test_manifest_cannot_relabel_the_source_date(tmp_path: Path) -> None:
    source = tmp_path / "source.parquet"
    _source_parquet(source)
    output = tmp_path / "snapshot"
    manifest = create_snapshot(source, output, 2)
    manifest["snapshot_date"] = "2099-01-01"
    (output / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(SnapshotError, match="snapshot_date"):
        verify_snapshot(output, 2)


def test_rejects_non_uuid_job_identity_without_publishing(tmp_path: Path) -> None:
    source = tmp_path / "source.parquet"
    output = tmp_path / "raw" / "2026-10-19"
    _source_parquet(source)
    malformed = tmp_path / "malformed.parquet"
    connection = duckdb.connect()
    connection.execute(
        """
        copy (
          select * replace (
            case when location_country = 'TH' then 'bad-' || job_id else job_id end as job_id
          )
          from read_parquet(?)
        ) to ? (format parquet)
        """,
        [str(source), str(malformed)],
    )
    connection.close()

    with pytest.raises(SnapshotError, match="not a UUID"):
        create_snapshot(malformed, output, expected_count=2)
    assert not output.exists()
