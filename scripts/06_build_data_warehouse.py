from pathlib import Path
import subprocess
import sys
import shutil
import json
import csv
import duckdb
from datetime import datetime, timezone

BASE = Path(__file__).resolve().parents[1]
CLEAN = BASE / "data/staging/ga4_events_clean"
DBT = BASE / "dbt_project"
DB_PATH = BASE / "database/ga4_analytics.duckdb"
MANIFEST = BASE / "data/raw/ga4_download_manifest.csv"

DB_PATH.parent.mkdir(parents=True, exist_ok=True)

print("\n========== STEP 5.1: ENVIRONMENT ==========")

if sys.prefix == sys.base_prefix:
    raise RuntimeError("Activate .venv first.")

if not shutil.which("dbt"):
    raise RuntimeError("dbt executable not found.")

files = sorted(CLEAN.glob("events_*.parquet"))

if len(files) != 92:
    raise RuntimeError(f"Expected 92 cleaned files, found {len(files)}.")

with open(MANIFEST, newline="") as f:
    manifest = list(csv.DictReader(f))

expected_rows = sum(int(r["expected_rows"]) for r in manifest)

print("DUCKDB: READY")
print("DBT: READY")
print(f"CLEANED PARQUET FILES: {len(files)}")

print("\n========== STEP 5.2-5.3: RAW WAREHOUSE ==========")

con = duckdb.connect(str(DB_PATH))
con.execute("CREATE SCHEMA IF NOT EXISTS raw")

parquet_glob = str(CLEAN / "*.parquet").replace("'", "''")

con.execute(f"""
    CREATE OR REPLACE VIEW raw.cleaned_ga4_events AS
    SELECT *
    FROM read_parquet(
        '{parquet_glob}',
        union_by_name = true
    )
""")

source_rows = con.execute("""
    SELECT COUNT(*)
    FROM raw.cleaned_ga4_events
""").fetchone()[0]

if source_rows != expected_rows:
    raise RuntimeError(
        f"Warehouse source mismatch: {source_rows} != {expected_rows}"
    )

print("RAW SCHEMA: CREATED")
print(f"SOURCE ROWS: {source_rows:,}")
print("PARQUET CONNECTION: PASS")

con.close()

# --------------------------------------------------
# DBT PROJECT CONFIGURATION
# --------------------------------------------------

print("\n========== STEP 5.4: DBT PROJECT ==========")

(DBT / "models/staging").mkdir(parents=True, exist_ok=True)
(DBT / "models/marts").mkdir(parents=True, exist_ok=True)
(DBT / "macros").mkdir(parents=True, exist_ok=True)

def write_file(relative_path, content):
    path = DBT / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.strip() + "\n")

write_file("dbt_project.yml", """
name: google_ga4_analytics
version: '1.0.0'
config-version: 2
profile: google_ga4_analytics

model-paths: ["models"]
macro-paths: ["macros"]
target-path: "target"
clean-targets:
  - "target"
  - "dbt_packages"

models:
  google_ga4_analytics:
    staging:
      +schema: staging
      +materialized: view
      stg_events:
        +materialized: table
    marts:
      +schema: analytics
      +materialized: table
""")

write_file("profiles.yml", f"""
google_ga4_analytics:
  target: dev
  outputs:
    dev:
      type: duckdb
      path: "{DB_PATH}"
      schema: main
      threads: 4
""")

write_file("models/staging/sources.yml", """
version: 2

sources:
  - name: ga4
    schema: raw
    tables:
      - name: cleaned_ga4_events
""")

write_file("macros/generate_schema_name.sql", """
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim }}
    {%- endif -%}
{%- endmacro %}
""")

# --------------------------------------------------
# STAGING MODELS
# --------------------------------------------------

print("\n========== STEP 5.5-5.6: STAGING MODELS ==========")

write_file("models/staging/stg_events.sql", """
SELECT
    event_date_clean AS event_date,
    event_timestamp_utc,
    event_name_clean AS event_name,
    user_pseudo_id_clean AS user_pseudo_id,
    user_id,
    ga_session_id,
    ga_session_number,
    transaction_id_clean AS transaction_id,
    platform,
    device.category AS device_category,
    device.operating_system AS operating_system,
    geo.country AS country,
    traffic_source.source AS first_user_source,
    traffic_source.medium AS first_user_medium,
    traffic_source.name AS first_user_campaign,
    event_value_in_usd,
    ecommerce.purchase_revenue_in_usd AS purchase_revenue_usd,
    ecommerce.total_item_quantity AS total_item_quantity,
    ecommerce.unique_items AS unique_items,
    event_params_count,
    user_properties_count,
    items_count,
    is_purchase_event,
    is_refund_event

FROM {{ source('ga4', 'cleaned_ga4_events') }}
""")

