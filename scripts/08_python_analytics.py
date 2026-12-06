from pathlib import Path
from datetime import datetime, timezone
import json
import duckdb
import pandas as pd
import numpy as np
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import plotly.express as px
import plotly.graph_objects as go

from scipy.stats import chi2_contingency, spearmanr

BASE = Path(__file__).resolve().parents[1]
DB = BASE / "database/ga4_analytics.duckdb"
OUT = BASE / "reports/python_analysis"
FIG = BASE / "reports/figures"
DOCS = BASE / "docs"

OUT.mkdir(parents=True, exist_ok=True)
FIG.mkdir(parents=True, exist_ok=True)
DOCS.mkdir(parents=True, exist_ok=True)

if not DB.exists():
    raise FileNotFoundError("DuckDB database not found.")

print("\n========== STEP 7.1: ENVIRONMENT ==========")

con = duckdb.connect(str(DB), read_only=True)

def query(sql):
    return con.execute(sql).fetchdf()

def save_csv(df, name):
    df.to_csv(OUT / name, index=False)

def save_json(data, name):
    with open(OUT / name, "w") as f:
        json.dump(data, f, indent=2, default=str)

required = [
    ("staging", "stg_events"),
    ("staging", "stg_event_params"),
    ("analytics", "fact_sessions"),
    ("analytics", "fact_transactions"),
    ("analytics", "dim_products"),
    ("analytics", "dim_users"),
    ("analytics", "dim_date")
]

available = set(
    con.execute("""
        SELECT table_schema, table_name
        FROM information_schema.tables
    """).fetchall()
)

missing = set(required) - available

if missing:
    raise RuntimeError(f"Missing warehouse models: {missing}")

total_events = con.execute("""
    SELECT COUNT(*) FROM staging.stg_events
""").fetchone()[0]

print("DUCKDB CONNECTION: PASS")
print(f"TOTAL SOURCE EVENTS: {total_events:,}")

# --------------------------------------------------
# 7.2 EXPLORATORY DATA ANALYSIS
# --------------------------------------------------

print("\n========== STEP 7.2: EDA ==========")

daily = query("""
SELECT
    event_date,
    COUNT(*) AS event_count,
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
GROUP BY event_date
ORDER BY event_date
""")

events = query("""
SELECT
    event_name,
    COUNT(*) AS event_count,
    COUNT(DISTINCT user_pseudo_id) AS unique_users

FROM staging.stg_events
GROUP BY event_name
ORDER BY event_count DESC
""")

missingness = query("""
SELECT
    COUNT(*) AS total_rows,

    COUNT(*) - COUNT(event_date) AS missing_event_date,
    COUNT(*) - COUNT(event_timestamp_utc) AS missing_timestamp,
    COUNT(*) - COUNT(event_name) AS missing_event_name,
    COUNT(*) - COUNT(user_pseudo_id) AS missing_user_id,
    COUNT(*) - COUNT(ga_session_id) AS missing_session_id,
    COUNT(*) - COUNT(platform) AS missing_platform,
    COUNT(*) - COUNT(country) AS missing_country

FROM staging.stg_events
""")

purchase_missing_id = query("""
SELECT
    COUNT(*) AS purchase_events,

    COUNT(*) - COUNT(transaction_id)
        AS purchases_missing_transaction_id

FROM staging.stg_events
WHERE event_name = 'purchase'
""")

if len(daily) != 92:
    raise RuntimeError(f"Expected 92 daily records, got {len(daily)}")

if int(daily["event_count"].sum()) != total_events:
    raise RuntimeError("Daily event reconciliation failed.")

save_csv(daily, "daily_kpis.csv")
save_csv(events, "event_distribution.csv")
save_csv(missingness, "missingness_profile.csv")
save_csv(purchase_missing_id, "purchase_transaction_quality.csv")

print(f"DAILY RECORDS: {len(daily)}")
print(f"EVENT TYPES: {len(events)}")
print(f"TOTAL EVENTS: {total_events:,}")

# --------------------------------------------------
# 7.3 USER AND EVENT BEHAVIOR
# --------------------------------------------------

print("\n========== STEP 7.3: USER BEHAVIOR ==========")

