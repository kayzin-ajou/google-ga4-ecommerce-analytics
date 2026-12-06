from pathlib import Path
from datetime import datetime, timezone
import duckdb
import pandas as pd
import json
import csv

BASE = Path(__file__).resolve().parents[1]
DB = BASE / "database/ga4_analytics.duckdb"
SQL_DIR = BASE / "sql/duckdb/analysis"
OUT = BASE / "reports/sql_analysis"

SQL_DIR.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)

if not DB.exists():
    raise FileNotFoundError("DuckDB warehouse not found.")

queries = {

"01_executive_kpis": """
SELECT
    event_date,
    COUNT(*) AS event_count,
    COUNT(DISTINCT user_pseudo_id) AS active_users,

    COUNT(DISTINCT CASE
        WHEN user_pseudo_id IS NOT NULL
         AND ga_session_id IS NOT NULL
        THEN user_pseudo_id || '|' || CAST(ga_session_id AS VARCHAR)
    END) AS sessions,

    COUNT(DISTINCT CASE
        WHEN event_name = 'purchase'
        THEN transaction_id
    END) AS transactions,

    SUM(CASE
        WHEN event_name = 'purchase'
        THEN COALESCE(purchase_revenue_usd, event_value_in_usd, 0)
        ELSE 0
    END) AS purchase_revenue_usd

FROM staging.stg_events
GROUP BY event_date
ORDER BY event_date
""",

"02_event_distribution": """
SELECT
    event_name,
    COUNT(*) AS event_count,
    COUNT(DISTINCT user_pseudo_id) AS unique_users,
    COUNT(DISTINCT CASE
        WHEN ga_session_id IS NOT NULL
        THEN user_pseudo_id || '|' || CAST(ga_session_id AS VARCHAR)
    END) AS sessions,
    ROUND(
        100.0 * COUNT(*) / SUM(COUNT(*)) OVER (),
        2
    ) AS event_share_pct

FROM staging.stg_events
GROUP BY event_name
ORDER BY event_count DESC
""",

"03_conversion_funnel": """
WITH session_events AS (
    SELECT
        user_pseudo_id,
        ga_session_id,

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
),

flags AS (
    SELECT
        *,

        CASE WHEN start_ts IS NOT NULL
            THEN 1 ELSE 0 END AS step1,

        CASE WHEN start_ts IS NOT NULL
          AND view_ts >= start_ts
            THEN 1 ELSE 0 END AS step2,

        CASE WHEN view_ts IS NOT NULL
          AND cart_ts >= view_ts
            THEN 1 ELSE 0 END AS step3,

        CASE WHEN cart_ts IS NOT NULL
          AND checkout_ts >= cart_ts
            THEN 1 ELSE 0 END AS step4,

        CASE WHEN checkout_ts IS NOT NULL
          AND purchase_ts >= checkout_ts
            THEN 1 ELSE 0 END AS step5

    FROM session_events
),

counts AS (
    SELECT
        COUNT(*) AS total_sessions,
        SUM(step1) AS session_starts,
        SUM(step2) AS product_views,
        SUM(step3) AS cart_sessions,
        SUM(step4) AS checkout_sessions,
        SUM(step5) AS purchase_sessions
    FROM flags
)

SELECT
    1 AS stage_order,
    'Session Start' AS funnel_stage,
    total_sessions AS eligible_sessions,
    session_starts AS stage_sessions,
    ROUND(100.0 * session_starts /
        NULLIF(total_sessions, 0), 2) AS conversion_from_previous_pct,
    ROUND(100.0 * session_starts /
        NULLIF(total_sessions, 0), 2) AS conversion_from_start_pct
FROM counts

UNION ALL

SELECT
    2, 'Product View', total_sessions, product_views,
    ROUND(100.0 * product_views /
        NULLIF(session_starts, 0), 2),
    ROUND(100.0 * product_views /
        NULLIF(total_sessions, 0), 2)
FROM counts

UNION ALL

SELECT
    3, 'Add to Cart', total_sessions, cart_sessions,
    ROUND(100.0 * cart_sessions /
        NULLIF(product_views, 0), 2),
    ROUND(100.0 * cart_sessions /
        NULLIF(total_sessions, 0), 2)
FROM counts

UNION ALL

SELECT
    4, 'Begin Checkout', total_sessions, checkout_sessions,
    ROUND(100.0 * checkout_sessions /
        NULLIF(cart_sessions, 0), 2),
    ROUND(100.0 * checkout_sessions /
        NULLIF(total_sessions, 0), 2)
FROM counts

UNION ALL

SELECT
    5, 'Purchase', total_sessions, purchase_sessions,
    ROUND(100.0 * purchase_sessions /
        NULLIF(checkout_sessions, 0), 2),
    ROUND(100.0 * purchase_sessions /
        NULLIF(total_sessions, 0), 2)
FROM counts

ORDER BY stage_order
""",

"04_acquisition_analysis": """
WITH first_touch AS (
    SELECT
        user_pseudo_id,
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
        SUM(revenue_usd) AS revenue_usd

    FROM analytics.fact_transactions

    WHERE user_pseudo_id IS NOT NULL

    GROUP BY user_pseudo_id
)

SELECT
    ft.source,
    ft.medium,
    ft.campaign,

    COUNT(*) AS users,

    SUM(CASE WHEN COALESCE(ut.transaction_count, 0) > 0
        THEN 1 ELSE 0 END) AS purchasing_users,

    SUM(COALESCE(ut.transaction_count, 0)) AS transactions,

    ROUND(SUM(COALESCE(ut.revenue_usd, 0)), 2)
        AS purchase_revenue_usd,

    ROUND(
        100.0 * SUM(CASE
            WHEN COALESCE(ut.transaction_count, 0) > 0
            THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0),
        2
    ) AS purchaser_rate_pct,

    ROUND(
        SUM(COALESCE(ut.revenue_usd, 0)) /
        NULLIF(COUNT(*), 0),
        2
    ) AS revenue_per_user_usd

FROM first_touch ft

LEFT JOIN user_transactions ut
    ON ft.user_pseudo_id = ut.user_pseudo_id

GROUP BY ft.source, ft.medium, ft.campaign
ORDER BY purchase_revenue_usd DESC
""",

"05_product_performance": """
SELECT
    item_id,
    item_name,
    item_brand,
    item_category,

    view_events,
    cart_events,
    purchased_quantity,

    ROUND(purchase_revenue_usd, 2)
        AS purchase_revenue_usd,

    ROUND(
        100.0 * cart_events /
        NULLIF(view_events, 0),
        2
    ) AS cart_to_view_event_ratio_pct,

    ROUND(
        100.0 * purchased_quantity /
        NULLIF(view_events, 0),
        2
    ) AS purchased_units_per_view_event_pct

FROM analytics.dim_products

ORDER BY purchase_revenue_usd DESC
""",

"06_cohort_retention": """
WITH first_seen AS (
    SELECT
        user_pseudo_id,
        MIN(event_date) AS cohort_date

    FROM staging.stg_events

    WHERE user_pseudo_id IS NOT NULL
      AND event_date IS NOT NULL

    GROUP BY user_pseudo_id
),

activity AS (
    SELECT DISTINCT
        user_pseudo_id,
        event_date AS activity_date

    FROM staging.stg_events

    WHERE user_pseudo_id IS NOT NULL
      AND event_date IS NOT NULL
),

cohort_activity AS (
    SELECT
        f.user_pseudo_id,
        f.cohort_date,
        a.activity_date

    FROM first_seen f

    JOIN activity a
      ON f.user_pseudo_id = a.user_pseudo_id
),

cohort_summary AS (
    SELECT
        cohort_date,

        COUNT(DISTINCT user_pseudo_id) AS cohort_users,

        COUNT(DISTINCT CASE
            WHEN activity_date = cohort_date + 1
            THEN user_pseudo_id END) AS d1_users,

        COUNT(DISTINCT CASE
            WHEN activity_date = cohort_date + 7
            THEN user_pseudo_id END) AS d7_users,

        COUNT(DISTINCT CASE
            WHEN activity_date = cohort_date + 30
            THEN user_pseudo_id END) AS d30_users

    FROM cohort_activity

    GROUP BY cohort_date
)

SELECT
    cohort_date,
    cohort_users,

    d1_users,
    CASE WHEN cohort_date <= DATE '2021-01-30'
        THEN ROUND(100.0 * d1_users /
            NULLIF(cohort_users, 0), 2)
    END AS d1_retention_pct,

    d7_users,
    CASE WHEN cohort_date <= DATE '2021-01-24'
        THEN ROUND(100.0 * d7_users /
            NULLIF(cohort_users, 0), 2)
    END AS d7_retention_pct,

    d30_users,
    CASE WHEN cohort_date <= DATE '2021-01-01'
        THEN ROUND(100.0 * d30_users /
            NULLIF(cohort_users, 0), 2)
    END AS d30_retention_pct

FROM cohort_summary

ORDER BY cohort_date
""",

"07_device_performance": """
WITH session_device AS (
    SELECT
        user_pseudo_id,
        ga_session_id,
        COALESCE(MAX(device_category), '(not set)')
            AS device_category,

        COUNT(*) AS event_count,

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
    device_category,
    COUNT(*) AS sessions,

    COUNT(DISTINCT user_pseudo_id) AS users,

    SUM(purchased) AS purchasing_sessions,

    ROUND(100.0 * SUM(purchased) /
        NULLIF(COUNT(*), 0), 2) AS session_purchase_rate_pct,

    ROUND(SUM(revenue_usd), 2) AS revenue_usd,

    ROUND(AVG(event_count), 2) AS avg_events_per_session

FROM session_device

GROUP BY device_category
ORDER BY sessions DESC
""",

"08_geographic_analysis": """
SELECT
    COALESCE(country, '(not set)') AS country,

    COUNT(DISTINCT user_pseudo_id) AS users,

    COUNT(DISTINCT CASE
        WHEN ga_session_id IS NOT NULL
        THEN user_pseudo_id || '|' || CAST(ga_session_id AS VARCHAR)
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

GROUP BY country
ORDER BY revenue_usd DESC
""",

"09_transaction_analysis": """
SELECT
    COUNT(*) AS total_transactions,

    COUNT(DISTINCT user_pseudo_id) AS purchasing_users,

    ROUND(SUM(revenue_usd), 2) AS total_revenue_usd,

    ROUND(AVG(revenue_usd), 2) AS average_order_value_usd,

    ROUND(quantile_cont(revenue_usd, 0.50), 2)
        AS median_transaction_value_usd,

    ROUND(quantile_cont(revenue_usd, 0.90), 2)
        AS p90_transaction_value_usd,

    ROUND(MIN(revenue_usd), 2) AS minimum_transaction_usd,

    ROUND(MAX(revenue_usd), 2) AS maximum_transaction_usd

FROM analytics.fact_transactions
""",

"10_weekday_performance": """
SELECT
    d.day_of_week,
    d.day_name,

    COUNT(*) AS event_count,

    COUNT(DISTINCT e.user_pseudo_id) AS users,

    COUNT(DISTINCT CASE
        WHEN e.ga_session_id IS NOT NULL
        THEN e.user_pseudo_id || '|' || CAST(e.ga_session_id AS VARCHAR)
    END) AS sessions,

    COUNT(DISTINCT CASE
        WHEN e.event_name = 'purchase'
        THEN e.transaction_id
    END) AS transactions,

    ROUND(SUM(CASE
        WHEN e.event_name = 'purchase'
        THEN COALESCE(e.purchase_revenue_usd, e.event_value_in_usd, 0)
        ELSE 0
    END), 2) AS revenue_usd

FROM staging.stg_events e

JOIN analytics.dim_date d
    ON e.event_date = d.date_day

GROUP BY d.day_of_week, d.day_name
ORDER BY d.day_of_week
""",

"11_landing_page_analysis": """
WITH pageviews AS (
    SELECT
        user_pseudo_id,
        ga_session_id,
        event_timestamp_utc,

        MAX(CASE
            WHEN parameter_key = 'page_location'
            THEN string_value
        END) AS page_location

    FROM staging.stg_event_params

    WHERE event_name = 'page_view'
      AND user_pseudo_id IS NOT NULL
      AND ga_session_id IS NOT NULL

    GROUP BY
        user_pseudo_id,
        ga_session_id,
        event_timestamp_utc
),

ranked AS (
    SELECT
        *,

        ROW_NUMBER() OVER (
            PARTITION BY user_pseudo_id, ga_session_id
            ORDER BY event_timestamp_utc
        ) AS page_rank

    FROM pageviews
)

SELECT
    COALESCE(page_location, '(not available)')
        AS landing_page,

    COUNT(*) AS landing_sessions,

    COUNT(DISTINCT user_pseudo_id) AS users

FROM ranked

WHERE page_rank = 1

GROUP BY page_location

ORDER BY landing_sessions DESC
""",

"12_customer_segmentation": """
WITH user_transactions AS (
    SELECT
        user_pseudo_id,
        COUNT(*) AS transaction_count,
        SUM(revenue_usd) AS revenue_usd

    FROM analytics.fact_transactions

    WHERE user_pseudo_id IS NOT NULL

    GROUP BY user_pseudo_id
),

user_base AS (
    SELECT
        u.user_pseudo_id,
        u.session_count,

        COALESCE(t.transaction_count, 0)
            AS transaction_count,

        COALESCE(t.revenue_usd, 0)
            AS revenue_usd

    FROM analytics.dim_users u

    LEFT JOIN user_transactions t
        ON u.user_pseudo_id = t.user_pseudo_id
),

buyer_quartiles AS (
    SELECT
        user_pseudo_id,

        NTILE(4) OVER (
            ORDER BY revenue_usd
        ) AS revenue_quartile

    FROM user_base

    WHERE transaction_count > 0
),

classified AS (
    SELECT
        u.*,

        CASE
            WHEN transaction_count = 0
                THEN 'Non-purchaser'
            WHEN transaction_count = 1
                THEN 'One-time purchaser'
            ELSE 'Repeat purchaser'
        END AS customer_segment,

        q.revenue_quartile

    FROM user_base u

    LEFT JOIN buyer_quartiles q
        ON u.user_pseudo_id = q.user_pseudo_id
)

SELECT
    customer_segment,

    CASE
        WHEN revenue_quartile IS NULL
            THEN 'Not applicable'
        ELSE 'Q' || CAST(revenue_quartile AS VARCHAR)
    END AS revenue_quartile,

    COUNT(*) AS users,

    ROUND(AVG(session_count), 2) AS avg_sessions_per_user,

    SUM(transaction_count) AS transactions,

    ROUND(SUM(revenue_usd), 2) AS revenue_usd

FROM classified

GROUP BY customer_segment, revenue_quartile

ORDER BY customer_segment, revenue_quartile
""",

"13_hourly_behavior": """
SELECT
    EXTRACT(HOUR FROM event_timestamp_utc)::INTEGER
        AS utc_hour,

    COUNT(*) AS event_count,

    COUNT(DISTINCT user_pseudo_id) AS users,

    COUNT(DISTINCT CASE
        WHEN ga_session_id IS NOT NULL
        THEN user_pseudo_id || '|' || CAST(ga_session_id AS VARCHAR)
    END) AS sessions,

    COUNT(DISTINCT CASE
        WHEN event_name = 'purchase'
        THEN transaction_id
    END) AS transactions

FROM staging.stg_events

WHERE event_timestamp_utc IS NOT NULL

GROUP BY utc_hour

ORDER BY utc_hour
""",

"14_session_analysis": """
SELECT
    COUNT(*) AS total_sessions,

    ROUND(AVG(
        date_diff('second', session_start, session_end)
    ), 2) AS avg_session_duration_seconds,

    ROUND(quantile_cont(
        date_diff('second', session_start, session_end), 0.50
    ), 2) AS median_session_duration_seconds,

    ROUND(quantile_cont(
        date_diff('second', session_start, session_end), 0.90
    ), 2) AS p90_session_duration_seconds,

    ROUND(AVG(event_count), 2) AS avg_events_per_session,

    SUM(purchase_events) AS purchase_events,

    ROUND(SUM(revenue_usd), 2) AS session_revenue_usd

FROM analytics.fact_sessions

WHERE session_start IS NOT NULL
  AND session_end IS NOT NULL
  AND session_end >= session_start
"""
}

