from pathlib import Path
import duckdb

BASE = Path.cwd()
SOURCE = BASE / "database/ga4_analytics.duckdb"
TARGET = BASE / "data/marts/ga4_dashboard.duckdb"

if not SOURCE.exists() or not TARGET.exists():
    raise FileNotFoundError("Required database missing.")

print("========== REBUILD DASHBOARD TABLES ==========")

src = duckdb.connect(str(SOURCE), read_only=True)

event_df = src.execute("""
SELECT
    event_date,
    event_name,
    COUNT(*) AS event_count,
    COUNT(DISTINCT user_pseudo_id) AS users
FROM staging.stg_events
GROUP BY event_date, event_name
""").fetchdf()

funnel_df = src.execute("""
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
""").fetchdf()

src.close()

con = duckdb.connect(str(TARGET))

try:
    con.register("_event_df", event_df)
    con.register("_funnel_df", funnel_df)

    con.execute("""
        CREATE OR REPLACE TABLE event_daily AS
        SELECT * FROM _event_df
    """)

    con.execute("""
        CREATE OR REPLACE TABLE funnel_daily AS
        SELECT * FROM _funnel_df
    """)

    con.unregister("_event_df")
    con.unregister("_funnel_df")

    print("EVENT DAILY:", len(event_df))
    print("FUNNEL DAILY:", len(funnel_df))

    for table in ["event_daily", "funnel_daily"]:
        count = con.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]

        print(f"{table}: {count:,} rows")

        if count == 0:
            raise RuntimeError(f"{table} is empty.")

    print("TABLE VALIDATION: PASS")

finally:
    con.close()

print("DASHBOARD TABLE REPAIR: COMPLETE")
