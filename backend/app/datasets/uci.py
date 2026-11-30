"""Offline, local processing of the authoritative UCI workbook; no fabricated fields."""

import json
import os
import shutil
import time
import uuid
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import openpyxl
import pyarrow as pa
import pyarrow.parquet as pq

from app.datasets.storage import OUTPUT, ROOT, digest

UCI_URL = "https://archive.ics.uci.edu/static/public/502/online%2Bretail%2Bii.zip"
RAW = ROOT / "data" / "raw" / "uci"
COLUMNS = [
    "invoice",
    "stock_code",
    "description",
    "quantity",
    "invoice_date",
    "unit_price",
    "customer_id",
    "country",
]
SCHEMA = pa.schema(
    [
        ("source_sheet", pa.string()),
        ("source_row", pa.int64()),
        ("invoice", pa.string()),
        ("stock_code", pa.string()),
        ("description", pa.string()),
        ("quantity", pa.int64()),
        ("invoice_date", pa.timestamp("us")),
        ("unit_price", pa.float64()),
        ("customer_id", pa.string()),
        ("country", pa.string()),
    ]
)


def extract_official() -> Path:
    archive = RAW / "online_retail_ii.zip"
    workbook = RAW / "online_retail_II.xlsx"
    if not RAW.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("raw path outside workspace")
    if workbook.exists():
        return workbook
    with zipfile.ZipFile(archive) as z:
        members = z.infolist()
        if (
            len(members) != 1
            or members[0].filename != "online_retail_II.xlsx"
            or members[0].file_size > 100_000_000
        ):
            raise ValueError("unexpected archive contents")
        with z.open(members[0]) as source, workbook.open("xb") as dest:
            shutil.copyfileobj(source, dest)
    return workbook


def ingest(workbook: Path) -> tuple[Path, dict]:
    if not workbook.resolve().is_relative_to(RAW.resolve()) or workbook.suffix.lower() != ".xlsx":
        raise ValueError("workbook must reside in UCI raw directory")
    source_sha = digest(workbook)
    snapshot = str(uuid.uuid4())
    if not OUTPUT.resolve().is_relative_to(ROOT.resolve()):
        raise ValueError("output directory escapes workspace")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    stage, target = OUTPUT / (".staging-" + snapshot), OUTPUT / snapshot
    stage.mkdir(exist_ok=False)
    began = time.perf_counter()
    try:
        book = openpyxl.load_workbook(workbook, read_only=True, data_only=True)
        sheet_info = {}
        missing = {name: 0 for name in COLUMNS}
        low = high = None
        rows = negatives = cancelled = 0
        writer = pq.ParquetWriter(stage / "transactions.parquet", SCHEMA, compression="zstd")
        try:
            for sheet in book:
                iterator = sheet.iter_rows(values_only=True)
                header = [str(value).strip() for value in next(iterator)]
                if header != [
                    "Invoice",
                    "StockCode",
                    "Description",
                    "Quantity",
                    "InvoiceDate",
                    "Price",
                    "Customer ID",
                    "Country",
                ]:
                    raise ValueError(f"unexpected workbook columns in {sheet.title}: {header}")
                count = 0
                chunk = []
                for source_row, values in enumerate(iterator, start=2):
                    if len(values) != 8:
                        raise ValueError("unexpected row width")
                    invoice, stock, description, quantity, timestamp, price, customer, country = (
                        values
                    )
                    for key, value in zip(COLUMNS, values):
                        missing[key] += value is None
                    if timestamp is not None:
                        low = min(low, timestamp) if low else timestamp
                        high = max(high, timestamp) if high else timestamp
                    negatives += quantity is not None and quantity < 0
                    cancelled += str(invoice).upper().startswith("C")
                    chunk.append(
                        {
                            "source_sheet": sheet.title,
                            "source_row": source_row,
                            "invoice": str(invoice) if invoice is not None else None,
                            "stock_code": str(stock) if stock is not None else None,
                            "description": str(description) if description is not None else None,
                            "quantity": quantity,
                            "invoice_date": timestamp,
                            "unit_price": price,
                            "customer_id": str(customer) if customer is not None else None,
                            "country": str(country) if country is not None else None,
                        }
                    )
                    count += 1
                    if len(chunk) >= 20_000:
                        writer.write_table(pa.Table.from_pylist(chunk, schema=SCHEMA))
                        chunk.clear()
                if chunk:
                    writer.write_table(pa.Table.from_pylist(chunk, schema=SCHEMA))
                rows += count
                sheet_info[sheet.title] = {"rows": count, "columns": header}
        finally:
            writer.close()
            book.close()
        parquet = stage / "transactions.parquet"
        manifest = {
            "dataset_id": snapshot,
            "dataset_version": "1",
            "dataset_type": "real_uci_online_retail_ii",
            "schema_version": "1",
            "ingested_at": datetime.now(UTC).isoformat(),
            "source_url": UCI_URL,
            "source_workbook_sha256": source_sha,
            "attribution": "Chen, D. (2012), Online Retail II, UCI ML Repository, DOI 10.24432/C5CG6D, CC BY 4.0",
            "currency": "GBP",
            "timestamp_timezone": "unspecified by source",
            "tables": {
                "transactions": {
                    "rows": rows,
                    "columns": len(SCHEMA),
                    "bytes": parquet.stat().st_size,
                    "sha256": digest(parquet),
                }
            },
            "sheets": sheet_info,
            "missing": missing,
            "negative_quantity_rows": negatives,
            "cancellation_invoice_rows": cancelled,
            "date_min": low.isoformat() if low else None,
            "date_max": high.isoformat() if high else None,
            "duration_seconds": round(time.perf_counter() - began, 3),
            "validation": "schema and row preservation only",
            "capabilities": [
                "invoice-line exploration",
                "sales by product or country",
                "repeat customers where identifier exists",
            ],
        }
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        os.rename(stage, target)
        from app.datasets.registry import LocalSnapshotRegistry

        LocalSnapshotRegistry(OUTPUT).validate_and_approve(snapshot)
        return target, manifest
    except BaseException:
        if stage.exists() and stage.parent.resolve() == OUTPUT.resolve():
            shutil.rmtree(stage)
        raise


if __name__ == "__main__":
    path, report = ingest(extract_official())
    print(json.dumps({"snapshot": path.name, **report}))
