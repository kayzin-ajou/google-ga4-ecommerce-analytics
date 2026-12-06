
    

    create  table
      "ga4_analytics"."analytics"."dim_products__dbt_tmp"
  
    
    as (
      SELECT
    item_id,
    MAX(item_name) AS item_name,
    MAX(item_brand) AS item_brand,
    MAX(item_category) AS item_category,

    COUNT(*) AS item_event_count,

    SUM(CASE WHEN event_name = 'view_item'
        THEN 1 ELSE 0 END) AS view_events,

    SUM(CASE WHEN event_name = 'add_to_cart'
        THEN 1 ELSE 0 END) AS cart_events,

    SUM(CASE WHEN event_name = 'purchase'
        THEN COALESCE(quantity, 0) ELSE 0 END) AS purchased_quantity,

    SUM(CASE WHEN event_name = 'purchase'
        THEN COALESCE(item_revenue_in_usd, price_in_usd * quantity, 0)
        ELSE 0 END) AS purchase_revenue_usd

FROM "ga4_analytics"."staging"."stg_items"

WHERE item_id IS NOT NULL

GROUP BY item_id
    );
    
  