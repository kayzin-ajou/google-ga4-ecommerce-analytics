from pathlib import Path
import json

import duckdb
import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data/marts/ga4_dashboard.duckdb"

st.set_page_config(
    page_title="Google Analytics",
    page_icon="G",
    layout="wide",
    initial_sidebar_state="expanded"
)

# --------------------------------------------------
# PANDORA DESIGN
# --------------------------------------------------

st.markdown("""
<style>
.stApp {
    background: #FFFFFF;
    color: #263238;
}

header[data-testid="stHeader"] {
    background: #FFFFFF;
}

section[data-testid="stSidebar"] {
    background: #F3F6F9;
    border-right: 1px solid #D9E0E6;
    min-width: 17rem !important;
    max-width: 17rem !important;
}

section[data-testid="stSidebar"] > div {
    background: #F3F6F9;
}

.block-container {
    max-width: 1350px;
    padding: 3rem 4rem 2rem 4rem;
}

.brand {
    color: #263238;
    font-size: 1.7rem;
    font-weight: 750;
    line-height: 1.3;
    margin-bottom: 1.8rem;
}

h1 {
    color: #263238 !important;
    font-size: 2.65rem !important;
    font-weight: 750 !important;
    letter-spacing: -0.035em;
}

h2 {
    color: #263238 !important;
    font-size: 1.65rem !important;
    font-weight: 700 !important;
}

h3 {
    color: #263238 !important;
}

[data-testid="stMetric"] {
    background: transparent !important;
    border: none !important;
    padding: 0 !important;
    box-shadow: none !important;
}

[data-testid="stMetricLabel"] {
    color: #34434B !important;
    font-size: 0.95rem !important;
}

[data-testid="stMetricValue"] {
    color: #263238 !important;
    font-size: 2.15rem !important;
    font-weight: 500 !important;
}

[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {
    color: #34434B;
    font-size: 0.96rem;
}

[data-testid="stSidebar"] hr {
    border-color: #D9E0E6;
    margin-top: 1.6rem;
    margin-bottom: 1.6rem;
}

[data-testid="stRadio"] label {
    color: #34434B;
    font-size: 0.96rem;
}

[data-testid="stPlotlyChart"] {
    background: #FFFFFF;
}

[data-testid="stDataFrame"] {
    background: #FFFFFF;
}

footer {
    visibility: hidden;
}

#MainMenu {
    visibility: hidden;
}
</style>
""", unsafe_allow_html=True)

# --------------------------------------------------
# DATABASE
# --------------------------------------------------

if not DB.exists():
    st.error("Dashboard database not found.")
    st.stop()

@st.cache_resource
def connection():
    return duckdb.connect(str(DB), read_only=True)

@st.cache_data(ttl=300)
def query(sql, params=()):
    return connection().execute(
        sql, list(params)
    ).fetchdf()

# --------------------------------------------------
# SIDEBAR
# --------------------------------------------------

st.sidebar.markdown(
    '<div class="brand">Google Analytics</div>',
    unsafe_allow_html=True
)

pages = [
    "Overview",
    "Conversion Funnel",
    "Product Analytics",
    "Marketing Acquisition",
    "Customer Retention",
    "Audience & Geography",
    "User Behavior",
    "Transactions"
]

page = st.sidebar.radio(
    "Navigation",
    pages,
    label_visibility="visible"
)

bounds = query("""
    SELECT MIN(event_date) AS min_date,
           MAX(event_date) AS max_date
    FROM daily_kpis
""")

min_date = pd.to_datetime(bounds.iloc[0]["min_date"]).date()
max_date = pd.to_datetime(bounds.iloc[0]["max_date"]).date()

selected = st.sidebar.date_input(
    "Analysis Period",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date
)

if isinstance(selected, (tuple, list)):
    if len(selected) == 2:
        start_date, end_date = selected
    elif len(selected) == 1:
        start_date = end_date = selected[0]
    else:
        start_date, end_date = min_date, max_date
else:
    start_date = end_date = selected

if start_date > end_date:
    st.sidebar.error("Invalid date range.")
    st.stop()

params = (start_date, end_date)

st.sidebar.divider()

st.sidebar.markdown("**Dataset**")
st.sidebar.markdown(
    "Google Analytics 4<br>BigQuery Public Dataset",
    unsafe_allow_html=True
)

st.sidebar.markdown("**Period**")
st.sidebar.markdown("2020-11-01 – 2021-01-31")

st.sidebar.divider()

links_path = ROOT / "config/app_links.json"