write_file("models/staging/stg_event_params.sql", """
SELECT
    r.event_date_clean AS event_date,
    r.event_timestamp_utc,
    r.event_name_clean AS event_name,
    r.user_pseudo_id_clean AS user_pseudo_id,
    r.ga_session_id,
    ep.key AS parameter_key,
    ep.value.string_value AS string_value,
    ep.value.int_value AS int_value,
    ep.value.double_value AS double_value,
    ep.value.float_value AS float_value

FROM {{ source('ga4', 'cleaned_ga4_events') }} AS r
CROSS JOIN UNNEST(r.event_params) AS u(ep)
""")

write_file("models/staging/stg_items.sql", """
SELECT
    r.event_date_clean AS event_date,
    r.event_timestamp_utc,
    r.event_name_clean AS event_name,
    r.user_pseudo_id_clean AS user_pseudo_id,
    r.ga_session_id,
    item.item_id,
    item.item_name,
    item.item_brand,
    item.item_variant,
    item.item_category,
    item.item_category2,
    item.price,
    item.price_in_usd,
    item.quantity,
    item.item_revenue,
    item.item_revenue_in_usd

FROM {{ source('ga4', 'cleaned_ga4_events') }} AS r
CROSS JOIN UNNEST(r.items) AS u(item)
""")

# --------------------------------------------------
# FACT TABLES
# --------------------------------------------------

print("\n========== STEP 5.7: FACT TABLES ==========")

write_file("models/marts/fact_events.sql", """
{{ config(materialized='view') }}

SELECT *
FROM {{ ref('stg_events') }}
""")

write_file("models/marts/fact_sessions.sql", """
SELECT
    md5(
        user_pseudo_id || '|' ||
        CAST(ga_session_id AS VARCHAR)
    ) AS session_key,

    user_pseudo_id,
    ga_session_id,

    MIN(event_date) AS session_date,
    MIN(event_timestamp_utc) AS session_start,
    MAX(event_timestamp_utc) AS session_end,

    COUNT(*) AS event_count,

    SUM(CASE WHEN event_name = 'view_item'
        THEN 1 ELSE 0 END) AS product_view_events,

    SUM(CASE WHEN event_name = 'add_to_cart'
        THEN 1 ELSE 0 END) AS add_to_cart_events,

    SUM(CASE WHEN event_name = 'begin_checkout'
        THEN 1 ELSE 0 END) AS checkout_events,

    SUM(CASE WHEN event_name = 'purchase'
        THEN 1 ELSE 0 END) AS purchase_events,

    SUM(CASE WHEN event_name = 'purchase'
        THEN COALESCE(purchase_revenue_usd, event_value_in_usd, 0)
        ELSE 0 END) AS revenue_usd

FROM {{ ref('stg_events') }}

WHERE user_pseudo_id IS NOT NULL
  AND ga_session_id IS NOT NULL

GROUP BY user_pseudo_id, ga_session_id
""")

write_file("models/marts/fact_transactions.sql", """
SELECT
    transaction_id,
    MIN(event_date) AS transaction_date,
    MIN(user_pseudo_id) AS user_pseudo_id,
    MIN(ga_session_id) AS ga_session_id,
    MAX(purchase_revenue_usd) AS revenue_usd,
    COUNT(*) AS purchase_event_count

FROM {{ ref('stg_events') }}

WHERE event_name = 'purchase'
  AND transaction_id IS NOT NULL

GROUP BY transaction_id
""")

write_file("models/marts/fact_order_items.sql", """
SELECT
    event_date,
    event_timestamp_utc,
    user_pseudo_id,
    ga_session_id,
    item_id,
    item_name,
    item_brand,
    item_category,
    quantity,
    price,
    price_in_usd,
    item_revenue,
    item_revenue_in_usd

FROM {{ ref('stg_items') }}

WHERE event_name = 'purchase'
""")

# --------------------------------------------------
# DIMENSION TABLES
# --------------------------------------------------

print("\n========== STEP 5.8-5.9: DIMENSIONS ==========")

