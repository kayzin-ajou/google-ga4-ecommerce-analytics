# Data Dictionary

## 1. Source Warehouse

Database: `database/ga4_analytics.duckdb`

### staging.stg_events

| Column | Description |
|---|---|
| event_date | Event calendar date |
| event_timestamp_utc | Event timestamp in UTC |
| event_name | GA4 event name |
| user_pseudo_id | Pseudonymous user identifier |
| user_id | Available user identifier |
| ga_session_id | GA4 session identifier |
| ga_session_number | User session sequence number |
| transaction_id | Purchase transaction identifier |
| platform | Event platform |
| device_category | Device category |
| operating_system | Operating system |
| country | Geographic country |
| first_user_source | First-user traffic source |
| first_user_medium | First-user traffic medium |
| first_user_campaign | First-user campaign |
| event_value_in_usd | Event value in USD |
| purchase_revenue_usd | Purchase revenue in USD |
| total_item_quantity | Total item quantity |
| unique_items | Number of unique items |
| event_params_count | Event parameter count |
| user_properties_count | User property count |
| items_count | Number of associated items |
| is_purchase_event | Purchase event indicator |
| is_refund_event | Refund event indicator |

### analytics.dim_date

`date_day`, `year`, `quarter`, `month`, `day`, `day_of_week`, `day_name`, `month_name`.

Calendar attributes used for date-based analysis.

### analytics.dim_products

`item_id`, `item_name`, `item_brand`, `item_category`, `item_event_count`, `view_events`, `cart_events`, `purchased_quantity`, `purchase_revenue_usd`.

Product attributes and aggregated product activity.

### analytics.dim_traffic_source

`traffic_source_key`, `first_user_source`, `first_user_medium`, `first_user_campaign`, `event_count`, `users`.

First-user acquisition attributes.

### analytics.dim_users

`user_pseudo_id`, `first_seen_date`, `last_seen_date`, `event_count`, `session_count`, `purchase_event_count`, `purchase_revenue_usd`.

User-level activity and purchase summaries.

### analytics.fact_order_items

`event_date`, `event_timestamp_utc`, `user_pseudo_id`, `ga_session_id`, `item_id`, `item_name`, `item_brand`, `item_category`, `quantity`, `price`, `price_in_usd`, `item_revenue`, `item_revenue_in_usd`.

Purchase item-level records.

### analytics.fact_sessions

`session_key`, `user_pseudo_id`, `ga_session_id`, `session_date`, `session_start`, `session_end`, `event_count`, `product_view_events`, `add_to_cart_events`, `checkout_events`, `purchase_events`, `revenue_usd`.

Session-level analytical facts.

### analytics.fact_transactions

`transaction_id`, `transaction_date`, `user_pseudo_id`, `ga_session_id`, `revenue_usd`, `purchase_event_count`.

Transaction-level purchase records.

## 2. Dashboard Data Mart

Database: `data/marts/ga4_dashboard.duckdb`

### daily_kpis

| Column | Description |
|---|---|
| event_date | Reporting date |
| event_count | Total events |
| daily_active_users | Distinct pseudonymous users per day |
| sessions | Distinct user-session combinations |
| transactions | Distinct purchase transaction IDs |
| revenue_usd | Aggregated purchase event revenue |

### event_daily

`event_date`, `event_name`, `event_count`, `users`.

Daily event frequency and distinct daily users by event type.

### funnel_daily

`session_date`, `session_starts`, `product_views`, `add_to_cart`, `checkouts`, `purchases`.

Session-level ordered funnel stage counts.

### product_daily

`event_date`, `item_id`, `item_name`, `item_brand`, `item_category`, `purchased_quantity`, `revenue_usd`.

Daily item-level purchase quantity and revenue.

### acquisition

`first_touch_date`, `source`, `medium`, `campaign`, `users`, `purchasing_users`, `transactions`, `revenue_usd`.

First-observed user acquisition and associated transaction metrics.

### cohort_retention

`cohort_date`, `day_number`, `cohort_users`, `retained_users`, `retention_pct`.

Exact-day customer retention by first observed activity cohort.

### device_daily

`session_date`, `device_category`, `sessions`, `users`, `purchasing_sessions`, `revenue_usd`.

Session and purchase performance by device category.

### country_daily

`session_date`, `country`, `sessions`, `users`, `purchasing_sessions`, `revenue_usd`.

Session and purchase performance by country.

### hourly_daily

`event_date`, `utc_hour`, `event_count`, `users`.

Event activity by UTC hour.

### transaction_records

`transaction_id`, `transaction_date`, `user_pseudo_id`, `ga_session_id`, `revenue_usd`, `purchase_event_count`.

Transaction-level records used by the transaction analysis page.