if links_path.exists():
    links = json.loads(links_path.read_text())

    if links.get("tableau_url"):
        st.sidebar.markdown(
            f"[Tableau Dashboard]({links['tableau_url']})"
        )

    if links.get("github_url"):
        st.sidebar.markdown(
            f"[GitHub Repository]({links['github_url']})"
        )

# --------------------------------------------------
# SHARED DATA
# --------------------------------------------------

daily = query("""
    SELECT *
    FROM daily_kpis
    WHERE event_date BETWEEN ? AND ?
    ORDER BY event_date
""", params)

if daily.empty:
    st.warning("No data available.")
    st.stop()

total_events = int(daily.event_count.sum())
average_users = int(daily.daily_active_users.mean())
total_sessions = int(daily.sessions.sum())
total_revenue = float(daily.revenue_usd.sum())
total_transactions = int(daily.transactions.sum())

funnel_total = query("""
    SELECT
        SUM(session_starts) AS sessions,
        SUM(purchases) AS purchases
    FROM funnel_daily
    WHERE session_date BETWEEN ? AND ?
""", params).iloc[0]

conversion = (
    100 * funnel_total.purchases / funnel_total.sessions
    if funnel_total.sessions else 0
)

palette = [
    "#9B5A70",
    "#17365D",
    "#647C98",
    "#C88FA2"
]

def style_chart(fig):
    fig.update_layout(
        template="simple_white",
        colorway=palette,
        margin=dict(l=25, r=25, t=65, b=35),
        font=dict(
            family="Arial, sans-serif",
            color="#34434B",
            size=12
        ),
        legend=dict(
            orientation="h",
            y=1.12,
            x=0
        )
    )
    return fig

def date_header():
    st.caption(
        f"Reporting period: {start_date} to {end_date}"
    )

# --------------------------------------------------
# MAIN HEADER
# --------------------------------------------------

st.title("Google Analytics 4 E-Commerce Analytics")
st.markdown(
    "E-Commerce Performance & Customer Intelligence"
)

date_header()

# --------------------------------------------------
# OVERVIEW
# --------------------------------------------------

if page == "Overview":

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("Purchase Revenue", f"${total_revenue:,.0f}")
    c2.metric("Avg Daily Users", f"{average_users:,}")
    c3.metric("Sessions", f"{total_sessions:,}")
    c4.metric("Purchase Conversion", f"{conversion:.2f}%")

    st.markdown("---")
    st.header("Daily E-Commerce Performance")

    left, right = st.columns(2)

    with left:
        fig = px.line(
            daily,
            x="event_date",
            y="revenue_usd",
            markers=True,
            title="Daily Purchase Revenue",
            labels={
                "event_date": "Date",
                "revenue_usd": "Revenue (USD)"
            }
        )
        st.plotly_chart(
            style_chart(fig),
            use_container_width=True
        )

    with right:
        fig = px.line(
            daily,
            x="event_date",
            y="sessions",
            markers=True,
            title="Daily Sessions",
            labels={
                "event_date": "Date",
                "sessions": "Sessions"
            }
        )
        st.plotly_chart(
            style_chart(fig),
            use_container_width=True
        )

    left, right = st.columns(2)

    with left:
        events = query("""
            SELECT event_name, SUM(event_count) AS events
            FROM event_daily
            WHERE event_date BETWEEN ? AND ?
            GROUP BY event_name
            ORDER BY events DESC
            LIMIT 12
        """, params)

        fig = px.bar(
            events.sort_values("events"),
            x="events",
            y="event_name",
            orientation="h",
            title="Top Events"
        )
        st.plotly_chart(
            style_chart(fig),
            use_container_width=True
        )

    with right:
        countries = query("""
            SELECT country, SUM(sessions) AS sessions
            FROM country_daily
            WHERE session_date BETWEEN ? AND ?
            GROUP BY country
            ORDER BY sessions DESC
            LIMIT 10
        """, params)

        fig = px.bar(
            countries.sort_values("sessions"),
            x="sessions",
            y="country",
            orientation="h",
            title="Sessions by Country"
        )
        st.plotly_chart(
            style_chart(fig),
            use_container_width=True
        )

# --------------------------------------------------
# CONVERSION FUNNEL
# --------------------------------------------------