behavior = query("""
SELECT
    event_name,
    COUNT(*) AS events,
    COUNT(DISTINCT user_pseudo_id) AS users,

    COUNT(DISTINCT CASE
        WHEN ga_session_id IS NOT NULL
        THEN user_pseudo_id || '|' || CAST(ga_session_id AS VARCHAR)
    END) AS sessions

FROM staging.stg_events

GROUP BY event_name
ORDER BY events DESC
""")

save_csv(behavior, "user_behavior.csv")

# --------------------------------------------------
# 7.4 CONVERSION FUNNEL
# --------------------------------------------------

print("\n========== STEP 7.4: CONVERSION FUNNEL ==========")

session_steps = query("""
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
""")

session_steps = session_steps[
    session_steps["start_ts"].notna()
].copy()

def ordered_stage(df, previous, current):
    mask = (
        df[previous].notna()
        & df[current].notna()
        & (df[current] >= df[previous])
    )
    return df[mask].copy()

stage1 = session_steps
stage2 = ordered_stage(stage1, "start_ts", "view_ts")
stage3 = ordered_stage(stage2, "view_ts", "cart_ts")
stage4 = ordered_stage(stage3, "cart_ts", "checkout_ts")
stage5 = ordered_stage(stage4, "checkout_ts", "purchase_ts")

stage_counts = [
    len(stage1),
    len(stage2),
    len(stage3),
    len(stage4),
    len(stage5)
]

stage_names = [
    "Session Start",
    "Product View",
    "Add to Cart",
    "Begin Checkout",
    "Purchase"
]

funnel_rows = []

for i, name in enumerate(stage_names):
    previous_count = (
        stage_counts[i-1] if i > 0 else stage_counts[0]
    )

    count = stage_counts[i]

    funnel_rows.append({
        "stage_order": i + 1,
        "funnel_stage": name,
        "sessions": count,
        "conversion_from_previous_pct": round(
            100 * count / previous_count, 2
        ) if previous_count else None,
        "conversion_from_start_pct": round(
            100 * count / stage_counts[0], 2
        ) if stage_counts[0] else None,
        "drop_off_sessions": (
            previous_count - count if i > 0 else 0
        )
    })

funnel = pd.DataFrame(funnel_rows)

if not all(
    stage_counts[i] >= stage_counts[i+1]
    for i in range(4)
):
    raise RuntimeError("Funnel stages are not monotonic.")

save_csv(funnel, "conversion_funnel.csv")

print(f"SESSION STARTS: {stage_counts[0]:,}")
print(f"PRODUCT VIEWS: {stage_counts[1]:,}")
print(f"ADD TO CART: {stage_counts[2]:,}")
print(f"CHECKOUTS: {stage_counts[3]:,}")
print(f"PURCHASES: {stage_counts[4]:,}")

# --------------------------------------------------
# 7.5 COHORT AND RETENTION
# --------------------------------------------------

print("\n========== STEP 7.5: COHORT RETENTION ==========")

cohort = query("""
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

cohort_sizes AS (
    SELECT
        cohort_date,
        COUNT(*) AS cohort_users

    FROM first_seen
    GROUP BY cohort_date
),

cohort_activity AS (
    SELECT
        f.cohort_date,
        a.activity_date,
        f.user_pseudo_id

    FROM first_seen f

    JOIN activity a
      ON f.user_pseudo_id = a.user_pseudo_id
)

SELECT
    ca.cohort_date,

    DATE_DIFF(
        'day',
        ca.cohort_date,
        ca.activity_date
    ) AS day_number,

    COUNT(DISTINCT ca.user_pseudo_id) AS active_users,

    cs.cohort_users,

    ROUND(
        100.0 * COUNT(DISTINCT ca.user_pseudo_id)
        / NULLIF(cs.cohort_users, 0),
        2
    ) AS retention_pct

FROM cohort_activity ca

JOIN cohort_sizes cs
    ON ca.cohort_date = cs.cohort_date

WHERE DATE_DIFF(
    'day',
    ca.cohort_date,
    ca.activity_date
) BETWEEN 0 AND 30

GROUP BY
    ca.cohort_date,
    ca.activity_date,
    cs.cohort_users

ORDER BY ca.cohort_date, day_number
""")

cohort["cohort_date"] = pd.to_datetime(cohort["cohort_date"])

if cohort.empty:
    raise RuntimeError("Cohort analysis returned no results.")

day_zero = cohort[cohort["day_number"] == 0]

