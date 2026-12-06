
    

    create  table
      "ga4_analytics"."analytics"."fact_order_items__dbt_tmp"
  
    
    as (
      SELECT
    event_date,
    event_timestamp_utc,
    user_pseudo_id,
    ga_session_id,
    item_id,
    item_name,
    item_brand,
    item_category,
    quantity,
    price,
    price_in_usd,
    item_revenue,
    item_revenue_in_usd

FROM "ga4_analytics"."staging"."stg_items"

WHERE event_name = 'purchase'
    );
    
  