print("\n========== STEP 6: SQL ANALYSIS ==========")

con = duckdb.connect(str(DB), read_only=True)

required_tables = [
    ("staging", "stg_events"),
    ("staging", "stg_event_params"),
    ("staging", "stg_items"),
    ("analytics", "fact_sessions"),
    ("analytics", "fact_transactions"),
    ("analytics", "dim_users"),
    ("analytics", "dim_products"),
    ("analytics", "dim_date")
]

available = {
    (r[0], r[1])
    for r in con.execute("""
        SELECT table_schema, table_name
        FROM information_schema.tables
    """).fetchall()
}

missing = set(required_tables) - available

if missing:
    raise RuntimeError(f"Required warehouse models missing: {missing}")

source_rows = con.execute("""
    SELECT COUNT(*) FROM staging.stg_events
""").fetchone()[0]

results = {}
catalog = []

for index, (name, sql) in enumerate(queries.items(), 1):

    print(f"\n[{index}/{len(queries)}] RUNNING: {name}")

    sql_path = SQL_DIR / f"{name}.sql"
    output_path = OUT / f"{name}.csv"

    sql_path.write_text(sql.strip() + "\n")

    df = con.execute(sql).fetchdf()

    df.to_csv(output_path, index=False)

    results[name] = df

    catalog.append({
        "analysis": name,
        "rows": len(df),
        "columns": len(df.columns),
        "output_file": output_path.name,
        "status": "PASS"
    })

    print(f"    RESULT ROWS: {len(df):,}")
    print(f"    OUTPUT: {output_path.name}")

