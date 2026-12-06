
    

    create  table
      "ga4_analytics"."analytics"."dim_users__dbt_tmp"
  
    
    as (
      SELECT
    user_pseudo_id,
    MIN(event_date) AS first_seen_date,
    MAX(event_date) AS last_seen_date,
    COUNT(*) AS event_count,
    COUNT(DISTINCT ga_session_id) AS session_count,

    SUM(CASE WHEN event_name = 'purchase'
        THEN 1 ELSE 0 END) AS purchase_event_count,

    SUM(CASE WHEN event_name = 'purchase'
        THEN COALESCE(purchase_revenue_usd, event_value_in_usd, 0)
        ELSE 0 END) AS purchase_revenue_usd

FROM "ga4_analytics"."staging"."stg_events"

WHERE user_pseudo_id IS NOT NULL

GROUP BY user_pseudo_id
    );
    
  