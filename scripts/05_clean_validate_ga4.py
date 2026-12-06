from pathlib import Path
from collections import Counter
from datetime import datetime, date, timezone, timedelta
import pyarrow as pa
import pyarrow.parquet as pq
import hashlib
import csv
import json
import os

BASE = Path(__file__).resolve().parents[1]

RAW = BASE / "data/raw/ga4_events"
STAGING = BASE / "data/staging/ga4_events_clean"
REPORTS = BASE / "reports"
DOCS = BASE / "docs"
MANIFEST = BASE / "data/raw/ga4_download_manifest.csv"

STAGING.mkdir(parents=True, exist_ok=True)
REPORTS.mkdir(parents=True, exist_ok=True)
DOCS.mkdir(parents=True, exist_ok=True)

START_DATE = date(2020, 11, 1)
END_DATE = date(2021, 1, 31)
BATCH_SIZE = 50000

# --------------------------------------------------
# 1. Utility functions
# --------------------------------------------------

def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def clean_string(value):
    if value is None:
        return None

    result = str(value).strip()
    return result if result else None


def to_integer(value):
    if value is None:
        return None

    try:
        return int(value)
    except (ValueError, TypeError, OverflowError):
        return None


def parse_event_date(value):
    if value is None:
        return None

    try:
        return datetime.strptime(
            str(value), "%Y%m%d"
        ).date()
    except (ValueError, TypeError):
        return None


def parse_timestamp(value):
    if value is None:
        return None

    try:
        micros = int(value)

        if micros <= 0:
            return None

        return (
            datetime(1970, 1, 1, tzinfo=timezone.utc)
            + timedelta(microseconds=micros)
        )
    except (ValueError, TypeError, OverflowError):
        return None


def get_event_parameter(params, key):
    for param in params or []:
        if not param:
            continue

        if param.get("key") != key:
            continue

        value = param.get("value") or {}

        for field in [
            "int_value",
            "string_value",
            "double_value",
            "float_value"
        ]:
            result = value.get(field)

            if result is not None:
                return result

    return None


def get_transaction_id(row, params):
    ecommerce = row.get("ecommerce") or {}

    transaction_id = clean_string(
        ecommerce.get("transaction_id")
    )

    if transaction_id is None:
        transaction_id = clean_string(
            get_event_parameter(params, "transaction_id")
        )

    return transaction_id


def negative_number(value):
    if value is None:
        return False

    try:
        return float(value) < 0
    except (ValueError, TypeError):
        return False


# --------------------------------------------------
# 2. Source validation
# --------------------------------------------------

print("\n========== STEP 4.1: RAW DATA VALIDATION ==========")

if not MANIFEST.exists():
    raise FileNotFoundError("Raw manifest not found.")

with open(MANIFEST, newline="") as f:
    raw_manifest = list(csv.DictReader(f))

expected_dates = []
current = START_DATE

while current <= END_DATE:
    expected_dates.append(f"events_{current:%Y%m%d}")
    current += timedelta(days=1)

if len(raw_manifest) != 92:
    raise RuntimeError("Expected 92 raw manifest records.")

manifest_map = {
    row["table_id"]: row for row in raw_manifest
}

if set(manifest_map) != set(expected_dates):
    raise RuntimeError("Raw manifest date mismatch.")

raw_files = sorted(RAW.glob("events_*.parquet"))

if len(raw_files) != 92:
    raise RuntimeError(
        f"Expected 92 raw files, found {len(raw_files)}"
    )

for index, path in enumerate(raw_files, 1):
    record = manifest_map[path.stem]

    if sha256_file(path) != record["sha256"]:
        raise RuntimeError(
            f"Raw checksum mismatch: {path.name}"
        )

    parquet = pq.ParquetFile(path)

    if parquet.metadata.num_rows != int(record["expected_rows"]):
        raise RuntimeError(
            f"Raw row count mismatch: {path.name}"
        )

    if index % 20 == 0 or index == 92:
        print(f"RAW VERIFIED: {index}/92")

print("RAW DATA: PASS")
print("ORIGINAL FILES: PRESERVED")


# --------------------------------------------------
# 3. Define normalized output fields
# --------------------------------------------------

