from pathlib import Path
from datetime import datetime, timezone
import duckdb
import pandas as pd
import json

BASE = Path(__file__).resolve().parents[1]

SOURCE_DB = BASE / "database/ga4_analytics.duckdb"
OUTPUT_DB = BASE / "data/marts/ga4_dashboard.duckdb"

PY_APP = BASE / "streamlit_app/app.py"
PYTHON_VERSION = BASE / ".python-version"
REQUIREMENTS = BASE / "requirements.txt"

if not SOURCE_DB.exists():
    raise FileNotFoundError("Source warehouse not found.")

if not (BASE / "reports/python_analysis/cohort_retention.csv").exists():
    raise FileNotFoundError("Cohort report not found.")

OUTPUT_DB.parent.mkdir(parents=True, exist_ok=True)

print("\n========== STEP 10.1: DATA PREPARATION ==========")

source = duckdb.connect(str(SOURCE_DB), read_only=True)

if OUTPUT_DB.exists():
    OUTPUT_DB.unlink()

target = duckdb.connect(str(OUTPUT_DB))

queries = {

"daily_kpis": """
SELECT
    event_date,
    COUNT(*) AS event_count,
    COUNT(DISTINCT user_pseudo_id) AS daily_active_users,

    COUNT(DISTINCT CASE
        WHEN user_pseudo_id IS NOT NULL
         AND ga_session_id IS NOT NULL
        THEN user_pseudo_id || '|' ||
             CAST(ga_session_id AS VARCHAR)
    END) AS sessions,

    COUNT(DISTINCT CASE
        WHEN event_name = 'purchase'
        THEN transaction_id
    END) AS transactions,

    ROUND(SUM(CASE
        WHEN event_name = 'purchase'
        THEN COALESCE(purchase_revenue_usd, event_value_in_usd, 0)
        ELSE 0
    END), 2) AS revenue_usd

FROM staging.stg_events
GROUP BY event_date
""",

"event_daily": """
SELECT
    event_date,
    event_name,
    COUNT(*) AS event_count,
    COUNT(DISTINCT user_pseudo_id) AS users

FROM staging.stg_events
GROUP BY event_date, event_name
""",

"funnel_daily": """
WITH sessions AS (
    SELECT
        user_pseudo_id,
        ga_session_id,
        MIN(event_date) AS session_date,

        MIN(CASE WHEN event_name = 'session_start'
            THEN event_timestamp_utc END) AS start_ts,

        MIN(CASE WHEN event_name = 'view_item'
            THEN event_timestamp_utc END) AS view_ts,

        MIN(CASE WHEN event_name = 'add_to_cart'
            THEN event_timestamp_utc END) AS cart_ts,

        MIN(CASE WHEN event_name = 'begin_checkout'
            THEN event_timestamp_utc END) AS checkout_ts,

        MIN(CASE WHEN event_name = 'purchase'
            THEN event_timestamp_utc END) AS purchase_ts

    FROM staging.stg_events

    WHERE user_pseudo_id IS NOT NULL
      AND ga_session_id IS NOT NULL

    GROUP BY user_pseudo_id, ga_session_id
)

SELECT
    session_date,

    SUM(CASE
        WHEN start_ts IS NOT NULL THEN 1 ELSE 0
    END) AS session_starts,

    SUM(CASE
        WHEN start_ts IS NOT NULL
         AND view_ts >= start_ts THEN 1 ELSE 0
    END) AS product_views,

    SUM(CASE
        WHEN start_ts IS NOT NULL
         AND view_ts >= start_ts
         AND cart_ts >= view_ts THEN 1 ELSE 0
    END) AS add_to_cart,

    SUM(CASE
        WHEN start_ts IS NOT NULL
         AND view_ts >= start_ts
         AND cart_ts >= view_ts
         AND checkout_ts >= cart_ts THEN 1 ELSE 0
    END) AS checkouts,

    SUM(CASE
        WHEN start_ts IS NOT NULL
         AND view_ts >= start_ts
         AND cart_ts >= view_ts
         AND checkout_ts >= cart_ts
         AND purchase_ts >= checkout_ts THEN 1 ELSE 0
    END) AS purchases

FROM sessions
GROUP BY session_date
""",

"product_daily": """
SELECT
    event_date,
    item_id,
    MAX(item_name) AS item_name,
    MAX(item_brand) AS item_brand,
    MAX(item_category) AS item_category,

    SUM(CASE WHEN event_name = 'view_item'
        THEN 1 ELSE 0 END) AS view_events,

    SUM(CASE WHEN event_name = 'add_to_cart'
        THEN 1 ELSE 0 END) AS cart_events,

    SUM(CASE WHEN event_name = 'purchase'
        THEN COALESCE(quantity, 0) ELSE 0 END) AS purchased_quantity,

    ROUND(SUM(CASE
        WHEN event_name = 'purchase'
        THEN COALESCE(
            item_revenue_in_usd,
            price_in_usd * quantity,
            0
        )
        ELSE 0
    END), 2) AS revenue_usd

FROM staging.stg_items

WHERE item_id IS NOT NULL

GROUP BY event_date, item_id
""",

"acquisition": """
WITH first_touch AS (
    SELECT
        user_pseudo_id,
        event_date AS first_touch_date,

        COALESCE(first_user_source, '(not set)')
            AS source,

        COALESCE(first_user_medium, '(not set)')
            AS medium,

        COALESCE(first_user_campaign, '(not set)')
            AS campaign

    FROM staging.stg_events

    WHERE user_pseudo_id IS NOT NULL

    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY user_pseudo_id
        ORDER BY event_timestamp_utc
    ) = 1
),

user_transactions AS (
    SELECT
        user_pseudo_id,
        COUNT(*) AS transaction_count,
        SUM(revenue_usd) AS revenue_usd

    FROM analytics.fact_transactions

    WHERE user_pseudo_id IS NOT NULL

    GROUP BY user_pseudo_id
)

SELECT
    ft.first_touch_date,
    ft.source,
    ft.medium,
    ft.campaign,

    COUNT(*) AS users,

    SUM(CASE
        WHEN COALESCE(ut.transaction_count, 0) > 0
        THEN 1 ELSE 0
    END) AS purchasing_users,

    SUM(COALESCE(ut.transaction_count, 0))
        AS transactions,

    ROUND(SUM(COALESCE(ut.revenue_usd, 0)), 2)
        AS revenue_usd

FROM first_touch ft

LEFT JOIN user_transactions ut
    ON ft.user_pseudo_id = ut.user_pseudo_id

GROUP BY
    ft.first_touch_date,
    ft.source,
    ft.medium,
    ft.campaign
""",

"device_daily": """
WITH sessions AS (
    SELECT
        user_pseudo_id,
        ga_session_id,
        MIN(event_date) AS session_date,

        COALESCE(MAX(device_category), '(not set)')
            AS device_category,

        MAX(CASE WHEN event_name = 'purchase'
            THEN 1 ELSE 0 END) AS purchased,

        SUM(CASE WHEN event_name = 'purchase'
            THEN COALESCE(purchase_revenue_usd, event_value_in_usd, 0)
            ELSE 0 END) AS revenue_usd

    FROM staging.stg_events

    WHERE user_pseudo_id IS NOT NULL
      AND ga_session_id IS NOT NULL

    GROUP BY user_pseudo_id, ga_session_id
)

SELECT
    session_date,
    device_category,
    COUNT(*) AS sessions,
    COUNT(DISTINCT user_pseudo_id) AS users,
    SUM(purchased) AS purchasing_sessions,
    ROUND(SUM(revenue_usd), 2) AS revenue_usd

FROM sessions

GROUP BY session_date, device_category
""",

"country_daily": """
WITH sessions AS (
    SELECT
        user_pseudo_id,
        ga_session_id,
        MIN(event_date) AS session_date,

        COALESCE(MAX(country), '(not set)') AS country,

        MAX(CASE WHEN event_name = 'purchase'
            THEN 1 ELSE 0 END) AS purchased,

        SUM(CASE WHEN event_name = 'purchase'
            THEN COALESCE(purchase_revenue_usd, event_value_in_usd, 0)
            ELSE 0 END) AS revenue_usd

    FROM staging.stg_events

    WHERE user_pseudo_id IS NOT NULL
      AND ga_session_id IS NOT NULL

    GROUP BY user_pseudo_id, ga_session_id
)

SELECT
    session_date,
    country,
    COUNT(*) AS sessions,
    COUNT(DISTINCT user_pseudo_id) AS users,
    SUM(purchased) AS purchasing_sessions,
    ROUND(SUM(revenue_usd), 2) AS revenue_usd

FROM sessions

GROUP BY session_date, country
""",

"hourly_daily": """
SELECT
    event_date,
    EXTRACT(HOUR FROM event_timestamp_utc)::INTEGER AS utc_hour,
    COUNT(*) AS event_count,
    COUNT(DISTINCT user_pseudo_id) AS users

FROM staging.stg_events

WHERE event_timestamp_utc IS NOT NULL

GROUP BY event_date, utc_hour
""",

"landing_pages": """
SELECT
    event_date,
    string_value AS page_location,

    COUNT(*) AS page_views,

    COUNT(DISTINCT CASE
        WHEN user_pseudo_id IS NOT NULL
         AND ga_session_id IS NOT NULL
        THEN user_pseudo_id || '|' ||
             CAST(ga_session_id AS VARCHAR)
    END) AS sessions

FROM staging.stg_event_params

WHERE event_name = 'page_view'
  AND parameter_key = 'page_location'
  AND string_value IS NOT NULL

GROUP BY event_date, string_value
""",

"transaction_records": """
SELECT
    transaction_id,
    transaction_date,
    user_pseudo_id,
    ga_session_id,
    revenue_usd

FROM analytics.fact_transactions
"""
}

