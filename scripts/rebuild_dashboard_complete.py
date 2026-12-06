from pathlib import Path
from datetime import datetime, timezone
import duckdb
import json

BASE = Path(__file__).resolve().parents[1]
SOURCE = BASE / "database/ga4_analytics.duckdb"
TARGET = BASE / "data/marts/ga4_dashboard.duckdb"

if not SOURCE.exists():
    raise FileNotFoundError(SOURCE)

print("\n========== REBUILD GA4 DASHBOARD DATABASE ==========")

queries = {

"daily_kpis": """
SELECT
    CAST(event_date AS DATE) AS event_date,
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
    CAST(event_date AS DATE) AS event_date,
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
        MIN(CAST(event_date AS DATE)) AS session_date,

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

    SUM(CASE WHEN start_ts IS NOT NULL
        THEN 1 ELSE 0 END) AS session_starts,

    SUM(CASE WHEN start_ts IS NOT NULL
        AND view_ts >= start_ts
        THEN 1 ELSE 0 END) AS product_views,

    SUM(CASE WHEN start_ts IS NOT NULL
        AND view_ts >= start_ts
        AND cart_ts >= view_ts
        THEN 1 ELSE 0 END) AS add_to_cart,

    SUM(CASE WHEN start_ts IS NOT NULL
        AND view_ts >= start_ts
        AND cart_ts >= view_ts
        AND checkout_ts >= cart_ts
        THEN 1 ELSE 0 END) AS checkouts,

    SUM(CASE WHEN start_ts IS NOT NULL
        AND view_ts >= start_ts
        AND cart_ts >= view_ts
        AND checkout_ts >= cart_ts
        AND purchase_ts >= checkout_ts
        THEN 1 ELSE 0 END) AS purchases

FROM sessions
GROUP BY session_date
""",

"product_daily": """
SELECT
    CAST(event_date AS DATE) AS event_date,
    item_id,
    MAX(item_name) AS item_name,
    MAX(item_brand) AS item_brand,
    MAX(item_category) AS item_category,

    SUM(COALESCE(quantity, 0)) AS purchased_quantity,

    ROUND(SUM(
        COALESCE(
            item_revenue_in_usd,
            price_in_usd * quantity,
            0
        )
    ), 2) AS revenue_usd

FROM analytics.fact_order_items

WHERE item_id IS NOT NULL

GROUP BY event_date, item_id
""",

"acquisition": """
WITH first_touch AS (
    SELECT
        user_pseudo_id,
        CAST(event_date AS DATE) AS first_touch_date,

        COALESCE(first_user_source, '(not set)') AS source,
        COALESCE(first_user_medium, '(not set)') AS medium,
        COALESCE(first_user_campaign, '(not set)') AS campaign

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
        SUM(COALESCE(revenue_usd, 0)) AS revenue_usd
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

    SUM(COALESCE(ut.transaction_count, 0)) AS transactions,

    ROUND(SUM(COALESCE(ut.revenue_usd, 0)), 2) AS revenue_usd

FROM first_touch ft

LEFT JOIN user_transactions ut
    ON ft.user_pseudo_id = ut.user_pseudo_id

GROUP BY
    ft.first_touch_date,
    ft.source,
    ft.medium,
    ft.campaign
""",

"cohort_retention": """
WITH user_cohorts AS (
    SELECT
        user_pseudo_id,
        MIN(CAST(event_date AS DATE)) AS cohort_date
    FROM staging.stg_events
    WHERE user_pseudo_id IS NOT NULL
    GROUP BY user_pseudo_id
),

user_activity AS (
    SELECT DISTINCT
        user_pseudo_id,
        CAST(event_date AS DATE) AS activity_date
    FROM staging.stg_events
    WHERE user_pseudo_id IS NOT NULL
),

cohort_sizes AS (
    SELECT
        cohort_date,
        COUNT(*) AS cohort_users
    FROM user_cohorts
    GROUP BY cohort_date
),

retention AS (
    SELECT
        c.cohort_date,
        DATE_DIFF('day', c.cohort_date, a.activity_date)
            AS day_number,
        COUNT(DISTINCT a.user_pseudo_id) AS retained_users

    FROM user_cohorts c

    JOIN user_activity a
        ON c.user_pseudo_id = a.user_pseudo_id

    WHERE a.activity_date >= c.cohort_date

    GROUP BY c.cohort_date, day_number
)

SELECT
    r.cohort_date,
    r.day_number,
    s.cohort_users,
    r.retained_users,

    ROUND(
        100.0 * r.retained_users / NULLIF(s.cohort_users, 0),
        2
    ) AS retention_pct

FROM retention r

JOIN cohort_sizes s
    ON r.cohort_date = s.cohort_date

ORDER BY r.cohort_date, r.day_number
""",

"device_daily": """
WITH session_attributes AS (
    SELECT
        user_pseudo_id,
        ga_session_id,

        MIN(CAST(event_date AS DATE)) AS session_date,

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

FROM session_attributes

GROUP BY session_date, device_category
""",

"country_daily": """
WITH session_attributes AS (
    SELECT
        user_pseudo_id,
        ga_session_id,

        MIN(CAST(event_date AS DATE)) AS session_date,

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

FROM session_attributes

GROUP BY session_date, country
""",

"hourly_daily": """
SELECT
    CAST(event_date AS DATE) AS event_date,
    EXTRACT(HOUR FROM event_timestamp_utc)::INTEGER AS utc_hour,
    COUNT(*) AS event_count,
    COUNT(DISTINCT user_pseudo_id) AS users

FROM staging.stg_events

WHERE event_timestamp_utc IS NOT NULL

GROUP BY event_date, utc_hour
""",

"transaction_records": """
SELECT
    transaction_id,
    CAST(transaction_date AS DATE) AS transaction_date,
    user_pseudo_id,
    ga_session_id,
    revenue_usd,
    purchase_event_count

FROM analytics.fact_transactions
"""
}