if not np.allclose(day_zero["retention_pct"], 100):
    raise RuntimeError("Cohort day-zero retention validation failed.")

save_csv(cohort, "cohort_retention.csv")

cohort_matrix = cohort.pivot(
    index="cohort_date",
    columns="day_number",
    values="retention_pct"
)

# --------------------------------------------------
# 7.6 PRODUCT PERFORMANCE
# --------------------------------------------------

print("\n========== STEP 7.6: PRODUCT ANALYSIS ==========")

products = query("""
SELECT
    item_id,
    item_name,
    item_brand,
    item_category,
    view_events,
    cart_events,
    purchased_quantity,
    ROUND(purchase_revenue_usd, 2) AS revenue_usd,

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

ORDER BY revenue_usd DESC
""")

save_csv(products, "product_performance.csv")

# --------------------------------------------------
# 7.7 ACQUISITION ANALYSIS
# --------------------------------------------------

print("\n========== STEP 7.7: ACQUISITION ANALYSIS ==========")

acquisition = query("""
WITH first_touch AS (
    SELECT
        user_pseudo_id,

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
    ft.source,
    ft.medium,
    ft.campaign,

    COUNT(*) AS users,

    SUM(CASE WHEN COALESCE(ut.transaction_count, 0) > 0
        THEN 1 ELSE 0 END) AS purchasing_users,

    SUM(COALESCE(ut.transaction_count, 0))
        AS transactions,

    ROUND(SUM(COALESCE(ut.revenue_usd, 0)), 2)
        AS revenue_usd,

    ROUND(
        100.0 * SUM(CASE
            WHEN COALESCE(ut.transaction_count, 0) > 0
            THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0),
        2
    ) AS purchaser_rate_pct

FROM first_touch ft

LEFT JOIN user_transactions ut
    ON ft.user_pseudo_id = ut.user_pseudo_id

GROUP BY ft.source, ft.medium, ft.campaign

ORDER BY revenue_usd DESC
""")

save_csv(acquisition, "acquisition_performance.csv")

# --------------------------------------------------
# 7.8 DEVICE AND GEOGRAPHIC ANALYSIS
# --------------------------------------------------

print("\n========== STEP 7.8: DEVICE ANALYSIS ==========")

device = query("""
WITH sessions AS (
    SELECT
        user_pseudo_id,
        ga_session_id,

        COALESCE(
            MAX(device_category),
            '(not set)'
        ) AS device_category,

        MAX(CASE WHEN event_name = 'purchase'
            THEN 1 ELSE 0 END) AS purchased

    FROM staging.stg_events

    WHERE user_pseudo_id IS NOT NULL
      AND ga_session_id IS NOT NULL

    GROUP BY user_pseudo_id, ga_session_id
)

SELECT
    device_category,
    COUNT(*) AS sessions,
    SUM(purchased) AS purchasing_sessions,

    ROUND(
        100.0 * SUM(purchased) / NULLIF(COUNT(*), 0),
        2
    ) AS conversion_rate_pct

FROM sessions

GROUP BY device_category
ORDER BY sessions DESC
""")

country = query("""
WITH sessions AS (
    SELECT
        user_pseudo_id,
        ga_session_id,

        COALESCE(MAX(country), '(not set)') AS country,

        MAX(CASE WHEN event_name = 'purchase'
            THEN 1 ELSE 0 END) AS purchased

    FROM staging.stg_events

    WHERE user_pseudo_id IS NOT NULL
      AND ga_session_id IS NOT NULL

    GROUP BY user_pseudo_id, ga_session_id
)

SELECT
    country,
    COUNT(*) AS sessions,
    COUNT(DISTINCT user_pseudo_id) AS users,
    SUM(purchased) AS purchasing_sessions,

    ROUND(
        100.0 * SUM(purchased) / NULLIF(COUNT(*), 0),
        2
    ) AS conversion_rate_pct

FROM sessions

GROUP BY country
ORDER BY sessions DESC
""")

save_csv(device, "device_performance.csv")
save_csv(country, "country_performance.csv")

# --------------------------------------------------
# 7.9 STATISTICAL HYPOTHESIS TESTING
# --------------------------------------------------

print("\n========== STEP 7.9: STATISTICAL ANALYSIS ==========")

stat_results = []

# Device vs purchase conversion
eligible = device[device["sessions"] >= 30].copy()

