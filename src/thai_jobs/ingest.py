"""Create and verify an immutable Thailand snapshot from Headcount Labs.

The approved input is the public ``HeadcountLabs/tech-jobs`` Parquet file at
one immutable Hugging Face commit. The source contains no job descriptions.
This module keeps only the documented analytics fields used by the warehouse.
"""

from __future__ import annotations

import argparse
import errno
import hashlib
import json
import os
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Sequence

import duckdb

DATASET_REPOSITORY = "HeadcountLabs/tech-jobs"
DATASET_REVISION = "ecbc6879abfc723db4fc4cf70ccb19314a923afe"
DATASET_FILE = "data/part-0.parquet"
SNAPSHOT_DATE = "2026-10-19"
EXPECTED_ROW_COUNT = 554
EXPECTED_SOURCE_SHA256 = "12c8391439d58ce24698c17e88b7c63bcccfdfbf7a1001cafce55a663c084a1e"
EXPECTED_OUTPUT_SHA256 = "9afaba6a09f8b0673662e3d85eeaea9f227d2ce96ab43c2fa444a1b7ce0d9fc0"
PAGE_SIZE = 100
MAX_SOURCE_BYTES = 64 * 1024 * 1024
SOURCE_URL = (
    "https://huggingface.co/datasets/HeadcountLabs/tech-jobs/resolve/"
    f"{DATASET_REVISION}/{DATASET_FILE}?download=true"
)
REVISION_API_URL = (
    "https://huggingface.co/api/datasets/HeadcountLabs/tech-jobs/revision/"
    f"{DATASET_REVISION}"
)

SAFE_FIELDS: tuple[str, ...] = (
    "job_id",
    "title",
    "employer_name",
    "company_id",
    "location_country",
    "location_region",
    "location_city",
    "pay_min",
    "pay_max",
    "pay_currency",
    "pay_interval",
    "posting_url",
    "source_type",
    "posted_at",
    "work_arrangement",
    "employment_type",
    "job_first_seen_at",
    "job_updated_at",
)


