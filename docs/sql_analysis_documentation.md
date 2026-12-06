# GA4 SQL Business Analysis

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