DERIVED_TYPES = {
    "event_date_clean": pa.date32(),
    "event_timestamp_utc": pa.timestamp("us", tz="UTC"),
    "event_name_clean": pa.string(),
    "user_pseudo_id_clean": pa.string(),
    "ga_session_id": pa.int64(),
    "ga_session_number": pa.int64(),
    "transaction_id_clean": pa.string(),
    "event_params_count": pa.int32(),
    "user_properties_count": pa.int32(),
    "items_count": pa.int32(),
    "has_items": pa.bool_(),
    "has_user_pseudo_id": pa.bool_(),
    "has_session_id": pa.bool_(),
    "is_purchase_event": pa.bool_(),
    "is_refund_event": pa.bool_(),
    "event_date_matches_partition": pa.bool_(),
}

# --------------------------------------------------
# 4. Quality metric definitions
# --------------------------------------------------

QUALITY_DEFINITIONS = {
    "null_event_date": (
        "CRITICAL",
        "Inspect missing source event dates."
    ),
    "invalid_event_date": (
        "CRITICAL",
        "Inspect dates that cannot be parsed."
    ),
    "date_partition_mismatch": (
        "CRITICAL",
        "Compare event_date with the source daily table."
    ),
    "null_event_timestamp": (
        "CRITICAL",
        "Inspect missing event timestamps."
    ),
    "invalid_event_timestamp": (
        "CRITICAL",
        "Inspect timestamps that cannot be converted."
    ),
    "null_event_name": (
        "CRITICAL",
        "Inspect missing event names."
    ),
    "blank_event_name": (
        "CRITICAL",
        "Inspect empty event names."
    ),
    "missing_user_pseudo_id": (
        "INFO",
        "Retain records; user identification may be unavailable."
    ),
    "missing_session_id": (
        "INFO",
        "Retain records; session attribution may be unavailable."
    ),
    "missing_purchase_transaction_id": (
        "WARNING",
        "Review purchase records without transaction identifiers."
    ),
    "missing_item_id": (
        "WARNING",
        "Review product identification completeness."
    ),
    "missing_item_name": (
        "INFO",
        "Review product naming completeness."
    ),
    "negative_item_price": (
        "REVIEW",
        "Investigate negative prices without automatically changing them."
    ),
    "negative_item_quantity": (
        "REVIEW",
        "Investigate negative quantities without automatically changing them."
    ),
}

# --------------------------------------------------
# 5. Process all daily files
# --------------------------------------------------

print("\n========== STEP 4.2-4.8: CLEANING ==========")

total_metrics = Counter()
daily_results = []
clean_manifest = []

reference_schema = None
raw_total_rows = 0
clean_total_rows = 0

