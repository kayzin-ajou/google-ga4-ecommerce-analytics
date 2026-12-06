from google.cloud import bigquery
from pathlib import Path
from datetime import date, timedelta, datetime
import pyarrow.parquet as pq
import csv
import hashlib
import json
import os
import re

PROJECT_ID = "sceneon-504913"
DATASET_ID = "bigquery-public-data.ga4_obfuscated_sample_ecommerce"

START_DATE = date(2020, 11, 1)
END_DATE = date(2021, 1, 31)

BASE_DIR = Path(__file__).resolve().parents[1]
OUTPUT_DIR = BASE_DIR / "data" / "raw" / "ga4_events"
MANIFEST = BASE_DIR / "data" / "raw" / "ga4_download_manifest.csv"
SUMMARY = BASE_DIR / "data" / "raw" / "ga4_download_summary.json"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def save_manifest(records):
    fields = [
        "table_id",
        "expected_rows",
        "downloaded_rows",
        "file_name",
        "file_size_bytes",
        "sha256",
        "status"
    ]

    with open(MANIFEST, "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)

client = bigquery.Client(project=PROJECT_ID)

table_refs = [
    table
    for table in client.list_tables(DATASET_ID)
    if re.fullmatch(r"events_\d{8}", table.table_id)
]

table_refs.sort(key=lambda table: table.table_id)

expected_ids = []
current = START_DATE

while current <= END_DATE:
    expected_ids.append(f"events_{current:%Y%m%d}")
    current += timedelta(days=1)

actual_ids = [table.table_id for table in table_refs]

if actual_ids != expected_ids:
    raise RuntimeError(
        f"Unexpected daily tables: found {len(actual_ids)}, "
        f"expected {len(expected_ids)}. Download stopped."
    )

tables = [client.get_table(table) for table in table_refs]

expected_total_rows = sum(int(table.num_rows or 0) for table in tables)
expected_total_bytes = sum(int(table.num_bytes or 0) for table in tables)

print("\n========== OFFICIAL DATASET ==========")
print(f"PROJECT: {PROJECT_ID}")
print(f"DATASET: {DATASET_ID}")
print(f"DAILY TABLES: {len(tables)}")
print(f"DATE RANGE: {START_DATE} - {END_DATE}")
print(f"EXPECTED ROWS: {expected_total_rows:,}")
print(f"TABLE STORAGE BYTES: {expected_total_bytes:,}")
print("DOWNLOAD METHOD: BigQuery REST API")
print("STORAGE API: DISABLED")
print("SQL QUERY JOBS: NONE")

records = []

for index, table in enumerate(tables, start=1):
    table_id = table.table_id
    expected_rows = int(table.num_rows or 0)

    target = OUTPUT_DIR / f"{table_id}.parquet"
    temporary = OUTPUT_DIR / f"{table_id}.parquet.tmp"

    if temporary.exists():
        temporary.unlink()

    if target.exists():
        try:
            parquet_file = pq.ParquetFile(target)

            if parquet_file.metadata.num_rows == expected_rows:
                record = {
                    "table_id": table_id,
                    "expected_rows": expected_rows,
                    "downloaded_rows": expected_rows,
                    "file_name": target.name,
                    "file_size_bytes": target.stat().st_size,
                    "sha256": sha256_file(target),
                    "status": "VERIFIED_EXISTING"
                }
                records.append(record)
                save_manifest(records)

                print(f"[{index}/{len(tables)}] SKIP {table_id}")
                continue
        except Exception:
            pass

        target.unlink()

    print(f"[{index}/{len(tables)}] DOWNLOADING {table_id}")

    rows = client.list_rows(
        table,
        page_size=10000
    )

    arrow_table = rows.to_arrow(
        create_bqstorage_client=False
    )

    actual_rows = arrow_table.num_rows

    if actual_rows != expected_rows:
        raise RuntimeError(
            f"Row mismatch: {table_id}: "
            f"{actual_rows} != {expected_rows}"
        )

    pq.write_table(
        arrow_table,
        temporary,
        compression="zstd",
        use_dictionary=True
    )

    os.replace(temporary, target)

    record = {
        "table_id": table_id,
        "expected_rows": expected_rows,
        "downloaded_rows": actual_rows,
        "file_name": target.name,
        "file_size_bytes": target.stat().st_size,
        "sha256": sha256_file(target),
        "status": "SUCCESS"
    }

    records.append(record)
    save_manifest(records)

    print(
        f"    ROWS: {actual_rows:,} | "
        f"SIZE: {target.stat().st_size:,} bytes"
    )

total_rows = sum(record["downloaded_rows"] for record in records)
total_files = len(records)
total_size = sum(
    record["file_size_bytes"] for record in records
)

if total_rows != expected_total_rows:
    raise RuntimeError("Final total row validation failed.")

if total_files != len(tables):
    raise RuntimeError("Final file count validation failed.")

summary = {
    "source": "Google BigQuery Public Dataset",
    "dataset": DATASET_ID,
    "project": PROJECT_ID,
    "start_date": str(START_DATE),
    "end_date": str(END_DATE),
    "table_count": total_files,
    "expected_rows": expected_total_rows,
    "downloaded_rows": total_rows,
    "total_file_size_bytes": total_size,
    "downloaded_at": datetime.now().astimezone().isoformat(),
    "download_method": "BigQuery REST API tabledata.list",
    "storage_api_used": False,
    "query_jobs_created": False,
    "validation": "PASS"
}

with open(SUMMARY, "w") as file:
    json.dump(summary, file, indent=2)

print("\n========== DOWNLOAD COMPLETE ==========")
print(f"TABLES: {total_files}")
print(f"TOTAL ROWS: {total_rows:,}")
print(f"TOTAL SIZE: {total_size / (1024 ** 3):.2f} GiB")
print(f"OUTPUT: {OUTPUT_DIR}")
print(f"MANIFEST: {MANIFEST}")
print(f"SUMMARY: {SUMMARY}")
print("VALIDATION: PASS")
