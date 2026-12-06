
  
  create view "ga4_analytics"."staging"."stg_items__dbt_tmp" as (
    SELECT
    r.event_date_clean AS event_date,
    r.event_timestamp_utc,
    r.event_name_clean AS event_name,
    r.user_pseudo_id_clean AS user_pseudo_id,
    r.ga_session_id,
    item.item_id,
    item.item_name,
    item.item_brand,
    item.item_variant,
    item.item_category,
    item.item_category2,
    item.price,
    item.price_in_usd,
    item.quantity,
    item.item_revenue,
    item.item_revenue_in_usd

FROM "ga4_analytics"."raw"."cleaned_ga4_events" AS r
CROSS JOIN UNNEST(r.items) AS u(item)
  );