for file_index, raw_path in enumerate(raw_files, 1):

    table_id = raw_path.stem
    expected_partition = table_id[-8:]

    target = STAGING / f"{table_id}.parquet"
    temporary = STAGING / f"{table_id}.parquet.tmp"

    source = pq.ParquetFile(raw_path)

    daily = Counter()
    writer = None
    daily_rows = 0

    try:
        for batch in source.iter_batches(
            batch_size=BATCH_SIZE
        ):

            rows = batch.to_pylist()
            count = len(rows)

            derived = {
                name: []
                for name in DERIVED_TYPES
            }

            for row in rows:

                daily["total_rows"] += 1
                daily_rows += 1

                # Event date
                raw_date = row.get("event_date")
                event_date = parse_event_date(raw_date)

                if raw_date is None:
                    daily["null_event_date"] += 1
                elif event_date is None:
                    daily["invalid_event_date"] += 1
                elif event_date.strftime("%Y%m%d") != expected_partition:
                    daily["date_partition_mismatch"] += 1

                derived["event_date_clean"].append(event_date)

                derived["event_date_matches_partition"].append(
                    event_date is not None
                    and event_date.strftime("%Y%m%d") == expected_partition
                )

                # Timestamp
                raw_timestamp = row.get("event_timestamp")
                timestamp = parse_timestamp(raw_timestamp)

                if raw_timestamp is None:
                    daily["null_event_timestamp"] += 1
                elif timestamp is None:
                    daily["invalid_event_timestamp"] += 1

                derived["event_timestamp_utc"].append(timestamp)

                # Event name
                raw_name = row.get("event_name")
                event_name = clean_string(raw_name)

                if raw_name is None:
                    daily["null_event_name"] += 1
                elif event_name is None:
                    daily["blank_event_name"] += 1

                derived["event_name_clean"].append(event_name)

                # User
                user_id = clean_string(
                    row.get("user_pseudo_id")
                )

                if user_id is None:
                    daily["missing_user_pseudo_id"] += 1

                derived["user_pseudo_id_clean"].append(user_id)
                derived["has_user_pseudo_id"].append(
                    user_id is not None
                )

                # Event parameters
                params = row.get("event_params") or []

                session_id = to_integer(
                    get_event_parameter(params, "ga_session_id")
                )

                session_number = to_integer(
                    get_event_parameter(params, "ga_session_number")
                )

                if session_id is None:
                    daily["missing_session_id"] += 1

                derived["ga_session_id"].append(session_id)
                derived["ga_session_number"].append(session_number)
                derived["has_session_id"].append(
                    session_id is not None
                )
                derived["event_params_count"].append(len(params))

                # User properties
                properties = row.get("user_properties") or []

                derived["user_properties_count"].append(
                    len(properties)
                )

                # Transaction
                transaction_id = get_transaction_id(
                    row, params
                )

                if event_name == "purchase":
                    daily["purchase_events"] += 1

                    if transaction_id is None:
                        daily["missing_purchase_transaction_id"] += 1

                if event_name == "refund":
                    daily["refund_events"] += 1

                derived["transaction_id_clean"].append(
                    transaction_id
                )

                derived["is_purchase_event"].append(
                    event_name == "purchase"
                )

                derived["is_refund_event"].append(
                    event_name == "refund"
                )

                # Product items
                items = row.get("items") or []

                derived["items_count"].append(len(items))
                derived["has_items"].append(len(items) > 0)

                daily["total_items"] += len(items)

                for item in items:

                    if not clean_string(item.get("item_id")):
                        daily["missing_item_id"] += 1

                    if not clean_string(item.get("item_name")):
                        daily["missing_item_name"] += 1

                    if (
                        negative_number(item.get("price"))
                        or negative_number(item.get("price_in_usd"))
                    ):
                        daily["negative_item_price"] += 1

                    if negative_number(item.get("quantity")):
                        daily["negative_item_quantity"] += 1

            # Preserve all original fields
            output_table = pa.Table.from_batches([batch])

            # Append standardized fields
            for name, values in derived.items():
                output_table = output_table.append_column(
                    name,
                    pa.array(
                        values,
                        type=DERIVED_TYPES[name]
                    )
                )

            if writer is None:
                writer = pq.ParquetWriter(
                    temporary,
                    output_table.schema,
                    compression="zstd",
                    use_dictionary=True
                )

                if reference_schema is None:
                    reference_schema = output_table.schema

                elif not output_table.schema.equals(
                    reference_schema,
                    check_metadata=False
                ):
                    raise RuntimeError(
                        f"Clean schema mismatch: {table_id}"
                    )

            writer.write_table(output_table)

        if writer is None:
            raise RuntimeError(
                f"Unexpected empty daily table: {table_id}"
            )

        writer.close()
        writer = None

        os.replace(temporary, target)

    except Exception:
        if writer is not None:
            writer.close()

        if temporary.exists():
            temporary.unlink()

        raise

    # --------------------------------------------------
    # 6. Verify cleaned output
    # --------------------------------------------------

    cleaned = pq.ParquetFile(target)

    if cleaned.metadata.num_rows != daily_rows:
        raise RuntimeError(
            f"Cleaned row count mismatch: {table_id}"
        )

    required_columns = list(DERIVED_TYPES.keys())

    if not all(
        col in cleaned.schema_arrow.names
        for col in required_columns
    ):
        raise RuntimeError(
            f"Missing cleaned columns: {table_id}"
        )

    raw_total_rows += source.metadata.num_rows
    clean_total_rows += cleaned.metadata.num_rows

    total_metrics.update(daily)

    record = {
        "table_id": table_id,
        "raw_rows": source.metadata.num_rows,
        "cleaned_rows": cleaned.metadata.num_rows,
        "file_size_bytes": target.stat().st_size,
        "sha256": sha256_file(target),
        "status": "PASS"
    }

    clean_manifest.append(record)

    daily_results.append({
        "table_id": table_id,
        **dict(daily)
    })

    print(
        f"[{file_index}/92] PASS {table_id} "
        f"| Rows: {daily_rows:,} "
        f"| Purchases: {daily['purchase_events']:,}"
    )


