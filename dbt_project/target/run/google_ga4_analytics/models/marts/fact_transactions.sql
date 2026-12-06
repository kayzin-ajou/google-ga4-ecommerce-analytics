
    

    create  table
      "ga4_analytics"."analytics"."fact_transactions__dbt_tmp"
  
    
    as (
      SELECT
    transaction_id,
    MIN(event_date) AS transaction_date,
    MIN(user_pseudo_id) AS user_pseudo_id,
    MIN(ga_session_id) AS ga_session_id,
    MAX(purchase_revenue_usd) AS revenue_usd,
    COUNT(*) AS purchase_event_count

FROM "ga4_analytics"."staging"."stg_events"

WHERE event_name = 'purchase'
  AND transaction_id IS NOT NULL

GROUP BY transaction_id
    );
    
  