elif page == "Conversion Funnel":

    st.header("Conversion Funnel")

    f = query("""
        SELECT
            SUM(session_starts) AS session_starts,
            SUM(product_views) AS product_views,
            SUM(add_to_cart) AS add_to_cart,
            SUM(checkouts) AS checkouts,
            SUM(purchases) AS purchases
        FROM funnel_daily
        WHERE session_date BETWEEN ? AND ?
    """, params).iloc[0]

    names = [
        "Session Start",
        "Product View",
        "Add to Cart",
        "Begin Checkout",
        "Purchase"
    ]

    values = [
        int(f[k] or 0)
        for k in [
            "session_starts",
            "product_views",
            "add_to_cart",
            "checkouts",
            "purchases"
        ]
    ]

    fig = go.Figure(go.Funnel(
        y=names,
        x=values,
        marker=dict(color=palette[0:1] * 5),
        textinfo="value+percent initial"
    ))

    fig.update_layout(
        title="E-Commerce Conversion Funnel",
        template="simple_white"
    )

    st.plotly_chart(fig, use_container_width=True)

    st.dataframe(
        pd.DataFrame({
            "Funnel Stage": names,
            "Sessions": values
        }),
        hide_index=True,
        use_container_width=True
    )

# --------------------------------------------------
# PRODUCT ANALYTICS
# --------------------------------------------------

elif page == "Product Analytics":

    st.header("Product Performance")

    products = query("""
        SELECT
            item_id,
            MAX(item_name) AS item_name,
            MAX(item_brand) AS item_brand,
            MAX(item_category) AS item_category,
            SUM(purchased_quantity) AS units_sold,
            ROUND(SUM(revenue_usd), 2) AS revenue_usd
        FROM product_daily
        WHERE event_date BETWEEN ? AND ?
        GROUP BY item_id
        ORDER BY revenue_usd DESC
    """, params)

    if products.empty:
        st.info("No product records.")
    else:
        c1, c2, c3 = st.columns(3)

        c1.metric("Products", f"{len(products):,}")
        c2.metric(
            "Units Sold",
            f"{int(products.units_sold.sum()):,}"
        )
        c3.metric(
            "Product Revenue",
            f"${products.revenue_usd.sum():,.0f}"
        )

        fig = px.bar(
            products.head(15).sort_values("revenue_usd"),
            x="revenue_usd",
            y="item_name",
            orientation="h",
            title="Top Products by Revenue"
        )

        st.plotly_chart(
            style_chart(fig),
            use_container_width=True
        )

        st.dataframe(
            products,
            hide_index=True,
            use_container_width=True
        )

# --------------------------------------------------
# MARKETING ACQUISITION
# --------------------------------------------------

elif page == "Marketing Acquisition":

    st.header("Marketing Acquisition")

    data = query("""
        SELECT
            source,
            medium,
            campaign,
            SUM(users) AS users,
            SUM(purchasing_users) AS purchasing_users,
            SUM(transactions) AS transactions,
            ROUND(SUM(revenue_usd), 2) AS revenue_usd
        FROM acquisition
        WHERE first_touch_date BETWEEN ? AND ?
        GROUP BY source, medium, campaign
        ORDER BY revenue_usd DESC
    """, params)

    if data.empty:
        st.info("No acquisition records.")
    else:
        c1, c2, c3 = st.columns(3)

        c1.metric("Users", f"{int(data.users.sum()):,}")
        c2.metric(
            "Purchasing Users",
            f"{int(data.purchasing_users.sum()):,}"
        )
        c3.metric(
            "Revenue",
            f"${data.revenue_usd.sum():,.0f}"
        )

        fig = px.bar(
            data.head(15),
            x="revenue_usd",
            y="source",
            color="medium",
            orientation="h",
            title="Revenue by Acquisition Source"
        )

        st.plotly_chart(
            style_chart(fig),
            use_container_width=True
        )

        st.dataframe(
            data,
            hide_index=True,
            use_container_width=True
        )

# --------------------------------------------------
# CUSTOMER RETENTION
# --------------------------------------------------

elif page == "Customer Retention":

    st.header("Customer Cohort Retention")

    cohort = query("""
        SELECT *
        FROM cohort_retention
        WHERE cohort_date BETWEEN ? AND ?
        ORDER BY cohort_date, day_number
    """, params)

    if cohort.empty:
        st.info("No cohort records.")
    else:
        pivot = cohort.pivot(
            index="cohort_date",
            columns="day_number",
            values="retention_pct"
        )

        fig = px.imshow(
            pivot,
            labels={
                "x": "Days Since First Activity",
                "y": "Cohort Date",
                "color": "Retention (%)"
            },
            color_continuous_scale=[
                "#F4E7EC",
                "#C88FA2",
                "#9B5A70",
                "#17365D"
            ],
            aspect="auto",
            title="Cohort Retention Heatmap"
        )

        st.plotly_chart(
            fig,
            use_container_width=True
        )

        st.dataframe(
            cohort,
            hide_index=True,
            use_container_width=True
        )

