# Google Analytics 4 E-Commerce Analytics

**E-Commerce Performance & Customer Intelligence**

An end-to-end data analytics project using Google's GA4 public e-commerce sample dataset. The project transforms event-level web analytics data into business-focused insights covering revenue performance, conversion funnels, product performance, acquisition, customer retention, and user behavior.

## Project Overview

| Attribute | Details |
|---|---|
| Project | Google Analytics 4 E-Commerce Analytics |
| Dataset | GA4 Obfuscated Sample E-Commerce |
| Source | Google BigQuery Public Dataset |
| Dataset ID | `bigquery-public-data.ga4_obfuscated_sample_ecommerce` |
| Observation Period | November 1, 2020 – January 31, 2021 |
| Duration | 92 days |
| Data Warehouse | DuckDB |
| Application | Streamlit |

## Business Objectives

1. Evaluate e-commerce revenue and transaction performance.
2. Understand user engagement and website session behavior.
3. Identify conversion funnel abandonment.
4. Evaluate product-level sales performance.
5. Analyze acquisition sources and campaign performance.
6. Measure customer retention using cohort analysis.
7. Compare performance across devices and geographic markets.
8. Identify behavioral and transaction patterns.

## Analytics Coverage

| Area | Analysis |
|---|---|
| Executive Analytics | Revenue, users, sessions, transactions |
| Conversion Funnel | Session start, product view, cart, checkout, purchase |
| Product Analytics | Product quantities and purchase revenue |
| Marketing Acquisition | First-user source, medium, campaign |
| Customer Retention | Cohort-based daily retention |
| Audience & Geography | Device and country performance |
| User Behavior | Event distribution and hourly activity |
| Transactions | Transaction value and purchase records |

## Data Warehouse

The project uses a local DuckDB analytical warehouse with two database layers.

**Source Warehouse**
- `database/ga4_analytics.duckdb`
- Staging event data
- Analytical dimensions
- Session, transaction, and order-item facts

**Dashboard Data Mart**
- `data/marts/ga4_dashboard.duckdb`
- Daily KPI aggregates
- Conversion funnel
- Product performance
- Acquisition performance
- Customer cohorts
- Device and country analytics
- Hourly behavior
- Transaction records

## Data Mart Coverage

| Data Mart | Rows |
|---|---:|
| Daily KPIs | 92 |
| Event Analytics | 1,465 |
| Conversion Funnel | 92 |
| Product Analytics | 9,782 |
| Marketing Acquisition | 818 |
| Customer Retention | 3,929 |
| Device Analytics | 276 |
| Geography | 8,661 |
| Hourly Behavior | 2,208 |
| Transactions | 4,474 |

These counts represent the generated analytical tables, not unique users or products.

## Technology Stack

- Python 3.12
- SQL
- DuckDB
- Pandas
- NumPy
- Plotly
- Streamlit
- Excel / OpenPyXL
- Jupyter Notebook
- Pytest
- Google BigQuery Public Dataset

## Excel Reporting

Output: `reports/excel/GA4_Ecommerce_Analytics_Report.xlsx`

The workbook contains:
- Executive Summary
- Daily KPIs
- Conversion Funnel
- Product Analytics
- Marketing Acquisition
- Customer Retention
- Device Analytics
- Geography
- Event Analytics
- Hourly Behavior
- Transactions

The Executive Summary includes four KPI indicators and three analytical charts.

## Streamlit Application

Application: `streamlit_app/app.py`

The application provides eight interactive analytical pages:

1. Overview
2. Conversion Funnel
3. Product Analytics
4. Marketing Acquisition
5. Customer Retention
6. Audience & Geography
7. User Behavior
8. Transactions

## Project Structure

```text
project6/
├── config/
├── dashboard/
│   └── tableau/
├── data/
│   └── marts/
├── database/
├── dbt_project/
├── docs/
├── logs/
├── notebooks/
├── reports/
│   ├── excel/
│   └── figures/
├── scripts/
├── sql/
│   ├── bigquery/
│   └── duckdb/
├── streamlit_app/
├── tests/
├── README.md
├── requirements.txt
└── .python-version
```

## Local Setup

Python 3.12 is recommended.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Run the application:

```bash
python -m streamlit run streamlit_app/app.py
```

Run automated tests:

```bash
python -m pytest tests/test_project6.py -v
```

## Documentation

- [Data Dictionary](docs/data_dictionary.md)
- [Methodology](docs/methodology.md)
- [Architecture](docs/architecture.md)
- [Data Sources](docs/data_sources.md)
- [Testing Documentation](docs/testing.md)

## Data Source

Google Analytics 4 BigQuery E-Commerce Demo Dataset:

https://developers.google.com/analytics/bigquery/web-ecommerce-demo-dataset

The dataset contains historical, obfuscated sample analytics data. It should not be interpreted as current commercial performance.

## Limitations

- The dataset covers a historical 92-day sample period.
- User identifiers are pseudonymous.
- Results depend on the custom SQL metric definitions used in this project.
- First-user acquisition analysis is not multi-touch attribution.
- Cohort retention measures exact calendar-day return activity.
- Device and geographic user counts aggregated across days are daily counts, not period-level unique users.
- The sample dataset does not represent all real-world e-commerce environments.
- Revenue metrics should be interpreted according to their documented source fields and aggregation rules.

## Project Status

Local data warehouse, Excel reporting, and Streamlit application have been implemented and validated.

Tableau dashboard publication and cloud deployment are subsequent deliverables.
