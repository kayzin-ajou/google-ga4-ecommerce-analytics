# Data Architecture

## Overview

The project uses a layered analytical architecture that separates source data, analytical transformations, dashboard data marts, and presentation outputs.

## Architecture Flow

```mermaid
flowchart TD
    A["Google GA4 BigQuery Public Dataset"]
    B["Source DuckDB Warehouse"]
    C["Staging Event Data"]
    D["Analytical Dimensions and Facts"]
    E["SQL Transformations"]
    F["Dashboard DuckDB Data Mart"]
    G["Excel Reporting"]
    H["Streamlit Application"]
    I["Tableau Dashboard"]

    A --> B
    B --> C
    B --> D
    C --> E
    D --> E
    E --> F
    F --> G
    F --> H
    F --> I
```

## Storage Layers

### Source Warehouse

`database/ga4_analytics.duckdb`

Contains staging events and analytical dimension and fact tables.

### Dashboard Data Mart

`data/marts/ga4_dashboard.duckdb`

Contains ten analytical tables designed for dashboard queries and reporting.

### Reporting Layer

- Excel: `reports/excel/GA4_Ecommerce_Analytics_Report.xlsx`
- Streamlit: `streamlit_app/app.py`
- Tableau workspace: `dashboard/tableau/`

## Processing Components

| Component | Responsibility |
|---|---|
| Python | Data preparation, validation, automation |
| SQL | Transformation and analytical aggregation |
| DuckDB | Local analytical warehouse |
| Pandas | Data inspection and processing |
| Plotly | Interactive visualizations |
| OpenPyXL | Excel workbook generation |
| Streamlit | Interactive analytics application |
| Pytest | Automated quality assurance |

## Design Principles

- Preserve source data separately from reporting data.
- Use analytical tables for dashboard performance.
- Validate source-to-mart reconciliation.
- Keep analytical calculations reproducible.
- Separate data preparation from presentation.