if len(eligible) >= 2:

    contingency = np.column_stack([
        eligible["purchasing_sessions"].astype(int),
        (
            eligible["sessions"]
            - eligible["purchasing_sessions"]
        ).astype(int)
    ])

    if (contingency.sum(axis=0) > 0).all():

        chi2, p_value, dof, expected = chi2_contingency(
            contingency,
            correction=False
        )

        n = contingency.sum()

        cramers_v = np.sqrt(
            chi2 / (
                n * min(
                    contingency.shape[0] - 1,
                    contingency.shape[1] - 1
                )
            )
        )

        stat_results.append({
            "test": "Device vs Purchase Conversion",
            "method": "Chi-square test of independence",
            "statistic": float(chi2),
            "p_value": float(p_value),
            "degrees_of_freedom": int(dof),
            "effect_size_cramers_v": float(cramers_v),
            "interpretation": (
                "Statistically significant association"
                if p_value < 0.05
                else "No statistically significant association"
            ),
            "significance_level": 0.05
        })

# Daily sessions vs transactions and revenue
for metric in ["transactions", "revenue_usd"]:

    valid = daily[["sessions", metric]].dropna()

    if (
        len(valid) >= 3
        and valid["sessions"].nunique() > 1
        and valid[metric].nunique() > 1
    ):

        rho, p_value = spearmanr(
            valid["sessions"],
            valid[metric]
        )

        stat_results.append({
            "test": f"Daily Sessions vs {metric}",
            "method": "Spearman rank correlation",
            "statistic": float(rho),
            "p_value": float(p_value),
            "degrees_of_freedom": None,
            "effect_size_cramers_v": None,
            "interpretation": (
                "Statistically significant correlation"
                if p_value < 0.05
                else "No statistically significant correlation"
            ),
            "significance_level": 0.05
        })

stats_df = pd.DataFrame(stat_results)

save_csv(stats_df, "statistical_tests.csv")

# --------------------------------------------------
# 7.10 TRANSACTION AND REVENUE ANALYSIS
# --------------------------------------------------

print("\n========== STEP 7.10: REVENUE ANALYSIS ==========")

transactions = query("""
SELECT
    transaction_id,
    transaction_date,
    user_pseudo_id,
    revenue_usd

FROM analytics.fact_transactions

WHERE revenue_usd IS NOT NULL
ORDER BY revenue_usd DESC
""")

save_csv(transactions, "transaction_distribution.csv")

if not transactions.empty:

    revenue = pd.to_numeric(
        transactions["revenue_usd"],
        errors="coerce"
    ).dropna()

    revenue_summary = {
        "transaction_count": int(len(revenue)),
        "total_revenue_usd": float(revenue.sum()),
        "mean_transaction_value_usd": float(revenue.mean()),
        "median_transaction_value_usd": float(revenue.median()),
        "p90_transaction_value_usd": float(revenue.quantile(0.90)),
        "minimum_transaction_value_usd": float(revenue.min()),
        "maximum_transaction_value_usd": float(revenue.max())
    }

else:
    revenue = pd.Series(dtype=float)
    revenue_summary = {"transaction_count": 0}

save_json(revenue_summary, "revenue_summary.json")

weekday = query("""
SELECT
    EXTRACT(DOW FROM event_date)::INTEGER AS day_of_week,
    STRFTIME(event_date, '%A') AS day_name,
    COUNT(*) AS event_count,
    COUNT(DISTINCT user_pseudo_id) AS users

FROM staging.stg_events

GROUP BY day_of_week, day_name
ORDER BY day_of_week
""")

hourly = query("""
SELECT
    EXTRACT(HOUR FROM event_timestamp_utc)::INTEGER AS utc_hour,
    COUNT(*) AS event_count,
    COUNT(DISTINCT user_pseudo_id) AS users

FROM staging.stg_events

WHERE event_timestamp_utc IS NOT NULL

GROUP BY utc_hour
ORDER BY utc_hour
""")

save_csv(weekday, "weekday_performance.csv")
save_csv(hourly, "hourly_performance.csv")

# --------------------------------------------------
# 7.11 VISUALIZATIONS
# --------------------------------------------------

print("\n========== STEP 7.11: VISUALIZATION ==========")

def save_figure(name):
    plt.tight_layout()
    plt.savefig(FIG / name, dpi=160, bbox_inches="tight")
    plt.close()

