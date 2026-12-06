# Analytical Methodology

## 1. Scope

The analysis covers November 1, 2020 through January 31, 2021, representing 92 calendar days of the Google Analytics 4 sample e-commerce dataset.

The analysis is designed around business performance, customer behavior, acquisition, and conversion.

## 2. Data Processing

1. Read the source analytical warehouse.
2. Validate event, user, session, product, and transaction fields.
3. Aggregate event records into analytical data marts.
4. Build session-level conversion sequences.
5. Aggregate purchase item and transaction metrics.
6. Calculate first-observed user acquisition and cohort retention.
7. Validate row counts and event reconciliation.
8. Publish analytical tables for Excel and Streamlit.

## 3. KPI Definitions

### Purchase Revenue

The daily KPI revenue is calculated from purchase events using:

`SUM(COALESCE(purchase_revenue_usd, event_value_in_usd, 0))`

Non-purchase events contribute zero.

### Daily Active Users

Distinct non-null `user_pseudo_id` values per event date.

### Sessions

Distinct combinations of `user_pseudo_id` and `ga_session_id`, excluding records where either identifier is null.

### Transactions

Distinct non-null transaction IDs associated with purchase events.

### Purchase Conversion

The ordered session funnel purchase count divided by the ordered session-start count, multiplied by 100.

### Average Order Value

Revenue divided by transaction count when calculated. The revenue field and transaction population must be specified when comparing AOV results across reports.

## 4. Conversion Funnel

The funnel is constructed at session level.

Stages:

1. Session start
2. Product view
3. Add to cart
4. Begin checkout
5. Purchase

The minimum timestamp for each event type is evaluated within each session. A later stage is counted only when the preceding stage exists and its timestamp is not earlier.

This creates an ordered funnel rather than a simple count of all event occurrences.

## 5. Product Analytics

Product records are sourced from `analytics.fact_order_items`.

Purchase quantity and item revenue are aggregated by event date and item ID.

The product performance page focuses on purchased quantity and purchase revenue.

## 6. Marketing Acquisition

The earliest observed event for each pseudonymous user is selected using event timestamp ordering.

The associated first-user source, medium, campaign, and first-touch date are used for acquisition grouping.

This is first-user acquisition analysis, not multi-touch attribution.

## 7. Customer Retention

The cohort date is each user's earliest observed event date.

Activity is measured by exact calendar-day difference from the cohort date.

Retention percentage:

`retained_users / cohort_users * 100`

Day 0 represents activity on the cohort date.

## 8. Device and Geographic Analysis

Sessions are grouped by device category or country.

Session-level purchase indicators and revenue are aggregated by reporting date and dimension.

User counts are distinct daily users within each group. Summing these daily counts across multiple days does not produce period-level unique users.

## 9. User Behavior

Event frequency is grouped by event name and date.

Hourly behavior is calculated using UTC event timestamps. It should not be interpreted as local business time without an explicit timezone conversion.

## 10. Transactions

Transaction records are sourced from `analytics.fact_transactions`.

The transaction page examines transaction counts, revenue distribution, and average transaction value.

## 11. Interpretation and Limitations

- The dataset is historical and obfuscated.
- The reporting period is limited to 92 days.
- User identifiers are pseudonymous.
- The analysis uses custom SQL definitions and may not match every GA4 interface metric.
- First-user attribution does not describe all marketing touchpoints.
- Exact-day retention does not represent weekly or monthly retention.
- Device and country user aggregates are daily counts.
- Event-level purchase revenue and transaction-level revenue should be compared only after confirming their metric definitions and reconciliation.