# --------------------------------------------------
# Validation
# --------------------------------------------------

print("\n========== STEP 6 VALIDATION ==========")

daily = results["01_executive_kpis"]
events = results["02_event_distribution"]
funnel = results["03_conversion_funnel"]

if len(daily) != 92:
    raise RuntimeError(
        f"Daily KPI must contain 92 dates, found {len(daily)}"
    )

if int(daily["event_count"].sum()) != source_rows:
    raise RuntimeError("Daily KPI event count mismatch.")

if int(events["event_count"].sum()) != source_rows:
    raise RuntimeError("Event distribution count mismatch.")

if len(funnel) != 5:
    raise RuntimeError("Funnel must contain five stages.")

if len(catalog) != 14:
    raise RuntimeError("Expected 14 SQL analysis outputs.")

print("DAILY KPI: PASS")
print("EVENT DISTRIBUTION: PASS")
print("FUNNEL STRUCTURE: PASS")
print("WAREHOUSE ROW RECONCILIATION: PASS")
print("SQL OUTPUT COUNT: PASS")

# --------------------------------------------------
# Save catalog and documentation
# --------------------------------------------------

with open(OUT / "sql_analysis_catalog.csv", "w", newline="") as f:
    writer = csv.DictWriter(
        f,
        fieldnames=[
            "analysis", "rows", "columns",
            "output_file", "status"
        ]
    )
    writer.writeheader()
    writer.writerows(catalog)

