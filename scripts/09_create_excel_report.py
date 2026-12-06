from pathlib import Path
from datetime import datetime
from decimal import Decimal

import duckdb
from openpyxl import Workbook, load_workbook
from openpyxl.styles import (
    Font, PatternFill, Border, Side, Alignment
)
from openpyxl.chart import LineChart, BarChart, Reference
from openpyxl.utils import get_column_letter

BASE = Path(__file__).resolve().parents[1]
DB = BASE / "data/marts/ga4_dashboard.duckdb"
OUTPUT = BASE / "reports/excel/GA4_Ecommerce_Analytics_Report.xlsx"

if not DB.exists():
    raise FileNotFoundError(DB)

OUTPUT.parent.mkdir(parents=True, exist_ok=True)

print("\n========== STEP 8: EXCEL REPORTING ==========")

con = duckdb.connect(str(DB), read_only=True)

def fetch(sql):
    cursor = con.execute(sql)
    headers = [x[0] for x in cursor.description]
    return headers, cursor.fetchall()

def clean(value):
    if isinstance(value, Decimal):
        return float(value)
    return value

daily_headers, daily = fetch("""
    SELECT event_date, revenue_usd, sessions,
           daily_active_users, transactions
    FROM daily_kpis
    ORDER BY event_date
""")

funnel_headers, funnel = fetch("""
    SELECT
        SUM(session_starts),
        SUM(product_views),
        SUM(add_to_cart),
        SUM(checkouts),
        SUM(purchases)
    FROM funnel_daily
""")

funnel_stages = [
    "Session Start",
    "Product View",
    "Add to Cart",
    "Begin Checkout",
    "Purchase"
]

funnel_values = [
    int(v or 0) for v in funnel[0]
]

queries = {
    "Daily KPIs": """
        SELECT * FROM daily_kpis ORDER BY event_date
    """,

    "Conversion Funnel": """
        SELECT * FROM funnel_daily ORDER BY session_date
    """,

    "Product Analytics": """
        SELECT
            item_id,
            MAX(item_name) AS item_name,
            MAX(item_brand) AS item_brand,
            MAX(item_category) AS item_category,
            SUM(purchased_quantity) AS units_sold,
            ROUND(SUM(revenue_usd), 2) AS revenue_usd
        FROM product_daily
        GROUP BY item_id
        ORDER BY revenue_usd DESC
    """,

    "Marketing Acquisition": """
        SELECT
            source, medium, campaign,
            SUM(users) AS users,
            SUM(purchasing_users) AS purchasing_users,
            SUM(transactions) AS transactions,
            ROUND(SUM(revenue_usd), 2) AS revenue_usd
        FROM acquisition
        GROUP BY source, medium, campaign
        ORDER BY revenue_usd DESC
    """,

    "Customer Retention": """
        SELECT * FROM cohort_retention
        ORDER BY cohort_date, day_number
    """,

    "Device Analytics": """
        SELECT
            device_category,
            SUM(sessions) AS sessions,
            SUM(users) AS daily_user_counts,
            SUM(purchasing_sessions) AS purchasing_sessions,
            ROUND(SUM(revenue_usd), 2) AS revenue_usd
        FROM device_daily
        GROUP BY device_category
        ORDER BY sessions DESC
    """,

    "Geography": """
        SELECT
            country,
            SUM(sessions) AS sessions,
            SUM(users) AS daily_user_counts,
            SUM(purchasing_sessions) AS purchasing_sessions,
            ROUND(SUM(revenue_usd), 2) AS revenue_usd
        FROM country_daily
        GROUP BY country
        ORDER BY sessions DESC
    """,

    "Event Analytics": """
        SELECT
            event_name,
            SUM(event_count) AS events,
            SUM(users) AS daily_user_counts
        FROM event_daily
        GROUP BY event_name
        ORDER BY events DESC
    """,

    "Hourly Behavior": """
        SELECT
            utc_hour,
            SUM(event_count) AS event_count,
            SUM(users) AS daily_user_counts
        FROM hourly_daily
        GROUP BY utc_hour
        ORDER BY utc_hour
    """,

    "Transactions": """
        SELECT * FROM transaction_records
        ORDER BY transaction_date, transaction_id
    """
}

data = {}