# --------------------------------------------------
# AUDIENCE & GEOGRAPHY
# --------------------------------------------------

elif page == "Audience & Geography":

    st.header("Audience & Geography")

    device = query("""
        SELECT
            device_category,
            SUM(sessions) AS sessions,
            SUM(users) AS daily_user_counts,
            SUM(purchasing_sessions) AS purchasing_sessions,
            ROUND(SUM(revenue_usd), 2) AS revenue_usd
        FROM device_daily
        WHERE session_date BETWEEN ? AND ?
        GROUP BY device_category
        ORDER BY sessions DESC
    """, params)

    country = query("""
        SELECT
            country,
            SUM(sessions) AS sessions,
            SUM(users) AS daily_user_counts,
            SUM(purchasing_sessions) AS purchasing_sessions,
            ROUND(SUM(revenue_usd), 2) AS revenue_usd
        FROM country_daily
        WHERE session_date BETWEEN ? AND ?
        GROUP BY country
        ORDER BY sessions DESC
    """, params)

    left, right = st.columns(2)

    with left:
        fig = px.pie(
            device,
            names="device_category",
            values="sessions",
            hole=0.55,
            title="Device Distribution"
        )
        st.plotly_chart(
            style_chart(fig),
            use_container_width=True
        )

    with right:
        device["conversion_rate_pct"] = (
            100 * device.purchasing_sessions
            / device.sessions.replace(0, pd.NA)
        )

        fig = px.bar(
            device,
            x="device_category",
            y="conversion_rate_pct",
            title="Device Conversion Rate"
        )
        st.plotly_chart(
            style_chart(fig),
            use_container_width=True
        )

    fig = px.bar(
        country.head(15).sort_values("sessions"),
        x="sessions",
        y="country",
        orientation="h",
        title="Geographic Performance"
    )

    st.plotly_chart(
        style_chart(fig),
        use_container_width=True
    )

    st.dataframe(
        country,
        hide_index=True,
        use_container_width=True
    )

# --------------------------------------------------
# USER BEHAVIOR
# --------------------------------------------------

elif page == "User Behavior":

    st.header("User Behavior Analysis")

    events = query("""
        SELECT
            event_name,
            SUM(event_count) AS events,
            SUM(users) AS daily_user_counts
        FROM event_daily
        WHERE event_date BETWEEN ? AND ?
        GROUP BY event_name
        ORDER BY events DESC
    """, params)

    hourly = query("""
        SELECT
            utc_hour,
            SUM(event_count) AS event_count
        FROM hourly_daily
        WHERE event_date BETWEEN ? AND ?
        GROUP BY utc_hour
        ORDER BY utc_hour
    """, params)

    left, right = st.columns(2)

    with left:
        fig = px.bar(
            events.head(15).sort_values("events"),
            x="events",
            y="event_name",
            orientation="h",
            title="Event Distribution"
        )
        st.plotly_chart(
            style_chart(fig),
            use_container_width=True
        )

    with right:
        fig = px.bar(
            hourly,
            x="utc_hour",
            y="event_count",
            title="Hourly Activity (UTC)"
        )
        st.plotly_chart(
            style_chart(fig),
            use_container_width=True
        )

    st.dataframe(
        events,
        hide_index=True,
        use_container_width=True
    )

# --------------------------------------------------
# TRANSACTIONS
# --------------------------------------------------

elif page == "Transactions":

    st.header("Transaction Analysis")

    transactions = query("""
        SELECT *
        FROM transaction_records
        WHERE transaction_date BETWEEN ? AND ?
        ORDER BY revenue_usd DESC
    """, params)

    if transactions.empty:
        st.info("No transaction records.")
    else:
        c1, c2, c3 = st.columns(3)

        c1.metric("Transactions", f"{len(transactions):,}")

        c2.metric(
            "Revenue",
            f"${transactions.revenue_usd.sum():,.0f}"
        )

        c3.metric(
            "Average Order Value",
            f"${transactions.revenue_usd.mean():,.2f}"
        )

        fig = px.histogram(
            transactions,
            x="revenue_usd",
            nbins=35,
            title="Transaction Value Distribution"
        )

        st.plotly_chart(
            style_chart(fig),
            use_container_width=True
        )

        st.dataframe(
            transactions,
            hide_index=True,
            use_container_width=True
        )