class SnapshotError(RuntimeError):
    """Raised when source or snapshot invariants do not hold."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _download(
    url: str,
    destination: Path,
    attempts: int = 3,
    max_bytes: int = MAX_SOURCE_BYTES,
) -> None:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "thailand-tech-job-market/0.1"},
    )
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            with urllib.request.urlopen(request, timeout=180) as response:
                content_length = response.headers.get("Content-Length")
                if content_length and int(content_length) > max_bytes:
                    raise SnapshotError(
                        f"download content length {content_length} exceeds {max_bytes} bytes"
                    )
                with destination.open("wb") as output:
                    downloaded = 0
                    while chunk := response.read(1024 * 1024):
                        downloaded += len(chunk)
                        if downloaded > max_bytes:
                            raise SnapshotError(
                                f"download exceeded the {max_bytes}-byte safety limit"
                            )
                        output.write(chunk)
            return
        except (OSError, urllib.error.URLError, SnapshotError) as error:
            last_error = error
            destination.unlink(missing_ok=True)
            if attempt < attempts:
                time.sleep(2**attempt)
    raise SnapshotError(f"download failed after {attempts} attempts: {last_error}")


def verify_remote_revision() -> None:
    """Confirm the immutable revision exists and contains the expected file."""
    with tempfile.TemporaryDirectory(prefix="thai-jobs-revision-") as temp_dir:
        metadata_path = Path(temp_dir) / "revision.json"
        _download(REVISION_API_URL, metadata_path, max_bytes=1024 * 1024)
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    if metadata.get("sha") != DATASET_REVISION:
        raise SnapshotError("publisher revision API returned an unexpected commit")
    files = {item.get("rfilename") for item in metadata.get("siblings", [])}
    if DATASET_FILE not in files:
        raise SnapshotError(f"{DATASET_FILE} is absent from the pinned revision")


def _read_thailand_rows(source_path: Path) -> tuple[list[dict[str, Any]], int]:
    if not source_path.is_file():
        raise SnapshotError(f"source parquet does not exist: {source_path}")

    selected = ", ".join(f'"{field}"' for field in SAFE_FIELDS)
    connection = duckdb.connect(":memory:")
    try:
        relation = connection.execute(
            f"""
            select {selected}
            from read_parquet(?)
            where location_country = 'TH'
            order by job_id
            """,
            [str(source_path)],
        )
        column_names = [item[0] for item in relation.description]
        rows: list[dict[str, Any]] = []
        page_count = 0
        while page := relation.fetchmany(PAGE_SIZE):
            page_count += 1
            rows.extend(dict(zip(column_names, row, strict=True)) for row in page)
        if relation.fetchone() is not None:
            raise SnapshotError("source cursor returned rows after EOF")
    finally:
        connection.close()
    return rows, page_count


def _encode_jsonl(rows: Sequence[dict[str, Any]]) -> bytes:
    lines = [
        json.dumps(row, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        for row in rows
    ]
    return ("\n".join(lines) + "\n").encode("utf-8")


def _validate_rows(rows: Sequence[dict[str, Any]], expected_count: int) -> None:
    if len(rows) != expected_count:
        raise SnapshotError(f"expected {expected_count} Thailand rows, found {len(rows)}")
    ids = [row.get("job_id") for row in rows]
    if any(not isinstance(job_id, str) or not job_id for job_id in ids):
        raise SnapshotError("every row must have a non-empty string job_id")
    if len(set(ids)) != expected_count:
        raise SnapshotError("job_id values are not unique")
    for job_id in ids:
        try:
            parsed = uuid.UUID(job_id)
        except ValueError as error:
            raise SnapshotError(f"job_id is not a UUID: {job_id}") from error
        if str(parsed) != job_id:
            raise SnapshotError(f"job_id is not a canonical UUID: {job_id}")
    if any(row.get("location_country") != "TH" for row in rows):
        raise SnapshotError("snapshot contains a non-TH first-listed country")
    if any(tuple(row) != SAFE_FIELDS for row in rows):
        raise SnapshotError("snapshot contains missing, reordered, or unsafe fields")


def _manifest(
    source_path: Path,
    output_bytes: bytes,
    rows: Sequence[dict[str, Any]],
    page_count: int,
) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "snapshot_date": SNAPSHOT_DATE,
        "dataset_repository": DATASET_REPOSITORY,
        "dataset_revision": DATASET_REVISION,
        "dataset_file": DATASET_FILE,
        "source_url": SOURCE_URL,
        "source_sha256": sha256_file(source_path),
        "source_size_bytes": source_path.stat().st_size,
        "source_size_limit_bytes": MAX_SOURCE_BYTES,
        "selection": "location_country = 'TH' (first listed country)",
        "read_page_size": PAGE_SIZE,
        "read_page_count": page_count,
        "row_count": len(rows),
        "unique_job_id_count": len({row["job_id"] for row in rows}),
        "fields": list(SAFE_FIELDS),
        "output_file": "jobs.jsonl",
        "output_sha256": hashlib.sha256(output_bytes).hexdigest(),
        "license": "ODbL-1.0; Headcount Labs values DbCL-1.0",
        "description_text_included": False,
    }


def verify_snapshot(output_dir: Path, expected_count: int = EXPECTED_ROW_COUNT) -> dict[str, Any]:
    jobs_path = output_dir / "jobs.jsonl"
    manifest_path = output_dir / "manifest.json"
    if not jobs_path.is_file() or not manifest_path.is_file():
        raise SnapshotError(f"snapshot is incomplete under {output_dir}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    identity = {
        "schema_version": 1,
        "dataset_revision": DATASET_REVISION,
        "dataset_repository": DATASET_REPOSITORY,
        "dataset_file": DATASET_FILE,
        "snapshot_date": SNAPSHOT_DATE,
        "source_url": SOURCE_URL,
        "output_file": "jobs.jsonl",
        "read_page_size": PAGE_SIZE,
        "read_page_count": (expected_count + PAGE_SIZE - 1) // PAGE_SIZE,
    }
    for field, expected in identity.items():
        if manifest.get(field) != expected:
            raise SnapshotError(f"invalid manifest field: {field}")
    if manifest.get("row_count") != expected_count:
        raise SnapshotError("manifest row count does not match the expected count")
    if manifest.get("unique_job_id_count") != expected_count:
        raise SnapshotError("manifest unique ID count does not match the expected count")
    if manifest.get("fields") != list(SAFE_FIELDS):
        raise SnapshotError("manifest safe-field list does not match the ingestion contract")
    if manifest.get("output_sha256") != sha256_file(jobs_path):
        raise SnapshotError("jobs.jsonl checksum does not match the manifest")
    if expected_count == EXPECTED_ROW_COUNT:
        if manifest.get("source_sha256") != EXPECTED_SOURCE_SHA256:
            raise SnapshotError("source checksum does not match the approved Parquet file")
        if manifest.get("output_sha256") != EXPECTED_OUTPUT_SHA256:
            raise SnapshotError("output checksum does not match the canonical snapshot")

    rows: list[dict[str, Any]] = []
    with jobs_path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as error:
                raise SnapshotError(f"invalid JSON on line {line_number}") from error
    _validate_rows(rows, expected_count)
    return manifest


def create_snapshot(
    source_path: Path,
    output_dir: Path,
    expected_count: int = EXPECTED_ROW_COUNT,
) -> dict[str, Any]:
    jobs_path = output_dir / "jobs.jsonl"
    manifest_path = output_dir / "manifest.json"
    if jobs_path.exists() or manifest_path.exists():
        return verify_snapshot(output_dir, expected_count)

    if not source_path.is_file():
        raise SnapshotError(f"source parquet does not exist: {source_path}")
    if source_path.stat().st_size > MAX_SOURCE_BYTES:
        raise SnapshotError("source Parquet exceeds the bounded-size safety limit")
    source_sha256 = sha256_file(source_path)
    if expected_count == EXPECTED_ROW_COUNT and source_sha256 != EXPECTED_SOURCE_SHA256:
        raise SnapshotError("source checksum does not match the approved Parquet file")

    rows, page_count = _read_thailand_rows(source_path)
    _validate_rows(rows, expected_count)
    output_bytes = _encode_jsonl(rows)
    output_sha256 = hashlib.sha256(output_bytes).hexdigest()
    if expected_count == EXPECTED_ROW_COUNT and output_sha256 != EXPECTED_OUTPUT_SHA256:
        raise SnapshotError("output checksum does not match the canonical snapshot")
    manifest = _manifest(source_path, output_bytes, rows, page_count)
    manifest_bytes = (
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")

    output_dir.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output_dir.parent, prefix=".snapshot-") as temporary:
        staging_dir = Path(temporary) / "ready"
        staging_dir.mkdir()
        (staging_dir / jobs_path.name).write_bytes(output_bytes)
        (staging_dir / manifest_path.name).write_bytes(manifest_bytes)
        try:
            os.rename(staging_dir, output_dir)
        except OSError as error:
            # Another process may have published the same verified snapshot first.
            if error.errno not in (errno.EEXIST, errno.ENOTEMPTY):
                raise
    return verify_snapshot(output_dir, expected_count)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/raw") / SNAPSHOT_DATE,
        help="immutable snapshot directory",
    )
    parser.add_argument(
        "--source-parquet",
        type=Path,
        help="use an already downloaded copy of the pinned Parquet file",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="verify an existing snapshot without network access",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.verify:
        manifest = verify_snapshot(args.output_dir)
    elif (args.output_dir / "jobs.jsonl").exists() or (
        args.output_dir / "manifest.json"
    ).exists():
        manifest = verify_snapshot(args.output_dir)
    elif args.source_parquet:
        manifest = create_snapshot(args.source_parquet, args.output_dir)
    else:
        verify_remote_revision()
        with tempfile.TemporaryDirectory(prefix="thai-jobs-source-") as temp_dir:
            source_path = Path(temp_dir) / "part-0.parquet"
            _download(SOURCE_URL, source_path)
            manifest = create_snapshot(source_path, args.output_dir)
    print(
        f"verified {manifest['row_count']} unique jobs from "
        f"{manifest['dataset_revision']} in {args.output_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