for index, (name, sql) in enumerate(queries.items(), 1):
    headers, rows = fetch(sql)
    data[name] = (headers, rows)
    print(f"[{index}/{len(queries)}] {name}: {len(rows):,} rows")

metadata = fetch("""
    SELECT
        CAST(MIN(event_date) AS VARCHAR),
        CAST(MAX(event_date) AS VARCHAR)
    FROM daily_kpis
""")[1][0]

con.close()

# --------------------------------------------------
# WORKBOOK DESIGN
# --------------------------------------------------

wb = Workbook()
ws = wb.active
ws.title = "Executive Summary"
ws.sheet_view.showGridLines = False

NAVY = "17365D"
BURGUNDY = "9B5A70"
SLATE = "647C98"
ROSE = "C88FA2"
DARK = "263238"
GREY = "F3F6F9"
WHITE = "FFFFFF"
BORDER = "D9E0E6"

thin = Side(style="thin", color=BORDER)

def section(sheet, cell_range, title):
    sheet.merge_cells(cell_range)
    cell = sheet[cell_range.split(":")[0]]
    cell.value = title
    cell.font = Font(
        name="Arial", size=13, bold=True, color=DARK
    )
    cell.alignment = Alignment(vertical="center")
    cell.fill = PatternFill("solid", fgColor=GREY)

def add_kpi(sheet, columns, label, value, number_format=None):
    start, end = columns

    sheet.merge_cells(f"{start}5:{end}5")
    sheet.merge_cells(f"{start}6:{end}7")

    label_cell = sheet[f"{start}5"]
    value_cell = sheet[f"{start}6"]

    label_cell.value = label
    value_cell.value = value

    label_cell.font = Font(
        name="Arial", size=10, color=DARK, bold=True
    )
    value_cell.font = Font(
        name="Arial", size=21, color=DARK
    )

    label_cell.fill = PatternFill("solid", fgColor=GREY)
    value_cell.fill = PatternFill("solid", fgColor=WHITE)

    label_cell.alignment = Alignment(horizontal="left")
    value_cell.alignment = Alignment(
        horizontal="left", vertical="center"
    )

    if number_format:
        value_cell.number_format = number_format

    for row in range(5, 8):
        for col in range(
            sheet[f"{start}5"].column,
            sheet[f"{end}5"].column + 1
        ):
            sheet.cell(row, col).border = Border(
                bottom=thin
            )

# Main heading
ws.merge_cells("A1:P1")
ws["A1"] = "Google Analytics 4 E-Commerce Analytics"
ws["A1"].font = Font(
    name="Arial", size=23, bold=True, color=DARK
)

ws.merge_cells("A2:P2")
ws["A2"] = "E-Commerce Performance & Customer Intelligence"
ws["A2"].font = Font(
    name="Arial", size=11, color="7D858A"
)

ws.merge_cells("A3:P3")
ws["A3"] = (
    f"Reporting Period: {metadata[0]} – {metadata[1]}"
)
ws["A3"].font = Font(
    name="Arial", size=10, color="7D858A"
)

# KPIs
total_revenue = sum(
    float(row[1] or 0) for row in daily
)

average_users = (
    sum(float(row[3] or 0) for row in daily) / len(daily)
    if daily else 0
)

total_sessions = sum(
    int(row[2] or 0) for row in daily
)

total_transactions = sum(
    int(row[4] or 0) for row in daily
)

conversion = (
    100 * funnel_values[4] / funnel_values[0]
    if funnel_values[0] else 0
)

add_kpi(ws, ("A", "C"), "Purchase Revenue", total_revenue, '$#,##0.00')
add_kpi(ws, ("D", "F"), "Average Daily Users", round(average_users), '#,##0')
add_kpi(ws, ("G", "I"), "Sessions", total_sessions, '#,##0')
add_kpi(ws, ("J", "L"), "Purchase Conversion", conversion, '0.00"%"')

# Daily performance table
section(ws, "A9:E9", "Daily E-Commerce Performance")

headers = [
    "Date", "Revenue (USD)", "Sessions",
    "Daily Active Users", "Transactions"
]

for col, value in enumerate(headers, 1):
    ws.cell(10, col, value)

for row_index, row in enumerate(daily, 11):
    for col, value in enumerate(row, 1):
        ws.cell(row_index, col, clean(value))

