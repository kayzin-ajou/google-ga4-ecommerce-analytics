from pathlib import Path
from collections import Counter
from datetime import date, timedelta, datetime
from importlib.metadata import version, PackageNotFoundError
import pyarrow.parquet as pq
import csv
import json
import shutil
import sys
import platform

BASE = Path(__file__).resolve().parents[1]
DATA = BASE / "data/raw/ga4_events"
MANIFEST = BASE / "data/raw/ga4_download_manifest.csv"
SUMMARY = BASE / "data/raw/ga4_download_summary.json"

REPORTS = BASE / "reports"
DOCS = BASE / "docs"

REPORTS.mkdir(exist_ok=True)
DOCS.mkdir(exist_ok=True)

print("\n========== STEP 3.2: ENVIRONMENT ==========")

if sys.prefix == sys.base_prefix:
    raise RuntimeError("Virtual environment is not active.")

print("VIRTUAL ENVIRONMENT: PASS")
print(f"PYTHON: {platform.python_version()}")
print(f"EXECUTABLE: {sys.executable}")

packages = [
    "google-cloud-bigquery",
    "pandas",
    "numpy",
    "pyarrow",
    "db-dtypes",
    "duckdb",
    "openpyxl",
    "plotly",
    "streamlit",
    "pytest"
]

package_versions = {}

for package in packages:
    try:
        installed = version(package)
        package_versions[package] = installed
        print(f"{package}: {installed}")
    except PackageNotFoundError:
        package_versions[package] = "NOT INSTALLED"
        print(f"{package}: NOT INSTALLED")

disk = shutil.disk_usage(BASE)

print(f"\nDISK FREE: {disk.free / 1024**3:.2f} GiB")

print("\n========== STEP 3.3: DATASET SCHEMA ==========")

with open(MANIFEST, newline="") as f:
    manifest = list(csv.DictReader(f))

with open(SUMMARY) as f:
    download_summary = json.load(f)

expected_dates = []
current = date(2020, 11, 1)

while current <= date(2021, 1, 31):
    expected_dates.append(f"events_{current:%Y%m%d}")
    current += timedelta(days=1)

if len(manifest) != 92:
    raise RuntimeError("Manifest must contain 92 records.")

if len(expected_dates) != 92:
    raise RuntimeError("Unexpected date range.")

files = sorted(DATA.glob("events_*.parquet"))

if len(files) != 92:
    raise RuntimeError(f"Expected 92 files, found {len(files)}.")

manifest_map = {r["table_id"]: r for r in manifest}

if set(manifest_map) != set(expected_dates):
    raise RuntimeError("Manifest table mismatch.")

if {f.stem for f in files} != set(expected_dates):
    raise RuntimeError("Parquet file mismatch.")

schema_reference = None
total_rows = 0
total_bytes = 0
file_details = []

for index, path in enumerate(files, 1):

    parquet = pq.ParquetFile(path)
    rows = parquet.metadata.num_rows
    size = path.stat().st_size

    expected_rows = int(
        manifest_map[path.stem]["expected_rows"]
    )

    if rows != expected_rows:
        raise RuntimeError(f"Row mismatch: {path.name}")

    schema = parquet.schema_arrow

    if schema_reference is None:
        schema_reference = schema
    elif not schema.equals(
        schema_reference,
        check_metadata=False
    ):
        raise RuntimeError(f"Schema mismatch: {path.name}")

    total_rows += rows
    total_bytes += size

    file_details.append({
        "table": path.stem,
        "rows": rows,
        "size_bytes": size,
        "row_groups": parquet.metadata.num_row_groups
    })

    if index % 20 == 0 or index == 92:
        print(f"Schema checked: {index}/92")

print("\n========== GA4 SOURCE SCHEMA ==========")

schema_lines = [
    "# GA4 Raw Dataset Schema",
    "",
    "Source: Google BigQuery Public Dataset",
    "Dataset: bigquery-public-data.ga4_obfuscated_sample_ecommerce",
    "Period: 2020-11-01 to 2021-01-31",
    "",
    f"Total fields: {len(schema_reference)}",
    "",
    "| Field | Data Type |",
    "|---|---|"
]

for field in schema_reference:
    print(f"{field.name}: {field.type}")
    schema_lines.append(
        f"| `{field.name}` | `{field.type}` |"
    )

schema_lines.extend([
    "",
    "Nested fields such as event_params, user_properties,",
    "device, geo, ecommerce and items are preserved.",
])

(BASE / "docs/ga4_raw_schema.md").write_text(
    "\n".join(schema_lines)
)

print("\n========== STEP 3.4: FULL DATA PROFILING ==========")

selected = [
    "event_date",
    "event_name",
    "event_timestamp",
    "user_pseudo_id",
    "platform"
]

available = [
    name for name in selected
    if name in schema_reference.names
]

event_counts = Counter()
daily_counts = Counter()
platform_counts = Counter()
unique_users = set()
null_counts = Counter()

timestamp_min = None
timestamp_max = None
date_mismatches = 0
profiled_rows = 0