print("\n========== STEP 10.2: BUILD DASHBOARD DATABASE ==========")

for index, (name, sql) in enumerate(queries.items(), 1):

    print(f"[{index}/{len(queries)}] Building {name}")

    df = source.execute(sql).fetchdf()

    target.register("_dashboard_df", df)

    target.execute(
        f"CREATE TABLE {name} AS SELECT * FROM _dashboard_df"
    )

    target.unregister("_dashboard_df")

    count = target.execute(
        f"SELECT COUNT(*) FROM {name}"
    ).fetchone()[0]

    print(f"    Rows: {count:,}")

# Import verified cohort results
cohort_path = BASE / "reports/python_analysis/cohort_retention.csv"
cohort_df = pd.read_csv(cohort_path)
cohort_df["cohort_date"] = pd.to_datetime(
    cohort_df["cohort_date"]
).dt.date

target.register("_cohort_df", cohort_df)

target.execute("""
CREATE TABLE cohort_retention AS
SELECT * FROM _cohort_df
""")

target.unregister("_cohort_df")

# Metadata
metadata = pd.DataFrame([{
    "project": "Google GA4 E-Commerce Analytics",
    "source": "Google BigQuery Public Dataset",
    "dataset": "bigquery-public-data.ga4_obfuscated_sample_ecommerce",
    "start_date": "2020-11-01",
    "end_date": "2021-01-31",
    "generated_at": datetime.now(timezone.utc).isoformat()
}])

