"""Offline, explicitly configured tabular ingestion; never exposed as an upload API."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import uuid
import zipfile
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from app.datasets import storage
from app.datasets.registry import LocalSnapshotRegistry

MAX_BYTES = 10_000_000
MAX_ROWS = 100_000
MAX_COLUMNS = 128
_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")


@dataclass(frozen=True)
class Source:
    """Server-owned source identifier, attribution, expected Arrow schema and reader."""

    source_id: str
    attribution: str
    schema: pa.Schema
    reader: Callable[[], tuple[pa.Table, str]]


def _bounded_table(frame: pd.DataFrame, schema: pa.Schema) -> pa.Table:
    if len(frame) > MAX_ROWS or len(frame.columns) > MAX_COLUMNS:
        raise ValueError("source exceeds row or column limit")
    if list(frame.columns) != schema.names or any(not _NAME.fullmatch(n) for n in schema.names):
        raise ValueError("source schema does not match configured fields")
    try:
        return pa.Table.from_pandas(frame, schema=schema, preserve_index=False, safe=True)
    except (pa.ArrowException, ValueError, TypeError) as exc:
        raise ValueError("source types do not match configured schema") from exc


def local_file(root: Path, relative: str, schema: pa.Schema) -> tuple[pa.Table, str]:
    """Parse one size-bounded CSV, JSON, XLSX or Parquet file under an approved directory."""
    root = root.resolve(strict=True)
    candidate = root / relative
    if candidate.is_symlink() or not candidate.resolve(strict=True).is_relative_to(root):
        raise ValueError("source path is outside the approved directory")
    path = candidate.resolve()
    if not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise ValueError("source file exceeds size limit")
    raw = path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    stream = io.BytesIO(raw)
    suffix = path.suffix.lower()
    if suffix == ".csv":
        frame = pd.read_csv(stream, nrows=MAX_ROWS + 1)
    elif suffix == ".json":
        content = json.loads(raw)
        if not isinstance(content, list):
            raise ValueError("JSON source must be an array of records")
        frame = pd.DataFrame(content)
    elif suffix == ".xlsx":
        with zipfile.ZipFile(stream) as archive:
            if sum(item.file_size for item in archive.infolist()) > 30_000_000:
                raise ValueError("expanded workbook exceeds size limit")
        stream.seek(0)
        frame = pd.read_excel(stream, nrows=MAX_ROWS + 1, engine="openpyxl")
    elif suffix == ".parquet":
        parquet = pq.ParquetFile(stream)
        if parquet.metadata.num_rows > MAX_ROWS or parquet.metadata.num_columns > MAX_COLUMNS:
            raise ValueError("Parquet source exceeds limits")
        frame = parquet.read().to_pandas()
    else:
        raise ValueError("unsupported source format")
    return _bounded_table(frame, schema), sha


def configured_sql(connection, table: str, schema: pa.Schema) -> tuple[pa.Table, str]:
    """Read an allowlisted relation via a caller-supplied controlled connection, not arbitrary SQL."""
    if not _NAME.fullmatch(table) or any(not _NAME.fullmatch(name) for name in schema.names):
        raise ValueError("invalid configured SQL identifier")
    columns = ", ".join('"' + name + '"' for name in schema.names)
    frame = connection.execute(f'SELECT {columns} FROM "{table}" LIMIT {MAX_ROWS + 1}').df()
    result = _bounded_table(frame, schema)
    return result, _table_hash(result)


def configured_api(fetch: Callable[[], bytes], schema: pa.Schema) -> tuple[pa.Table, str]:
    """Read JSON from a server-owned callback; the caller cannot supply a URL or callback via API."""
    payload = fetch()
    if not isinstance(payload, bytes) or len(payload) > MAX_BYTES:
        raise ValueError("API response exceeds size limit or is not bytes")
    content = json.loads(payload)
    if not isinstance(content, list):
        raise TypeError("API response must be an array of records")
    return _bounded_table(pd.DataFrame(content), schema), hashlib.sha256(payload).hexdigest()


def _table_hash(table: pa.Table) -> str:
    sink = pa.BufferOutputStream()
    with pa.ipc.new_stream(sink, table.schema) as writer:
        writer.write_table(table)
    return hashlib.sha256(sink.getvalue().to_pybytes()).hexdigest()


@contextmanager
def _source_lock(root: Path, source_id: str):
    key = hashlib.sha256(source_id.encode()).hexdigest()
    lock = root / (".ingestion-" + key + ".lock")
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise ValueError("source ingestion is already in progress") from exc
    try:
        os.close(descriptor)
        yield
    finally:
        lock.unlink(missing_ok=True)


def _existing_source(root: Path, source: Source, checksum: str, fields: list[dict]):
    registry = LocalSnapshotRegistry(root)
    highest_version = 0
    for entry in (root / ".registry").glob("*.json"):
        try:
            record = json.loads(entry.read_text(encoding="utf-8"))
            candidate = root / entry.stem / "manifest.json"
            if record.get("state") != "approved" or not candidate.is_file():
                continue
            header = json.loads(candidate.read_text(encoding="utf-8"))
            if (
                header.get("dataset_type") != "external_tabular"
                or header.get("source_id") != source.source_id
            ):
                continue
            directory, manifest = registry.open(entry.stem)
            highest_version = max(highest_version, int(manifest["dataset_version"]))
            if (
                manifest.get("source_sha256") == checksum
                and manifest.get("fields") == fields
                and manifest.get("source_attribution") == source.attribution
            ):
                return directory, manifest, highest_version
        except (ValueError, OSError, KeyError, json.JSONDecodeError):
            continue
    return None, None, highest_version


def ingest(source: Source) -> tuple[Path, dict]:
    """Validate, atomically publish and request registry approval for one configured source."""
    if not _NAME.fullmatch(source.source_id) or not source.attribution.strip():
        raise ValueError("source identification and attribution are required")
    if len(source.schema) == 0 or len(source.schema) > MAX_COLUMNS:
        raise ValueError("invalid source schema")
    if any(
        not _NAME.fullmatch(field.name)
        or not (
            pa.types.is_string(field.type)
            or pa.types.is_integer(field.type)
            or pa.types.is_floating(field.type)
            or pa.types.is_boolean(field.type)
            or pa.types.is_date(field.type)
            or pa.types.is_timestamp(field.type)
        )
        for field in source.schema
    ):
        raise ValueError("unsupported source field or type")
    table, checksum = source.reader()
    if table.schema != source.schema or table.num_rows > MAX_ROWS:
        raise ValueError("source schema or row count mismatch")
    if not re.fullmatch(r"[a-f0-9]{64}", checksum):
        raise ValueError("invalid source checksum")
    root = storage.OUTPUT
    if not root.resolve().is_relative_to(storage.ROOT.resolve()):
        raise ValueError("output directory escapes workspace")
    root.mkdir(parents=True, exist_ok=True)
    fields = [{"name": f.name, "type": str(f.type), "nullable": f.nullable} for f in table.schema]
    with _source_lock(root, source.source_id):
        existing, manifest, highest = _existing_source(root, source, checksum, fields)
        if existing is not None:
            return existing, manifest
        return _publish(root, source, table, checksum, fields, highest + 1)


def _publish(root, source, table, checksum, fields, version):
    snapshot = str(uuid.uuid4())
    stage, target = root / (".staging-" + snapshot), root / snapshot
    stage.mkdir()
    try:
        path = stage / "records.parquet"
        pq.write_table(table, path, compression="zstd")
        manifest = {
            "dataset_id": snapshot,
            "dataset_type": "external_tabular",
            "dataset_version": str(version),
            "schema_version": "1",
            "ingested_at": datetime.now(UTC).isoformat(),
            "source_id": source.source_id,
            "source_attribution": source.attribution,
            "source_sha256": checksum,
            "fields": fields,
            "tables": {
                "records": {
                    "rows": table.num_rows,
                    "bytes": path.stat().st_size,
                    "sha256": storage.digest(path),
                }
            },
            "validation": {"status": "passed", "issues": []},
            "capabilities": ["tabular_source_only"],
        }
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        os.rename(stage, target)
        LocalSnapshotRegistry(root).validate_and_approve(snapshot)
        return target, manifest
    except BaseException:
        if stage.exists():
            shutil.rmtree(stage)
        raise