# --------------------------------------------------
# 7. Global validation
# --------------------------------------------------

print("\n========== STEP 4.9: RAW VS CLEANED ==========")

if raw_total_rows != clean_total_rows:
    raise RuntimeError("Raw vs cleaned total rows mismatch.")

if raw_total_rows != int(
    sum(int(r["expected_rows"]) for r in raw_manifest)
):
    raise RuntimeError("Raw total differs from download manifest.")

clean_files = list(STAGING.glob("events_*.parquet"))

if len(clean_files) != 92:
    raise RuntimeError("Expected 92 cleaned Parquet files.")

print(f"RAW ROWS: {raw_total_rows:,}")
print(f"CLEANED ROWS: {clean_total_rows:,}")
print(f"ROW DIFFERENCE: {raw_total_rows - clean_total_rows}")
print("ROW PRESERVATION: PASS")
print("CLEANED FILES: 92/92")

# --------------------------------------------------
# 8. Quality report
# --------------------------------------------------

print("\n========== STEP 4.10: QUALITY REPORT ==========")

critical_count = 0
warning_count = 0
review_count = 0
info_count = 0

issue_rows = []

for metric, (severity, treatment) in QUALITY_DEFINITIONS.items():

    count = int(total_metrics[metric])

    if count > 0:

        if severity == "CRITICAL":
            critical_count += count
        elif severity == "WARNING":
            warning_count += count
        elif severity == "REVIEW":
            review_count += count
        else:
            info_count += count

        issue_rows.append({
            "issue": metric,
            "count": count,
            "severity": severity,
            "recommended_treatment": treatment
        })

        print(f"{severity}: {metric} = {count:,}")

# Missing value report
missing_fields = {
    "event_date": total_metrics["null_event_date"],
    "event_timestamp": total_metrics["null_event_timestamp"],
    "event_name": total_metrics["null_event_name"],
    "user_pseudo_id": total_metrics["missing_user_pseudo_id"],
    "ga_session_id": total_metrics["missing_session_id"],
    "purchase_transaction_id": total_metrics[
        "missing_purchase_transaction_id"
    ],
    "item_id": total_metrics["missing_item_id"],
    "item_name": total_metrics["missing_item_name"]
}

with open(
    REPORTS / "ga4_missing_values.csv",
    "w",
    newline=""
) as f:

    writer = csv.writer(f)
    writer.writerow(["field", "missing_count"])

    for field, count in missing_fields.items():
        writer.writerow([field, count])

# Quality issue report
with open(
    REPORTS / "ga4_data_quality_issues.csv",
    "w",
    newline=""
) as f:

    fields = [
        "issue",
        "count",
        "severity",
        "recommended_treatment"
    ]

    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(issue_rows)

# Daily quality report
with open(
    REPORTS / "ga4_data_quality_by_day.csv",
    "w",
    newline=""
) as f:

    fields = sorted({
        key
        for record in daily_results
        for key in record
    })

    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(daily_results)

# Cleaned data manifest
with open(
    REPORTS / "ga4_clean_manifest.csv",
    "w",
    newline=""
) as f:

    fields = [
        "table_id",
        "raw_rows",
        "cleaned_rows",
        "file_size_bytes",
        "sha256",
        "status"
    ]

    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(clean_manifest)

# Overall status
if critical_count > 0:
    quality_status = "REVIEW_REQUIRED"
elif warning_count > 0 or review_count > 0:
    quality_status = "PASS_WITH_WARNINGS"
else:
    quality_status = "PASS"