# 1. Daily sessions
plt.figure(figsize=(12, 5))
plt.plot(daily["event_date"], daily["sessions"])
plt.title("Daily Website Sessions")
plt.xlabel("Date")
plt.ylabel("Sessions")
plt.xticks(rotation=45)
save_figure("daily_sessions.png")

# 2. Daily revenue
plt.figure(figsize=(12, 5))
plt.plot(daily["event_date"], daily["revenue_usd"])
plt.title("Daily Purchase Revenue")
plt.xlabel("Date")
plt.ylabel("Revenue (USD)")
plt.xticks(rotation=45)
save_figure("daily_revenue.png")

# 3. Event distribution
top_events = events.head(15).sort_values("event_count")

plt.figure(figsize=(10, 7))
plt.barh(top_events["event_name"], top_events["event_count"])
plt.title("Top 15 GA4 Event Types")
plt.xlabel("Event Count")
save_figure("event_distribution.png")

# 4. Conversion funnel
plt.figure(figsize=(9, 5))
plt.bar(funnel["funnel_stage"], funnel["sessions"])
plt.title("Session Conversion Funnel")
plt.ylabel("Sessions")
plt.xticks(rotation=20)
save_figure("conversion_funnel.png")

# 5. Cohort retention
plt.figure(figsize=(13, 8))
plt.imshow(
    cohort_matrix.to_numpy(),
    aspect="auto",
    interpolation="nearest",
    vmin=0,
    vmax=100
)
plt.colorbar(label="Retention (%)")
plt.title("Customer Cohort Retention")
plt.xlabel("Days Since First Observed Activity")
plt.ylabel("Cohort Date")
plt.xticks(range(len(cohort_matrix.columns)))
plt.yticks(
    range(0, len(cohort_matrix.index), 10),
    [
        str(x.date())
        for x in cohort_matrix.index[::10]
    ]
)
save_figure("cohort_retention_heatmap.png")

# 6. Device conversion
plt.figure(figsize=(8, 5))
plt.bar(device["device_category"], device["conversion_rate_pct"])
plt.title("Purchase Conversion by Device")
plt.ylabel("Conversion Rate (%)")
save_figure("device_conversion.png")

# 7. Top products
top_products = products.head(10).sort_values("revenue_usd")

plt.figure(figsize=(10, 7))
plt.barh(
    top_products["item_name"].fillna("Unknown"),
    top_products["revenue_usd"]
)
plt.title("Top 10 Products by Purchase Revenue")
plt.xlabel("Revenue (USD)")
save_figure("top_products_revenue.png")

# 8. Acquisition revenue
top_acquisition = acquisition.head(10).sort_values("revenue_usd")

plt.figure(figsize=(10, 7))
plt.barh(
    top_acquisition["source"].astype(str)
    + " / "
    + top_acquisition["medium"].astype(str),
    top_acquisition["revenue_usd"]
)
plt.title("Top Acquisition Sources by Revenue")
plt.xlabel("Revenue (USD)")
save_figure("acquisition_revenue.png")

# 9. Transaction distribution
if not revenue.empty:
    plt.figure(figsize=(9, 5))
    plt.hist(revenue, bins=40)
    plt.title("Transaction Value Distribution")
    plt.xlabel("Revenue (USD)")
    plt.ylabel("Transaction Count")
    save_figure("transaction_distribution.png")

# 10. Geographic sessions
top_countries = country.head(10).sort_values("sessions")

plt.figure(figsize=(10, 7))
plt.barh(top_countries["country"], top_countries["sessions"])
plt.title("Top 10 Countries by Sessions")
plt.xlabel("Sessions")
save_figure("geographic_sessions.png")

# 11. Hourly behavior
plt.figure(figsize=(10, 5))
plt.bar(hourly["utc_hour"], hourly["event_count"])
plt.title("Hourly Event Activity (UTC)")
plt.xlabel("Hour (UTC)")
plt.ylabel("Events")
save_figure("hourly_activity.png")

# 12. Weekday behavior
plt.figure(figsize=(9, 5))
plt.bar(weekday["day_name"], weekday["event_count"])
plt.title("Website Activity by Weekday")
plt.xlabel("Day")
plt.ylabel("Events")
plt.xticks(rotation=30)
save_figure("weekday_activity.png")

