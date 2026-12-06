# GA4 Data Warehouse

## Architecture

- Database: DuckDB
- Transformation: dbt-duckdb
- Source: Google GA4 Public E-Commerce Dataset
- Source format: Parquet
- Source rows: 4,295,584

## Layers

### Raw
- cleaned_ga4_events

### Staging
- stg_events
- stg_event_params
- stg_items

### Analytics / Fact Tables
- fact_events
- fact_sessions
- fact_transactions
- fact_order_items

### Analytics / Dimension Tables
- dim_users
- dim_products
- dim_date
- dim_traffic_source

## Modeling Notes

- Event-level data is retained.
- Nested event parameters and item records are unnested.
- Sessions are identified using user_pseudo_id and ga_session_id.
- Transactions are grouped by transaction_id.
- User identifiers remain pseudonymous.
- Traffic source fields represent GA4 first-user acquisition
  information, not session-level attribution.
- Raw Parquet files remain unchanged.

## Validation

- Source row count: 4,295,584
- Staging event row count: 4,295,584
- Fact event row count: 4,295,584
- Date dimension rows: 92
- Required models: 12
- Validation: PASS