# Funnel summary
section(ws, "N9:O9", "Conversion Funnel")

ws["N10"] = "Stage"
ws["O10"] = "Sessions"

for i, (stage, value) in enumerate(
    zip(funnel_stages, funnel_values), 11
):
    ws.cell(i, 14, stage)
    ws.cell(i, 15, value)

# Top products
section(ws, "N19:S19", "Top 10 Products")

product_headers, product_rows = data["Product Analytics"]

for col, value in enumerate(product_headers, 14):
    ws.cell(20, col, value)

for i, row in enumerate(product_rows[:10], 21):
    for col, value in enumerate(row, 14):
        ws.cell(i, col, clean(value))

# Charts
if daily:
    revenue_chart = LineChart()
    revenue_chart.title = "Daily Purchase Revenue"
    revenue_chart.y_axis.title = "Revenue (USD)"
    revenue_chart.x_axis.title = "Date"
    revenue_chart.style = 13
    revenue_chart.height = 8
    revenue_chart.width = 15

    revenue_data = Reference(
        ws, min_col=2, min_row=10,
        max_row=10 + len(daily)
    )

    categories = Reference(
        ws, min_col=1, min_row=11,
        max_row=10 + len(daily)
    )

    revenue_chart.add_data(
        revenue_data, titles_from_data=True
    )
    revenue_chart.set_categories(categories)
    revenue_chart.series[0].graphicalProperties.line.solidFill = BURGUNDY
    revenue_chart.series[0].graphicalProperties.line.width = 26000

    ws.add_chart(revenue_chart, "G10")

    session_chart = LineChart()
    session_chart.title = "Daily Sessions"
    session_chart.y_axis.title = "Sessions"
    session_chart.x_axis.title = "Date"
    session_chart.style = 13
    session_chart.height = 8
    session_chart.width = 15

    session_data = Reference(
        ws, min_col=3, min_row=10,
        max_row=10 + len(daily)
    )

    session_chart.add_data(
        session_data, titles_from_data=True
    )
    session_chart.set_categories(categories)
    session_chart.series[0].graphicalProperties.line.solidFill = NAVY

    ws.add_chart(session_chart, "G27")

if funnel_values:
    funnel_chart = BarChart()
    funnel_chart.type = "bar"
    funnel_chart.title = "Conversion Funnel"
    funnel_chart.style = 10
    funnel_chart.height = 7
    funnel_chart.width = 12

    funnel_data = Reference(
        ws, min_col=15, min_row=10, max_row=15
    )
    funnel_categories = Reference(
        ws, min_col=14, min_row=11, max_row=15
    )

    funnel_chart.add_data(
        funnel_data, titles_from_data=True
    )
    funnel_chart.set_categories(funnel_categories)
    ws.add_chart(funnel_chart, "N27")

# --------------------------------------------------
# DETAILED ANALYSIS SHEETS
# --------------------------------------------------

def format_data_sheet(sheet, title, headers, rows):
    sheet.sheet_view.showGridLines = False

    last_col = max(len(headers), 1)
    last_letter = get_column_letter(last_col)

    sheet.merge_cells(f"A1:{last_letter}1")
    sheet["A1"] = title
    sheet["A1"].font = Font(
        name="Arial", size=18, bold=True, color=DARK
    )

    sheet.merge_cells(f"A2:{last_letter}2")
    sheet["A2"] = (
        f"Google Analytics 4 | {metadata[0]} – {metadata[1]}"
    )
    sheet["A2"].font = Font(
        name="Arial", size=10, color="7D858A"
    )

    for col, header in enumerate(headers, 1):
        cell = sheet.cell(4, col, header)
        cell.font = Font(
            name="Arial", bold=True, color=WHITE
        )
        cell.fill = PatternFill("solid", fgColor=NAVY)
        cell.alignment = Alignment(
            horizontal="center", vertical="center"
        )

    for row_index, row in enumerate(rows, 5):
        for col, value in enumerate(row, 1):
            cell = sheet.cell(row_index, col, clean(value))
            cell.font = Font(name="Arial", size=10, color=DARK)

            if row_index % 2 == 0:
                cell.fill = PatternFill(
                    "solid", fgColor=GREY
                )

            cell.border = Border(bottom=thin)

            header = headers[col - 1].lower()

            if value is not None and "date" in header:
                cell.number_format = "yyyy-mm-dd"

            elif value is not None and (
                "revenue" in header or "price" in header
            ):
                cell.number_format = '$#,##0.00'

            elif value is not None and (
                "retention_pct" in header
            ):
                cell.number_format = '0.00"%"'

            elif value is not None and isinstance(
                value, (int, float, Decimal)
            ):
                cell.number_format = '#,##0.00' if isinstance(
                    value, (float, Decimal)
                ) else '#,##0'

    if rows:
        sheet.auto_filter.ref = (
            f"A4:{last_letter}{4 + len(rows)}"
        )

    sheet.freeze_panes = "A5"
    sheet.row_dimensions[4].height = 25

    for col, header in enumerate(headers, 1):
        values = [
            str(header)
        ] + [
            str(row[col - 1])
            for row in rows[:100]
            if row[col - 1] is not None
        ]

        width = min(
            max(max(len(v) for v in values) + 3, 14),
            38
        )

        sheet.column_dimensions[
            get_column_letter(col)
        ].width = width