# Interactive daily trend
fig = go.Figure()

fig.add_trace(go.Scatter(
    x=daily["event_date"],
    y=daily["sessions"],
    name="Sessions",
    mode="lines"
))

fig.add_trace(go.Scatter(
    x=daily["event_date"],
    y=daily["transactions"],
    name="Transactions",
    mode="lines",
    yaxis="y2"
))

fig.update_layout(
    title="Daily Sessions and Transactions",
    xaxis_title="Date",
    yaxis_title="Sessions",
    yaxis2=dict(
        title="Transactions",
        overlaying="y",
        side="right"
    ),
    template="plotly_white"
)

fig.write_html(
    OUT / "interactive_daily_performance.html"
)

funnel_fig = px.funnel(
    funnel,
    x="sessions",
    y="funnel_stage",
    title="Interactive Conversion Funnel"
)

funnel_fig.write_html(
    OUT / "interactive_conversion_funnel.html"
)

cohort_fig = px.imshow(
    cohort_matrix,
    labels={
        "x": "Days Since First Activity",
        "y": "Cohort Date",
        "color": "Retention (%)"
    },
    title="Interactive Cohort Retention"
)

cohort_fig.write_html(
    OUT / "interactive_cohort_retention.html"
)

# --------------------------------------------------
# 7.12 BUSINESS FINDINGS
# --------------------------------------------------

print("\n========== STEP 7.12: BUSINESS FINDINGS ==========")

top_event = events.iloc[0].to_dict() if not events.empty else {}
top_product = products.iloc[0].to_dict() if not products.empty else {}
top_source = acquisition.iloc[0].to_dict() if not acquisition.empty else {}

best_device = None

eligible_devices = device[device["sessions"] >= 30]

if not eligible_devices.empty:
    best_device = eligible_devices.sort_values(
        "conversion_rate_pct",
        ascending=False
    ).iloc[0].to_dict()

n = stage_counts[0]
x = stage_counts[4]

if n > 0:
    p = x / n
    z = 1.96
    denominator = 1 + z**2 / n
    center = (p + z**2 / (2*n)) / denominator
    half = (
        z * np.sqrt(
            p*(1-p)/n + z**2/(4*n**2)
        ) / denominator
    )

    conversion_ci = [
        round(max(0, center-half)*100, 2),
        round(min(1, center+half)*100, 2)
    ]
else:
    conversion_ci = [None, None]

findings = {
    "period": "2020-11-01 to 2021-01-31",
    "total_events": int(total_events),
    "daily_observations": int(len(daily)),
    "funnel": {
        "sessions_with_start": int(stage_counts[0]),
        "ordered_purchases": int(stage_counts[4]),
        "conversion_rate_pct": round(
            100*x/n, 2
        ) if n else None,
        "conversion_95pct_wilson_ci": conversion_ci
    },
    "top_event": top_event,
    "top_product_by_revenue": top_product,
    "top_acquisition_group_by_revenue": top_source,
    "highest_device_conversion_with_minimum_30_sessions": best_device,
    "revenue_summary": revenue_summary,
    "statistical_tests": stat_results
}

save_json(findings, "business_findings.json")

lines = [
    "# Python Analytics — Business Findings",
    "",
    "## Dataset",
    "",
    "Google GA4 E-Commerce Sample Dataset",
    "",
    "Observation period: November 1, 2020 – January 31, 2021",
    "",
    f"Total events analyzed: {total_events:,}",
    "",
    "## Conversion Funnel",
    "",
    f"- Sessions with session_start: {stage_counts[0]:,}",
    f"- Ordered purchases: {stage_counts[4]:,}",
    f"- Conversion rate: {findings['funnel']['conversion_rate_pct']}%",
    f"- 95% Wilson confidence interval: {conversion_ci}",
    "",
    "## Observed Results",
    "",
    f"- Most frequent event: {top_event.get('event_name', 'N/A')}",
    f"- Top product by recorded purchase revenue: {top_product.get('item_name', 'N/A')}",
    f"- Highest revenue acquisition group: {top_source.get('source', 'N/A')} / {top_source.get('medium', 'N/A')}",
    "",
    "## Statistical Analysis",
    ""
]

for result in stat_results:
    lines.append(
        f"- {result['test']}: "
        f"statistic={result['statistic']:.4f}, "
        f"p-value={result['p_value']:.6f}, "
        f"{result['interpretation']}."
    )