write_file("models/marts/dim_users.sql", """
SELECT
    user_pseudo_id,
    MIN(event_date) AS first_seen_date,
    MAX(event_date) AS last_seen_date,
    COUNT(*) AS event_count,
    COUNT(DISTINCT ga_session_id) AS session_count,

    SUM(CASE WHEN event_name = 'purchase'
        THEN 1 ELSE 0 END) AS purchase_event_count,

    SUM(CASE WHEN event_name = 'purchase'
        THEN COALESCE(purchase_revenue_usd, event_value_in_usd, 0)
        ELSE 0 END) AS purchase_revenue_usd

FROM {{ ref('stg_events') }}

WHERE user_pseudo_id IS NOT NULL

GROUP BY user_pseudo_id
""")

write_file("models/marts/dim_products.sql", """
SELECT
    item_id,
    MAX(item_name) AS item_name,
    MAX(item_brand) AS item_brand,
    MAX(item_category) AS item_category,

    COUNT(*) AS item_event_count,

    SUM(CASE WHEN event_name = 'view_item'
        THEN 1 ELSE 0 END) AS view_events,

    SUM(CASE WHEN event_name = 'add_to_cart'
        THEN 1 ELSE 0 END) AS cart_events,

    SUM(CASE WHEN event_name = 'purchase'
        THEN COALESCE(quantity, 0) ELSE 0 END) AS purchased_quantity,

    SUM(CASE WHEN event_name = 'purchase'
        THEN COALESCE(item_revenue_in_usd, price_in_usd * quantity, 0)
        ELSE 0 END) AS purchase_revenue_usd

FROM {{ ref('stg_items') }}

WHERE item_id IS NOT NULL

GROUP BY item_id
""")

write_file("models/marts/dim_date.sql", """
SELECT
    CAST(d AS DATE) AS date_day,
    EXTRACT(YEAR FROM d)::INTEGER AS year,
    EXTRACT(QUARTER FROM d)::INTEGER AS quarter,
    EXTRACT(MONTH FROM d)::INTEGER AS month,
    EXTRACT(DAY FROM d)::INTEGER AS day,
    EXTRACT(DOW FROM d)::INTEGER AS day_of_week,
    STRFTIME(d, '%A') AS day_name,
    STRFTIME(d, '%B') AS month_name

FROM generate_series(
    DATE '2020-11-01',
    DATE '2021-01-31',
    INTERVAL 1 DAY
) AS t(d)
""")

write_file("models/marts/dim_traffic_source.sql", """
SELECT
    md5(
        COALESCE(first_user_source, '(not set)') || '|' ||
        COALESCE(first_user_medium, '(not set)') || '|' ||
        COALESCE(first_user_campaign, '(not set)')
    ) AS traffic_source_key,

    first_user_source,
    first_user_medium,
    first_user_campaign,

    COUNT(*) AS event_count,
    COUNT(DISTINCT user_pseudo_id) AS users

FROM {{ ref('stg_events') }}

GROUP BY
    first_user_source,
    first_user_medium,
    first_user_campaign
""")

# --------------------------------------------------
# DBT TESTS
# --------------------------------------------------

print("\n========== STEP 5.10: DBT TEST CONFIGURATION ==========")

write_file("models/schema.yml", """
version: 2

models:
  - name: stg_events
    columns:
      - name: event_date
        data_tests:
          - not_null
      - name: event_name
        data_tests:
          - not_null

  - name: fact_sessions
    columns:
      - name: session_key
        data_tests:
          - not_null
          - unique

  - name: fact_transactions
    columns:
      - name: transaction_id
        data_tests:
          - not_null
          - unique

  - name: dim_users
    columns:
      - name: user_pseudo_id
        data_tests:
          - not_null
          - unique

  - name: dim_products
    columns:
      - name: item_id
        data_tests:
          - not_null
          - unique

  - name: dim_date
    columns:
      - name: date_day
        data_tests:
          - not_null
          - unique

  - name: dim_traffic_source
    columns:
      - name: traffic_source_key
        data_tests:
          - not_null
          - unique
""")

# --------------------------------------------------
# DBT EXECUTION
# --------------------------------------------------

print("\n========== DBT DEBUG ==========")

dbt = shutil.which("dbt")

subprocess.run(
    [
        dbt,
        "debug",
        "--project-dir", str(DBT),
        "--profiles-dir", str(DBT)
    ],
    check=True,
    cwd=str(BASE)
)

print("\n========== DBT BUILD ==========")