for name, (headers, rows) in data.items():
    sheet = wb.create_sheet(name)
    format_data_sheet(sheet, name, headers, rows)

# --------------------------------------------------
# SUMMARY FORMATTING
# --------------------------------------------------

ws.freeze_panes = "A11"
ws.sheet_properties.pageSetUpPr.fitToPage = True

for col in range(1, 17):
    ws.column_dimensions[
        get_column_letter(col)
    ].width = 15

ws.column_dimensions["A"].width = 19
ws.column_dimensions["N"].width = 22
ws.column_dimensions["O"].width = 16

for row in range(10, 16):
    for col in range(1, 6):
        cell = ws.cell(row, col)
        cell.border = Border(bottom=thin)

        if row == 10:
            cell.font = Font(bold=True, color=WHITE)
            cell.fill = PatternFill("solid", fgColor=NAVY)

# Funnel and product table headers
for row in [10, 20]:
    for cell in ws[row]:
        if cell.value is not None:
            cell.font = Font(bold=True, color=WHITE)
            cell.fill = PatternFill("solid", fgColor=NAVY)

for row in range(11, 16):
    ws.cell(row, 15).number_format = '#,##0'

for row in range(21, 31):
    ws.cell(row, 19).number_format = '$#,##0.00'

ws.sheet_view.zoomScale = 85

# Workbook properties
wb.properties.title = "Google Analytics 4 E-Commerce Analytics"
wb.properties.subject = "E-Commerce Performance and Customer Intelligence"
wb.properties.creator = "Kayzin"

wb.save(OUTPUT)

# --------------------------------------------------
# VALIDATION
# --------------------------------------------------

print("\n========== EXCEL VALIDATION ==========")

check = load_workbook(OUTPUT, data_only=False)

expected_sheets = [
    "Executive Summary",
    *queries.keys()
]

if check.sheetnames != expected_sheets:
    raise RuntimeError("Workbook sheet validation failed.")

if len(check["Executive Summary"]._charts) < 3:
    raise RuntimeError("Summary charts missing.")

for name, (headers, rows) in data.items():
    sheet = check[name]

    if sheet.max_row != len(rows) + 4:
        raise RuntimeError(
            f"Row count mismatch: {name}"
        )

    if [sheet.cell(4, c + 1).value for c in range(len(headers))] != headers:
        raise RuntimeError(
            f"Column validation failed: {name}"
        )

    print(f"{name}: PASS ({len(rows):,} rows)")

check.close()

if not OUTPUT.exists() or OUTPUT.stat().st_size < 5000:
    raise RuntimeError("Excel output validation failed.")

print("\nWORKSHEET COUNT:", len(expected_sheets))
print("SUMMARY CHARTS: 3")
print("KPI VALIDATION: PASS")
print("DATA VALIDATION: PASS")
print("WORKBOOK VALIDATION: PASS")
print("FILE SIZE:", f"{OUTPUT.stat().st_size:,}", "bytes")
print("\nEXCEL REPORT CREATED:")
print(OUTPUT)
print("\nSTEP 8: COMPLETE")
