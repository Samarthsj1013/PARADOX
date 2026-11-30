"""Fail-closed local approval registry; not an operating-system security boundary."""

import hashlib
import json
import os
import re
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

from app.datasets.validation import KEYS, validate

_TABLE = re.compile(r"^[a-z][a-z0-9_]*$")
VALIDATION_VERSION = "2-final-rules-20261128d"


def _id(snapshot: str) -> str:
    if str(uuid.UUID(snapshot)) != snapshot:
        raise ValueError("snapshot must be an opaque UUID")
    return snapshot


def _digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for part in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(part)
    return h.hexdigest()


class LocalSnapshotRegistry:
    def __init__(self, root: Path):
        self.root = root.resolve()
        self.registry = self.root / ".registry"

    def _entry(self, snapshot: str) -> Path:
        return self.registry / f"{_id(snapshot)}.json"

    @contextmanager
    def _lock(self, snapshot: str):
        self.registry.mkdir(parents=True, exist_ok=True)
        lock = self.registry / f"{_id(snapshot)}.lock"
        try:
            descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError as exc:
            raise ValueError("snapshot registry is busy") from exc
        try:
            os.close(descriptor)
            yield
        finally:
            lock.unlink(missing_ok=True)

    def _write(self, snapshot: str, record: dict) -> None:
        path = self._entry(snapshot)
        temporary = path.with_suffix(f".{uuid.uuid4().hex}.tmp")
        try:
            with temporary.open("x", encoding="utf-8") as handle:
                json.dump(record, handle, sort_keys=True)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)

    def _revoked(self, snapshot: str) -> bool:
        legacy = self.root / "revoked.json"
        return legacy.exists() and snapshot in json.loads(legacy.read_text(encoding="utf-8"))

    def _directory(self, snapshot: str) -> Path:
        directory = self.root / _id(snapshot)
        if (
            directory.is_symlink()
            or directory.resolve().parent != self.root
            or not directory.is_dir()
        ):
            raise ValueError("unknown or unsafe snapshot")
        return directory

    def _check_files(self, snapshot: str, manifest_digest: str | None = None) -> tuple[Path, dict]:
        directory = self._directory(snapshot)
        manifest_path = directory / "manifest.json"
        if manifest_path.is_symlink() or not manifest_path.is_file():
            raise ValueError("snapshot manifest missing or unsafe")
        if manifest_digest is not None and _digest(manifest_path) != manifest_digest:
            raise ValueError("snapshot manifest checksum mismatch")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("dataset_id") != snapshot or not isinstance(manifest.get("tables"), dict):
            raise ValueError("invalid snapshot manifest")
        for table, metadata in manifest["tables"].items():
            if not _TABLE.fullmatch(table):
                raise ValueError("invalid table identifier")
            path = directory / f"{table}.parquet"
            if path.is_symlink() or not path.is_file() or _digest(path) != metadata.get("sha256"):
                raise ValueError(f"snapshot table checksum mismatch: {table}")
            if pq.read_metadata(path).num_rows != metadata.get("rows"):
                raise ValueError(f"snapshot table row count mismatch: {table}")
        if not manifest["tables"]:
            raise ValueError("snapshot contains no tables")
        return directory, manifest

    def validate_and_approve(
        self,
        snapshot: str,
        *,
        expected_issues: frozenset[str] | None = None,
        revalidate: bool = False,
    ) -> dict:
        snapshot = _id(snapshot)
        with self._lock(snapshot):
            if self._revoked(snapshot):
                raise ValueError("snapshot has been revoked")
            entry = self._entry(snapshot)
            if entry.exists():
                old = json.loads(entry.read_text(encoding="utf-8"))
                if not revalidate or old.get("state") != "approved":
                    raise ValueError("snapshot already registered or not eligible for revalidation")
            record = {
                "snapshot_id": snapshot,
                "state": "staged",
                "updated_at": datetime.now(UTC).isoformat(),
            }
            self._write(snapshot, record)
            try:
                directory, manifest = self._check_files(snapshot)
                data_type = manifest.get("dataset_type")
                if data_type == "synthetic":
                    if set(manifest["tables"]) != set(KEYS):
                        raise ValueError("incomplete synthetic snapshot")
                    frames = {name: pd.read_parquet(directory / f"{name}.parquet") for name in KEYS}
                    result = validate(frames, require_v2=manifest.get("schema_version") == "2")
                    if expected_issues is None:
                        if result["status"] != "passed":
                            raise ValueError("persisted snapshot failed validation")
                    else:
                        allowed_missing = (
                            "order_items.order_id:",
                            "payments.order_id:",
                            "logistics.order_id:",
                            "returns.order_id:",
                            "session references unknown converted order",
                            "shipment for non-completed order",
                            "inventory conservation:",
                        )
                        duplicate_only = len(expected_issues) == 1 and any(
                            re.fullmatch(r"orders: [1-9][0-9]* duplicate keys", item)
                            for item in expected_issues
                        )
                        missing_only = any(
                            item.startswith("order_items.order_id:") for item in expected_issues
                        ) and all(item.startswith(allowed_missing) for item in expected_issues)
                        if (
                            not (duplicate_only or missing_only)
                            or frozenset(result["issues"]) != expected_issues
                        ):
                            raise ValueError("persisted snapshot has unexpected validation results")
                elif data_type == "external_tabular":
                    if expected_issues is not None or set(manifest["tables"]) != {"records"}:
                        raise ValueError("invalid external dataset")
                    schema = pq.read_schema(directory / "records.parquet")
                    fields = [
                        {"name": field.name, "type": str(field.type), "nullable": field.nullable}
                        for field in schema
                    ]
                    if fields != manifest.get("fields") or not fields or len(fields) > 128:
                        raise ValueError("external dataset schema mismatch")
                    if not all(
                        re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,63}", f["name"]) for f in fields
                    ):
                        raise ValueError("invalid external dataset field")
                    if manifest["tables"]["records"]["rows"] > 100_000:
                        raise ValueError("external dataset exceeds row limit")
                    if not re.fullmatch(r"[a-f0-9]{64}", manifest.get("source_sha256", "")):
                        raise ValueError("invalid external source checksum")
                elif data_type == "real_uci_online_retail_ii":
                    if expected_issues is not None:
                        raise ValueError("exceptions are not permitted for real datasets")
                    if set(manifest["tables"]) != {"transactions"}:
                        raise ValueError("invalid real dataset tables")
                    from app.datasets.uci import SCHEMA

                    if not pq.read_schema(directory / "transactions.parquet").equals(
                        SCHEMA, check_metadata=False
                    ):
                        raise ValueError("invalid real dataset schema")
                    if (
                        sum(x["rows"] for x in manifest.get("sheets", {}).values())
                        != manifest["tables"]["transactions"]["rows"]
                    ):
                        raise ValueError("source sheet row counts do not reconcile")
                else:
                    raise ValueError("unsupported dataset type")
                record.update(
                    state="validated",
                    manifest_sha256=_digest(directory / "manifest.json"),
                    validation_mode="with_exceptions" if expected_issues is not None else "clean",
                    rules_version=VALIDATION_VERSION,
                )
                self._write(snapshot, record)
                record.update(state="approved", updated_at=datetime.now(UTC).isoformat())
                self._write(snapshot, record)
                return record
            except Exception:
                record.update(state="rejected", updated_at=datetime.now(UTC).isoformat())
                self._write(snapshot, record)
                raise

    def open(self, snapshot: str) -> tuple[Path, dict]:
        snapshot = _id(snapshot)
        if self._revoked(snapshot):
            raise ValueError("snapshot has been revoked")
        path = self._entry(snapshot)
        if not path.is_file() or path.is_symlink():
            raise ValueError("snapshot is unknown or unapproved")
        record = json.loads(path.read_text(encoding="utf-8"))
        if record.get("snapshot_id") != snapshot or record.get("state") != "approved":
            raise ValueError("snapshot is not approved")
        if record.get("rules_version") != VALIDATION_VERSION:
            raise ValueError("snapshot approval requires current validation rules")
        digest = record.get("manifest_sha256")
        if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
            raise ValueError("invalid approval record")
        return self._check_files(snapshot, digest)

    def revoke(self, snapshot: str) -> None:
        with self._lock(snapshot):
            path = self._entry(snapshot)
            if not path.is_file():
                self._directory(snapshot)
                record = {"snapshot_id": snapshot}
            else:
                record = json.loads(path.read_text(encoding="utf-8"))
            record.update(state="revoked", updated_at=datetime.now(UTC).isoformat())
            self._write(snapshot, record)