for index, path in enumerate(files, 1):

    parquet = pq.ParquetFile(path)
    expected_date = path.stem[-8:]

    for batch in parquet.iter_batches(
        batch_size=100000,
        columns=available
    ):

        values = {
            name: batch.column(
                batch.schema.get_field_index(name)
            ).to_pylist()
            for name in available
        }

        batch_rows = batch.num_rows
        profiled_rows += batch_rows

        if "event_date" in values:
            for value in values["event_date"]:
                if value is None:
                    null_counts["event_date"] += 1
                else:
                    value = str(value)
                    daily_counts[value] += 1

                    if value != expected_date:
                        date_mismatches += 1

        if "event_name" in values:
            for value in values["event_name"]:
                if value is None:
                    null_counts["event_name"] += 1
                else:
                    event_counts[str(value)] += 1

        if "user_pseudo_id" in values:
            for value in values["user_pseudo_id"]:
                if value is None:
                    null_counts["user_pseudo_id"] += 1
                else:
                    unique_users.add(value)

        if "platform" in values:
            for value in values["platform"]:
                if value is None:
                    null_counts["platform"] += 1
                else:
                    platform_counts[str(value)] += 1

        if "event_timestamp" in values:
            timestamps = [
                value for value in values["event_timestamp"]
                if value is not None
            ]

            if timestamps:
                current_min = min(timestamps)
                current_max = max(timestamps)

                timestamp_min = (
                    current_min if timestamp_min is None
                    else min(timestamp_min, current_min)
                )

                timestamp_max = (
                    current_max if timestamp_max is None
                    else max(timestamp_max, current_max)
                )

    if index % 20 == 0 or index == 92:
        print(f"Profiled: {index}/92 files")

if profiled_rows != total_rows:
    raise RuntimeError("Profiling row count mismatch.")

print("\n========== EVENT DISTRIBUTION ==========")

for name, count in event_counts.most_common():
    print(f"{name}: {count:,}")

def save_counter(filename, key_name, counter):
    with open(REPORTS / filename, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow([key_name, "event_count"])
        for key, value in sorted(counter.items()):
            writer.writerow([key, value])

save_counter(
    "ga4_event_name_distribution.csv",
    "event_name",
    event_counts
)

save_counter(
    "ga4_daily_event_counts.csv",
    "event_date",
    daily_counts
)

save_counter(
    "ga4_platform_distribution.csv",
    "platform",
    platform_counts
)

print("\n========== STEP 3.5: FINAL REPORT ==========")

profile = {
    "project": "Project 6 - Google GA4 Analytics",
    "source": "Google BigQuery Public Dataset",
    "dataset": "bigquery-public-data.ga4_obfuscated_sample_ecommerce",
    "analysis_period": "2020-11-01 to 2021-01-31",
    "inspection_date": datetime.now().astimezone().isoformat(),
    "environment": {
        "python": platform.python_version(),
        "packages": package_versions,
        "virtual_environment": True
    },
    "data": {
        "daily_tables": len(files),
        "total_rows": total_rows,
        "total_size_bytes": total_bytes,
        "unique_users": len(unique_users),
        "unique_event_types": len(event_counts),
        "event_date_mismatches": date_mismatches,
        "null_counts": dict(null_counts),
        "event_timestamp_min": timestamp_min,
        "event_timestamp_max": timestamp_max
    },
    "event_distribution": dict(event_counts),
    "daily_distribution": dict(daily_counts),
    "platform_distribution": dict(platform_counts),
    "validation": {
        "files": "PASS",
        "row_counts": "PASS",
        "schemas": "PASS",
        "full_data_scan": "PASS",
        "manifest": "PASS"
    }
}

with open(REPORTS / "ga4_data_profile.json", "w") as f:
    json.dump(profile, f, indent=2, default=str)

with open(REPORTS / "ga4_file_inventory.csv", "w", newline="") as f:
    writer = csv.DictWriter(
        f,
        fieldnames=["table", "rows", "size_bytes", "row_groups"]
    )
    writer.writeheader()
    writer.writerows(file_details)

print(f"TOTAL TABLES: {len(files)}")
print(f"TOTAL ROWS: {total_rows:,}")
print(f"TOTAL SIZE: {total_bytes / 1024**3:.2f} GiB")
print(f"UNIQUE USERS: {len(unique_users):,}")
print(f"EVENT TYPES: {len(event_counts)}")
print(f"DATE MISMATCHES: {date_mismatches}")

print("\n========== GENERATED REPORTS ==========")
print("docs/ga4_raw_schema.md")
print("reports/ga4_data_profile.json")
print("reports/ga4_event_name_distribution.csv")
print("reports/ga4_daily_event_counts.csv")
print("reports/ga4_platform_distribution.csv")
print("reports/ga4_file_inventory.csv")

print("\n========== STEP 3 COMPLETE ==========")
print("ENVIRONMENT: PASS")
print("SCHEMA: PASS")
print("DATA PROFILING: PASS")
print("REPORTS: GENERATED")
print("VALIDATION: PASS")
