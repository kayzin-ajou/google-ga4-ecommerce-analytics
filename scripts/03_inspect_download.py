from pathlib import Path
import csv
import json
import hashlib
import pyarrow.parquet as pq
from datetime import date, timedelta
from collections import Counter

BASE = Path(__file__).resolve().parents[1]
DATA = BASE / "data/raw/ga4_events"
MANIFEST = BASE / "data/raw/ga4_download_manifest.csv"
SUMMARY = BASE / "data/raw/ga4_download_summary.json"

assert DATA.exists(), "Raw data directory missing."
assert MANIFEST.exists(), "Download manifest missing."
assert SUMMARY.exists(), "Download summary missing."

with open(SUMMARY) as f:
    summary = json.load(f)

with open(MANIFEST, newline="") as f:
    records = list(csv.DictReader(f))

expected = []
d = date(2020, 11, 1)

while d <= date(2021, 1, 31):
    expected.append(f"events_{d:%Y%m%d}")
    d += timedelta(days=1)

files = sorted(DATA.glob("events_*.parquet"))

assert len(expected) == 92
assert len(records) == 92, f"Manifest: {len(records)} records"
assert len(files) == 92, f"Parquet files: {len(files)}"

record_map = {r["table_id"]: r for r in records}

assert set(record_map) == set(expected)
assert {f.stem for f in files} == set(expected)

total_rows = 0
total_bytes = 0
reference_schema = None

print("\n========== FILE VALIDATION ==========")

for i, table_id in enumerate(expected, 1):
    path = DATA / f"{table_id}.parquet"
    record = record_map[table_id]

    assert path.exists(), f"Missing: {table_id}"

    parquet = pq.ParquetFile(path)
    rows = parquet.metadata.num_rows
    size = path.stat().st_size

    assert rows == int(record["expected_rows"]), \
        f"Row mismatch: {table_id}"

    assert rows == int(record["downloaded_rows"]), \
        f"Downloaded row mismatch: {table_id}"

    if reference_schema is None:
        reference_schema = parquet.schema_arrow
    else:
        assert parquet.schema_arrow.equals(
            reference_schema, check_metadata=False
        ), f"Schema mismatch: {table_id}"

    digest = hashlib.sha256(path.read_bytes()).hexdigest()

    assert digest == record["sha256"], \
        f"Checksum mismatch: {table_id}"

    total_rows += rows
    total_bytes += size

    if i % 10 == 0 or i == 92:
        print(f"Verified: {i}/92")

assert total_rows == int(summary["downloaded_rows"])
assert total_rows == int(summary["expected_rows"])
assert summary["validation"] == "PASS"

print("\n========== DATA INSPECTION ==========")

print("DATE RANGE: 2020-11-01 to 2021-01-31")
print(f"TOTAL TABLES: {len(files)}")
print(f"TOTAL ROWS: {total_rows:,}")
print(f"TOTAL SIZE: {total_bytes / (1024**3):.2f} GiB")

print("\n========== SCHEMA ==========")

for field in reference_schema:
    print(f"{field.name}: {field.type}")

print("\n========== SAMPLE EVENTS ==========")

first_file = pq.ParquetFile(files[0])
columns = [
    c for c in [
        "event_date",
        "event_name",
        "event_timestamp",
        "user_pseudo_id"
    ]
    if c in first_file.schema_arrow.names
]

batch = next(first_file.iter_batches(
    batch_size=1000,
    columns=columns
))

if "event_name" in columns:
    counts = Counter(batch.column("event_name").to_pylist())
    for name, count in counts.most_common(10):
        print(f"{name}: {count}")

print("\n========== FINAL VALIDATION ==========")
print("FILES: PASS")
print("ROW COUNTS: PASS")
print("SCHEMAS: PASS")
print("SHA256: PASS")
print("DATASET: PASS")
print("ALL VALIDATIONS PASSED")