lines.extend([
    "",
    "## Interpretation Limitations",
    "",
    "- Statistical associations do not establish causation.",
    "- Acquisition results use first-user traffic source information.",
    "- Cohort retention uses exact calendar-day return activity.",
    "- Product ratios are event/unit-based, not unique-user conversion rates.",
    "- The dataset represents a historical, obfuscated sample.",
    "- Missing GA4 identifiers may affect user and session attribution.",
    "- UTC is used for hourly behavior analysis.",
    "- The funnel requires ordered events within identified sessions.",
    ""
])

(DOCS / "python_business_findings.md").write_text(
    "\n".join(lines)
)

# --------------------------------------------------
# 7.13 AUTOMATED VALIDATION
# --------------------------------------------------

print("\n========== STEP 7.13: VALIDATION ==========")

checks = {
    "warehouse_connection": True,
    "daily_observations_92": len(daily) == 92,
    "event_reconciliation": int(daily["event_count"].sum()) == total_events,
    "funnel_monotonic": all(
        stage_counts[i] >= stage_counts[i+1]
        for i in range(4)
    ),
    "cohort_day_zero": bool(
        np.allclose(day_zero["retention_pct"], 100)
    ),
    "product_analysis": not products.empty,
    "acquisition_analysis": not acquisition.empty,
    "device_analysis": not device.empty,
    "visualization_files": len(list(FIG.glob("*.png"))) >= 10,
    "interactive_html": len(list(OUT.glob("interactive_*.html"))) == 3
}

for name, passed in checks.items():
    print(f"{name}: {'PASS' if passed else 'FAIL'}")

if not all(checks.values()):
    raise RuntimeError("Python analytics validation failed.")

# --------------------------------------------------
# 7.14 DOCUMENTATION
# --------------------------------------------------

summary = {
    "project": "Google GA4 E-Commerce Analytics",
    "analysis_date": datetime.now(timezone.utc).isoformat(),
    "source_rows": int(total_events),
    "daily_records": int(len(daily)),
    "event_types": int(len(events)),
    "cohort_records": int(len(cohort)),
    "product_records": int(len(products)),
    "acquisition_groups": int(len(acquisition)),
    "device_groups": int(len(device)),
    "statistical_tests": int(len(stat_results)),
    "static_visualizations": len(list(FIG.glob("*.png"))),
    "interactive_visualizations": len(list(OUT.glob("interactive_*.html"))),
    "validation": checks
}

save_json(summary, "python_analysis_summary.json")

documentation = """# Python Analytics Documentation

## Environment
- Python
- Pandas
- NumPy
- SciPy
- Matplotlib
- Plotly
- DuckDB

## Analysis
1. Exploratory Data Analysis
2. Event and User Behavior
3. Conversion Funnel
4. Cohort and Retention
5. Product Performance
6. Acquisition Performance
7. Device Performance
8. Geographic Performance
9. Statistical Hypothesis Testing
10. Revenue and Transaction Analysis
11. Time-based Analysis
12. Business Findings

## Statistical Methods
- Chi-square test of independence
- Spearman rank correlation
- Cramer's V effect size
- Wilson 95% confidence interval

## Output
- CSV analysis datasets
- JSON summaries
- Static PNG visualizations
- Interactive Plotly HTML charts
- Business findings report

## Reproducibility
All results are generated from the local DuckDB warehouse.
The original GA4 source data remains unchanged.

## Limitations
- The data is a historical obfuscated sample.
- Statistical association is not causation.
- First-user acquisition is not session-level attribution.
- Retention measures exact calendar-day activity.
- Funnel analysis requires ordered session events.
"""

(DOCS / "python_analysis_documentation.md").write_text(
    documentation
)

con.close()

print("\n========== STEP 7 COMPLETE ==========")
print(f"TOTAL EVENTS: {total_events:,}")
print(f"STATIC CHARTS: {checks['visualization_files']}")
print(f"STATISTICAL TESTS: {len(stat_results)}")
print(f"OUTPUT: {OUT}")
print(f"FIGURES: {FIG}")
print("EDA: PASS")
print("FUNNEL: PASS")
print("COHORT: PASS")
print("STATISTICS: PASS")
print("VISUALIZATIONS: PASS")
print("VALIDATION: PASS")