summary = {
    "project": "Google GA4 E-Commerce Analytics",
    "analysis_date": datetime.now(timezone.utc).isoformat(),
    "warehouse": str(DB),
    "source_rows": int(source_rows),
    "sql_analysis_count": len(queries),
    "outputs": catalog,
    "validation": {
        "daily_kpi_92_dates": "PASS",
        "daily_event_reconciliation": "PASS",
        "event_distribution_reconciliation": "PASS",
        "conversion_funnel_structure": "PASS",
        "all_queries_executed": "PASS"
    }
}

with open(OUT / "sql_analysis_summary.json", "w") as f:
    json.dump(summary, f, indent=2)

documentation = """# GA4 SQL Business Analysis

## Data Warehouse
DuckDB with dbt transformations.

## Analysis Areas

1. Executive KPI Analysis
2. Event Distribution
3. Conversion Funnel
4. First-user Acquisition
5. Product Performance
6. Cohort Retention
7. Device Performance
8. Geographic Performance
9. Transaction Analysis
10. Weekday Performance
11. Landing Page Analysis
12. Customer Segmentation
13. Hourly Behavior
14. Session Analysis

## SQL Techniques

- Common Table Expressions
- Joins
- Window Functions
- ROW_NUMBER
- NTILE
- Conditional Aggregation
- CASE WHEN
- GROUP BY
- Date and Timestamp Functions
- Nested Event Parameter Analysis

## Important Definitions

- Acquisition uses GA4 first-user traffic source fields.
- Funnel results use ordered event timestamps within identified sessions.
- Retention uses exact calendar-day return observations.
- Cohorts without sufficient observation time are not assigned
  a misleading retention percentage.
- Product purchase-to-view ratios are event/unit-based measures,
  not unique-customer conversion rates.
- Session duration is the difference between first and last
  recorded event timestamps, not GA4 engagement time.
- Revenue metrics use the source GA4 purchase fields.

All metrics are derived from the downloaded sample data.
"""

(BASE / "docs/sql_analysis_documentation.md").write_text(
    documentation
)

con.close()

print("\n========== STEP 6 COMPLETE ==========")
print(f"SQL QUERIES: {len(queries)}")
print(f"SOURCE EVENTS: {source_rows:,}")
print(f"OUTPUT DIRECTORY: {OUT}")
print("SQL FILES: GENERATED")
print("CSV REPORTS: GENERATED")
print("VALIDATION: PASS")