target.register("_metadata", metadata)

target.execute("""
CREATE TABLE dashboard_metadata AS
SELECT * FROM _metadata
""")

target.unregister("_metadata")

# --------------------------------------------------
# VALIDATION
# --------------------------------------------------

print("\n========== STEP 10.3: DATA VALIDATION ==========")

expected_tables = list(queries) + [
    "cohort_retention",
    "dashboard_metadata"
]

available_tables = {
    row[0]
    for row in target.execute("""
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'main'
    """).fetchall()
}

missing = set(expected_tables) - available_tables

if missing:
    raise RuntimeError(f"Missing dashboard tables: {missing}")

source_count = source.execute("""
    SELECT COUNT(*) FROM staging.stg_events
""").fetchone()[0]

dashboard_count = target.execute("""
    SELECT SUM(event_count) FROM daily_kpis
""").fetchone()[0]

if source_count != dashboard_count:
    raise RuntimeError("Dashboard event reconciliation failed.")

daily_count = target.execute("""
    SELECT COUNT(*) FROM daily_kpis
""").fetchone()[0]

if daily_count != 92:
    raise RuntimeError("Expected 92 daily records.")

for table in expected_tables:
    count = target.execute(
        f"SELECT COUNT(*) FROM {table}"
    ).fetchone()[0]
    print(f"{table}: {count:,}")

target.close()
source.close()

# --------------------------------------------------
# REQUIREMENTS
# --------------------------------------------------

print("\n========== STEP 10.4: DEPLOYMENT ENVIRONMENT ==========")

requirements = [
    "streamlit>=1.40,<2",
    "duckdb>=1.1,<2",
    "pandas>=2.2,<3",
    "numpy>=1.26,<3",
    "plotly>=5.24,<7"
]

existing = (
    REQUIREMENTS.read_text().splitlines()
    if REQUIREMENTS.exists()
    else []
)

existing_names = {
    line.split(">=")[0].split("==")[0].split("<")[0].strip().lower()
    for line in existing
    if line.strip() and not line.startswith("#")
}

with open(REQUIREMENTS, "a") as f:
    for requirement in requirements:
        name = requirement.split(">=")[0].lower()
        if name not in existing_names:
            f.write(requirement + "\n")

PYTHON_VERSION.write_text("3.12\n")

# Sidebar links configuration
links_path = BASE / "config/app_links.json"

links_path.parent.mkdir(parents=True, exist_ok=True)

if not links_path.exists():
    links_path.write_text(json.dumps({
        "github_url": "",
        "tableau_url": ""
    }, indent=2))

# Streamlit theme
theme_dir = BASE / ".streamlit"
theme_dir.mkdir(exist_ok=True)

(theme_dir / "config.toml").write_text("""
[theme]
base = "light"
primaryColor = "#2878B5"
backgroundColor = "#FFFFFF"
secondaryBackgroundColor = "#F1F5F9"
textColor = "#243247"
font = "sans serif"

[server]
headless = true
enableCORS = false
""")

# --------------------------------------------------
# FINAL REPORT
# --------------------------------------------------

file_size = OUTPUT_DB.stat().st_size

summary = {
    "dashboard_database": str(OUTPUT_DB),
    "database_size_bytes": file_size,
    "database_size_mb": round(file_size / 1024**2, 2),
    "source_events": int(source_count),
    "dashboard_events": int(dashboard_count),
    "daily_records": daily_count,
    "table_count": len(expected_tables),
    "validation": "PASS"
}

(BASE / "reports/streamlit_data_validation.json").write_text(
    json.dumps(summary, indent=2)
)

print("\n========== STEP 10 DATA BUILD COMPLETE ==========")
print(f"DATABASE: {OUTPUT_DB}")
print(f"DATABASE SIZE: {file_size / 1024**2:.2f} MB")
print(f"TABLES: {len(expected_tables)}")
print(f"EVENTS: {dashboard_count:,}")
print("ROW RECONCILIATION: PASS")
print("DATA VALIDATION: PASS")
