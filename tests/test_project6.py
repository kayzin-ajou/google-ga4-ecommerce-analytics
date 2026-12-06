from pathlib import Path
import py_compile

import duckdb
import pytest
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]

SOURCE_DB = ROOT / "database/ga4_analytics.duckdb"
DASHBOARD_DB = ROOT / "data/marts/ga4_dashboard.duckdb"
EXCEL = ROOT / "reports/excel/GA4_Ecommerce_Analytics_Report.xlsx"
APP = ROOT / "streamlit_app/app.py"

EXPECTED_TABLES = [
    "daily_kpis",
    "event_daily",
    "funnel_daily",
    "product_daily",
    "acquisition",
    "cohort_retention",
    "device_daily",
    "country_daily",
    "hourly_daily",
    "transaction_records",
]

EXPECTED_PAGES = [
    "Overview",
    "Conversion Funnel",
    "Product Analytics",
    "Marketing Acquisition",
    "Customer Retention",
    "Audience & Geography",
    "User Behavior",
    "Transactions",
]


def connect_dashboard():
    return duckdb.connect(str(DASHBOARD_DB), read_only=True)


def test_required_files_exist():
    assert SOURCE_DB.exists()
    assert DASHBOARD_DB.exists()
    assert EXCEL.exists()
    assert APP.exists()


def test_all_dashboard_tables_exist_and_have_data():
    con = connect_dashboard()

    try:
        available = {
            row[0]
            for row in con.execute("""
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'main'
            """).fetchall()
        }

        for table in EXPECTED_TABLES:
            assert table in available

            count = con.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

            assert count > 0, f"{table} is empty"

    finally:
        con.close()


def test_daily_kpi_date_range():
    con = connect_dashboard()

    try:
        result = con.execute("""
            SELECT
                COUNT(*),
                COUNT(DISTINCT event_date),
                CAST(MIN(event_date) AS DATE),
                CAST(MAX(event_date) AS DATE)
            FROM daily_kpis
        """).fetchone()

        assert result[0] == 92
        assert result[1] == 92
        assert str(result[2]) == "2020-11-01"
        assert str(result[3]) == "2021-01-31"

    finally:
        con.close()


def test_source_event_reconciliation():
    source = duckdb.connect(str(SOURCE_DB), read_only=True)
    dashboard = connect_dashboard()

    try:
        source_count = source.execute("""
            SELECT COUNT(*) FROM staging.stg_events
        """).fetchone()[0]

        dashboard_count = dashboard.execute("""
            SELECT SUM(event_count) FROM daily_kpis
        """).fetchone()[0]

        assert source_count == dashboard_count

    finally:
        source.close()
        dashboard.close()


def test_daily_kpis_have_valid_values():
    con = connect_dashboard()

    try:
        invalid = con.execute("""
            SELECT COUNT(*)
            FROM daily_kpis
            WHERE event_count IS NULL
               OR sessions IS NULL
               OR daily_active_users IS NULL
               OR transactions IS NULL
               OR revenue_usd IS NULL
               OR event_count < 0
               OR sessions < 0
               OR daily_active_users < 0
               OR transactions < 0
        """).fetchone()[0]

        assert invalid == 0

    finally:
        con.close()


def test_conversion_funnel_sequence():
    con = connect_dashboard()

    try:
        values = con.execute("""
            SELECT
                SUM(session_starts),
                SUM(product_views),
                SUM(add_to_cart),
                SUM(checkouts),
                SUM(purchases)
            FROM funnel_daily
        """).fetchone()

        assert all(v is not None for v in values)
        assert values[0] > 0

        assert (
            values[0] >= values[1] >=
            values[2] >= values[3] >= values[4]
        )

    finally:
        con.close()


def test_product_and_acquisition_data():
    con = connect_dashboard()

    try:
        products = con.execute("""
            SELECT
                COUNT(*),
                COUNT(DISTINCT item_id),
                SUM(purchased_quantity)
            FROM product_daily
        """).fetchone()

        assert products[0] > 0
        assert products[1] > 0
        assert products[2] >= 0

        invalid_acquisition = con.execute("""
            SELECT COUNT(*)
            FROM acquisition
            WHERE users <= 0
               OR purchasing_users < 0
               OR purchasing_users > users
        """).fetchone()[0]

        assert invalid_acquisition == 0

    finally:
        con.close()


def test_customer_retention_validity():
    con = connect_dashboard()

    try:
        invalid = con.execute("""
            SELECT COUNT(*)
            FROM cohort_retention
            WHERE day_number < 0
               OR cohort_users <= 0
               OR retained_users < 0
               OR retained_users > cohort_users
               OR retention_pct < 0
               OR retention_pct > 100
        """).fetchone()[0]

        assert invalid == 0

    finally:
        con.close()


def test_device_geography_and_hourly_data():
    con = connect_dashboard()

    try:
        hours = con.execute("""
            SELECT MIN(utc_hour), MAX(utc_hour)
            FROM hourly_daily
        """).fetchone()

        assert hours[0] >= 0
        assert hours[1] <= 23

        for table in ["device_daily", "country_daily"]:
            count = con.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]

            assert count > 0

    finally:
        con.close()


def test_transaction_data():
    con = connect_dashboard()

    try:
        result = con.execute("""
            SELECT
                COUNT(*),
                COUNT(DISTINCT transaction_id),
                SUM(revenue_usd)
            FROM transaction_records
        """).fetchone()

        assert result[0] > 0
        assert result[1] > 0
        assert result[2] >= 0

    finally:
        con.close()


def test_excel_workbook():
    assert EXCEL.exists()

    wb = load_workbook(EXCEL, read_only=False)

    try:
        assert len(wb.sheetnames) == 11
        assert "Executive Summary" in wb.sheetnames

        summary = wb["Executive Summary"]

        assert len(summary._charts) >= 3

        for sheet in wb.sheetnames:
            assert wb[sheet].max_row > 0

    finally:
        wb.close()


def test_streamlit_application():
    py_compile.compile(str(APP), doraise=True)

    source = APP.read_text()

    for page in EXPECTED_PAGES:
        assert page in source

    for table in EXPECTED_TABLES:
        assert table in source

    assert "duckdb.connect" in source
    assert "st.set_page_config" in source


def test_requirements_file():
    requirements = ROOT / "requirements.txt"

    assert requirements.exists()

    content = requirements.read_text().lower()

    for package in [
        "streamlit",
        "duckdb",
        "pandas",
        "plotly",
        "pytest",
    ]:
        assert package in content


def test_project_documentation():
    required_files = [
        ROOT / "README.md",
        ROOT / "docs/data_dictionary.md",
        ROOT / "docs/methodology.md",
        ROOT / "docs/architecture.md",
        ROOT / "docs/data_sources.md",
        ROOT / "docs/testing.md",
    ]

    for path in required_files:
        assert path.exists(), f"Missing documentation: {path}"
        assert path.stat().st_size > 500

    readme = (ROOT / "README.md").read_text()

    for keyword in [
        "Google Analytics 4",
        "Business Objectives",
        "Technology Stack",
        "Limitations",
        "Data Source",
    ]:
        assert keyword in readme

    methodology = (ROOT / "docs/methodology.md").read_text()

    for keyword in [
        "Purchase Revenue",
        "Conversion Funnel",
        "Customer Retention",
        "Limitations",
    ]:
        assert keyword in methodology