# Read source before opening target
src = duckdb.connect(str(SOURCE), read_only=True)

dataframes = {}

try:
    for index, (name, query) in enumerate(queries.items(), 1):
        print(f"[{index}/{len(queries)}] Extracting {name}")
        dataframes[name] = src.execute(query).fetchdf()
        print(f"    Rows: {len(dataframes[name]):,}")

    source_events = src.execute("""
        SELECT COUNT(*) FROM staging.stg_events
    """).fetchone()[0]

finally:
    src.close()

# Rebuild dashboard database
TARGET.parent.mkdir(parents=True, exist_ok=True)

con = duckdb.connect(str(TARGET))

try:
    for name, df in dataframes.items():
        con.register("_dashboard_df", df)

        con.execute(f"""
            CREATE OR REPLACE TABLE {name} AS
            SELECT * FROM _dashboard_df
        """)

        con.unregister("_dashboard_df")

    metadata = [{
        "project": "Google GA4 E-Commerce Analytics",
        "dataset": "bigquery-public-data.ga4_obfuscated_sample_ecommerce",
        "start_date": "2020-11-01",
        "end_date": "2021-01-31",
        "generated_at": datetime.now(timezone.utc).isoformat()
    }]

    con.register("_metadata", metadata)

    con.execute("""
        CREATE OR REPLACE TABLE dashboard_metadata AS
        SELECT * FROM _metadata
    """)

    con.unregister("_metadata")

    dashboard_events = con.execute("""
        SELECT SUM(event_count) FROM daily_kpis
    """).fetchone()[0]

    daily_count = con.execute("""
        SELECT COUNT(*) FROM daily_kpis
    """).fetchone()[0]

    if dashboard_events != source_events:
        raise RuntimeError("Event reconciliation failed.")

    if daily_count != 92:
        raise RuntimeError(
            f"Expected 92 daily records, found {daily_count}"
        )

    tables = con.execute("""
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = 'main'
        ORDER BY table_name
    """).fetchall()

    print("\n========== DATABASE VALIDATION ==========")

    for (name,) in tables:
        count = con.execute(
            f"SELECT COUNT(*) FROM main.{name}"
        ).fetchone()[0]

        print(f"{name}: {count:,}")

    expected = set(queries) | {"dashboard_metadata"}
    actual = {row[0] for row in tables}

    if not expected.issubset(actual):
        raise RuntimeError("Missing dashboard tables.")

    print("\nEVENT RECONCILIATION: PASS")
    print("92 DAILY RECORDS: PASS")
    print("ALL DASHBOARD TABLES: PASS")

finally:
    con.close()

report = {
    "source_events": int(source_events),
    "dashboard_events": int(dashboard_events),
    "daily_records": int(daily_count),
    "tables": len(tables),
    "status": "PASS"
}

(BASE / "reports/streamlit_data_validation.json").write_text(
    json.dumps(report, indent=2)
)

print("\nDASHBOARD DATABASE REBUILD: COMPLETE")
