
    

    create  table
      "ga4_analytics"."staging"."stg_events__dbt_tmp"
  
    
    as (
      SELECT
    event_date_clean AS event_date,
    event_timestamp_utc,
    event_name_clean AS event_name,
    user_pseudo_id_clean AS user_pseudo_id,
    user_id,
    ga_session_id,
    ga_session_number,
    transaction_id_clean AS transaction_id,
    platform,
    device.category AS device_category,
    device.operating_system AS operating_system,
    geo.country AS country,
    traffic_source.source AS first_user_source,
    traffic_source.medium AS first_user_medium,
    traffic_source.name AS first_user_campaign,
    event_value_in_usd,
    ecommerce.purchase_revenue_in_usd AS purchase_revenue_usd,
    ecommerce.total_item_quantity AS total_item_quantity,
    ecommerce.unique_items AS unique_items,
    event_params_count,
    user_properties_count,
    items_count,
    is_purchase_event,
    is_refund_event

FROM "ga4_analytics"."raw"."cleaned_ga4_events"
    );
    
  