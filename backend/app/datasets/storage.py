"""Atomic, workspace-contained snapshot publication."""

import gc
import hashlib
import json
import os
import shutil
import sys
import time
import uuid
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from app.datasets.config import GenerationConfig
from app.datasets.synthetic import FunnelConfig, generate
from app.datasets.validation import validate

ROOT = Path(__file__).resolve().parents[3]
OUTPUT = ROOT / "data" / "processed"


def peak_memory_bytes() -> int | None:
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("page_faults", wintypes.DWORD)] + [
            (name, ctypes.c_size_t)
            for name in (
                "peak_working_set",
                "working_set",
                "quota_peak_paged",
                "quota_paged",
                "quota_peak_nonpaged",
                "quota_nonpaged",
                "pagefile",
                "peak_pagefile",
            )
        ]

    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    ctypes.windll.kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    process = ctypes.windll.kernel32.GetCurrentProcess()
    ctypes.windll.psapi.GetProcessMemoryInfo.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(Counters),
        wintypes.DWORD,
    ]
    if not ctypes.windll.psapi.GetProcessMemoryInfo(process, ctypes.byref(counters), counters.cb):
        return None
    return int(counters.peak_working_set)


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def publish(
    config: GenerationConfig,
    controls: FunnelConfig | None = None,
    *,
    include_seed_metadata: bool = True,
) -> tuple[Path, dict]:
    started = time.perf_counter()
    if not OUTPUT.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("output directory escapes workspace")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    snapshot_id = str(uuid.uuid4())
    stage = OUTPUT / (".staging-" + snapshot_id)
    destination = OUTPUT / snapshot_id
    stage.mkdir(exist_ok=False)
    try:
        tables = generate(config, controls)
        validation = validate(tables, require_v2=True)
        if validation["status"] != "passed":
            raise ValueError(str(validation["issues"]))
        entries = {}
        for name, frame in tables.items():
            frame["snapshot_id"] = snapshot_id
            path = stage / f"{name}.parquet"
            arrow = pa.Table.from_pandas(frame, preserve_index=False)
            for column in {
                "list_price",
                "unit_cost",
                "unit_price",
                "discount",
                "item_discount",
                "allocated_order_discount",
                "order_discount",
                "amount",
                "spend",
                "refund_amount",
            } & set(arrow.column_names):
                index = arrow.column_names.index(column)
                arrow = arrow.set_column(
                    index, column, pc.cast(arrow[column], pa.decimal128(18, 2), safe=False)
                )
            if "day" in arrow.column_names:
                index = arrow.column_names.index("day")
                arrow = arrow.set_column(index, "day", pc.cast(arrow["day"], pa.date32()))
            pq.write_table(arrow, path, compression="zstd")
            entries[name] = {
                "rows": len(frame),
                "columns": len(frame.columns),
                "bytes": path.stat().st_size,
                "sha256": digest(path),
                "nulls": {k: int(v) for k, v in frame.isna().sum().items() if v},
            }
        manifest = {
            "dataset_id": snapshot_id,
            "dataset_version": "0.1.0",
            "dataset_type": "synthetic",
            "schema_version": "2",
            "generated_at": datetime.now(UTC).isoformat(),
            "seed": config.seed,
            "date_start": config.start.isoformat(),
            "date_end_exclusive": config.end.isoformat(),
            "generation_config": {
                k: str(v) if k in {"start", "end"} else v for k, v in asdict(config).items()
            },
            "tables": entries,
            "validation": validation,
            "capabilities": ["relational exploration"],
            "generation_seconds": round(time.perf_counter() - started, 3),
            "process_peak_working_set_bytes": peak_memory_bytes(),
        }
        if not include_seed_metadata:
            manifest.pop("seed", None)
            manifest["generation_config"].pop("seed", None)
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        os.rename(stage, destination)
        del tables, frame, arrow
        gc.collect()
        from app.datasets.registry import LocalSnapshotRegistry

        LocalSnapshotRegistry(OUTPUT).validate_and_approve(snapshot_id)
        return destination, manifest
    except BaseException:
        if stage.exists() and stage.parent.resolve() == OUTPUT.resolve():
            shutil.rmtree(stage)
        raise