subprocess.run(
    [
        dbt,
        "build",
        "--project-dir", str(DBT),
        "--profiles-dir", str(DBT)
    ],
    check=True,
    cwd=str(BASE)
)

# --------------------------------------------------
# WAREHOUSE VALIDATION
# --------------------------------------------------

print("\n========== STEP 5.11: WAREHOUSE VALIDATION ==========")

con = duckdb.connect(str(DB_PATH), read_only=True)

required = [
    ("raw", "cleaned_ga4_events"),
    ("staging", "stg_events"),
    ("staging", "stg_event_params"),
    ("staging", "stg_items"),
    ("analytics", "fact_events"),
    ("analytics", "fact_sessions"),
    ("analytics", "fact_transactions"),
    ("analytics", "fact_order_items"),
    ("analytics", "dim_users"),
    ("analytics", "dim_products"),
    ("analytics", "dim_date"),
    ("analytics", "dim_traffic_source")
]

available = {
    (row[0], row[1])
    for row in con.execute("""
        SELECT table_schema, table_name
        FROM information_schema.tables
    """).fetchall()
}

missing = set(required) - available

if missing:
    raise RuntimeError(f"Missing warehouse models: {missing}")

counts = {}

for schema, table in required:
    count = con.execute(
        f"SELECT COUNT(*) FROM {schema}.{table}"
    ).fetchone()[0]

    counts[f"{schema}.{table}"] = count
    print(f"{schema}.{table}: {count:,}")

if counts["staging.stg_events"] != source_rows:
    raise RuntimeError("Staging event count mismatch.")

if counts["analytics.fact_events"] != source_rows:
    raise RuntimeError("Fact event count mismatch.")

if counts["analytics.dim_date"] != 92:
    raise RuntimeError("Date dimension must contain 92 dates.")

if counts["analytics.fact_sessions"] == 0:
    raise RuntimeError("No sessions found.")

if counts["analytics.dim_users"] == 0:
    raise RuntimeError("No users found.")

con.close()

# --------------------------------------------------
# DOCUMENTATION
# --------------------------------------------------

print("\n========== STEP 5.12: DOCUMENTATION ==========")

summary = {
    "project": "Google GA4 E-Commerce Analytics",
    "warehouse": str(DB_PATH),
    "source": "Google BigQuery Public Dataset",
    "source_rows": source_rows,
    "source_files": len(files),
    "dbt_version": subprocess.run(
        [dbt, "--version"],
        capture_output=True,
        text=True
    ).stdout.splitlines()[:4],
    "models": counts,
    "validation": "PASS",
    "built_at": datetime.now(timezone.utc).isoformat()
}

report = BASE / "reports/warehouse_validation.json"

with open(report, "w") as f:
    json.dump(summary, f, indent=2, default=str)

documentation = f"""# GA4 Data Warehouse

## Architecture

- Database: DuckDB
- Transformation: dbt-duckdb
- Source: Google GA4 Public E-Commerce Dataset
- Source format: Parquet
- Source rows: {source_rows:,}

## Layers

### Raw
- cleaned_ga4_events

### Staging
- stg_events
- stg_event_params
- stg_items

### Analytics / Fact Tables
- fact_events
- fact_sessions
- fact_transactions
- fact_order_items

### Analytics / Dimension Tables
- dim_users
- dim_products
- dim_date
- dim_traffic_source

## Modeling Notes

- Event-level data is retained.
- Nested event parameters and item records are unnested.
- Sessions are identified using user_pseudo_id and ga_session_id.
- Transactions are grouped by transaction_id.
- User identifiers remain pseudonymous.
- Traffic source fields represent GA4 first-user acquisition
  information, not session-level attribution.
- Raw Parquet files remain unchanged.

## Validation

- Source row count: {source_rows:,}
- Staging event row count: {counts["staging.stg_events"]:,}
- Fact event row count: {counts["analytics.fact_events"]:,}
- Date dimension rows: {counts["analytics.dim_date"]:,}
- Required models: {len(required)}
- Validation: PASS
"""

(BASE / "docs/data_warehouse_design.md").write_text(
    documentation
)

# --------------------------------------------------
# FINAL
# --------------------------------------------------

print("\n========== STEP 5 COMPLETE ==========")
print(f"DATABASE: {DB_PATH}")
print(f"SOURCE ROWS: {source_rows:,}")
print(f"MODELS VALIDATED: {len(required)}")
print("DBT BUILD: PASS")
print("WAREHOUSE VALIDATION: PASS")
print("DOCUMENTATION: GENERATED")
