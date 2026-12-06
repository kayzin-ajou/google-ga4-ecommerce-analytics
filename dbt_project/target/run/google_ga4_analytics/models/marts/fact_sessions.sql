
    

    create  table
      "ga4_analytics"."analytics"."fact_sessions__dbt_tmp"
  
    
    as (
      SELECT
    md5(
        user_pseudo_id || '|' ||
        CAST(ga_session_id AS VARCHAR)
    ) AS session_key,

    user_pseudo_id,
    ga_session_id,

    MIN(event_date) AS session_date,
    MIN(event_timestamp_utc) AS session_start,
    MAX(event_timestamp_utc) AS session_end,

    COUNT(*) AS event_count,

    SUM(CASE WHEN event_name = 'view_item'
        THEN 1 ELSE 0 END) AS product_view_events,

    SUM(CASE WHEN event_name = 'add_to_cart'
        THEN 1 ELSE 0 END) AS add_to_cart_events,

    SUM(CASE WHEN event_name = 'begin_checkout'
        THEN 1 ELSE 0 END) AS checkout_events,

    SUM(CASE WHEN event_name = 'purchase'
        THEN 1 ELSE 0 END) AS purchase_events,

    SUM(CASE WHEN event_name = 'purchase'
        THEN COALESCE(purchase_revenue_usd, event_value_in_usd, 0)
        ELSE 0 END) AS revenue_usd

FROM "ga4_analytics"."staging"."stg_events"

WHERE user_pseudo_id IS NOT NULL
  AND ga_session_id IS NOT NULL

GROUP BY user_pseudo_id, ga_session_id
    );
    
  