summary = {
    "project": "Google GA4 E-Commerce Analytics",
    "source": "Google BigQuery Public Dataset",
    "analysis_period": "2020-11-01 to 2021-01-31",
    "cleaning_date": datetime.now(
        timezone.utc
    ).isoformat(),
    "raw_files": len(raw_files),
    "cleaned_files": len(clean_files),
    "raw_rows": raw_total_rows,
    "cleaned_rows": clean_total_rows,
    "row_difference": raw_total_rows - clean_total_rows,
    "total_items": total_metrics["total_items"],
    "purchase_events": total_metrics["purchase_events"],
    "refund_events": total_metrics["refund_events"],
    "quality_issues": {
        "critical": critical_count,
        "warning": warning_count,
        "review": review_count,
        "info": info_count
    },
    "metrics": dict(total_metrics),
    "validation": {
        "raw_checksum": "PASS",
        "file_count": "PASS",
        "row_preservation": "PASS",
        "cleaned_schema": "PASS",
        "parquet_readability": "PASS"
    },
    "data_quality_status": quality_status,
    "cleaned_directory": str(STAGING)
}

with open(
    REPORTS / "ga4_data_quality_summary.json",
    "w"
) as f:
    json.dump(summary, f, indent=2, default=str)

# --------------------------------------------------
# 9. Cleaning documentation
# --------------------------------------------------

documentation = f"""# GA4 Data Cleaning & Validation

## Source
Google BigQuery Public Dataset

Dataset:
`bigquery-public-data.ga4_obfuscated_sample_ecommerce`

Period: 2020-11-01 to 2021-01-31

## Cleaning Rules

1. Original raw Parquet files were preserved.
2. Event dates were parsed into DATE fields.
3. Event timestamps were normalized to UTC.
4. Event names and user identifiers were trimmed.
5. GA4 session identifiers were extracted from event_params.
6. Transaction identifiers were extracted from ecommerce
   or event_params.
7. Nested event parameters and item records were preserved.
8. Missing values were measured, not automatically deleted.
9. Negative item values were flagged for review.
10. No arbitrary event deduplication was performed.
11. No missing values were artificially imputed.
12. No source revenue or product prices were overwritten.

## Row Preservation

Raw rows: {raw_total_rows:,}

Cleaned rows: {clean_total_rows:,}

Difference: {raw_total_rows - clean_total_rows:,}

## Quality Status

{quality_status}

Critical issues: {critical_count:,}

Warnings: {warning_count:,}

Review items: {review_count:,}

Informational items: {info_count:,}

## Output

`data/staging/ga4_events_clean/`

## Generated Reports

- ga4_data_quality_summary.json
- ga4_data_quality_by_day.csv
- ga4_data_quality_issues.csv
- ga4_missing_values.csv
- ga4_clean_manifest.csv
"""

(DOCS / "data_cleaning_log.md").write_text(
    documentation
)

# --------------------------------------------------
# 10. Final result
# --------------------------------------------------

print("\n========== STEP 4 FINAL RESULT ==========")
print(f"RAW ROWS: {raw_total_rows:,}")
print(f"CLEANED ROWS: {clean_total_rows:,}")
print(f"FILES: {len(clean_files)}/92")
print(f"CRITICAL ISSUES: {critical_count:,}")
print(f"WARNINGS: {warning_count:,}")
print(f"REVIEW ITEMS: {review_count:,}")
print(f"INFO ITEMS: {info_count:,}")
print(f"DATA QUALITY: {quality_status}")

print("\n========== OUTPUT ==========")
print("data/staging/ga4_events_clean/")
print("reports/ga4_data_quality_summary.json")
print("reports/ga4_data_quality_by_day.csv")
print("reports/ga4_data_quality_issues.csv")
print("reports/ga4_missing_values.csv")
print("reports/ga4_clean_manifest.csv")
print("docs/data_cleaning_log.md")

print("\n========== VALIDATION ==========")
print("RAW CHECKSUM: PASS")
print("ROW PRESERVATION: PASS")
print("SCHEMA: PASS")
print("PARQUET: PASS")
print("STEP 4: COMPLETE")

if critical_count > 0:
    raise SystemExit(
        "CRITICAL DATA QUALITY ISSUES REQUIRE REVIEW."
    )
