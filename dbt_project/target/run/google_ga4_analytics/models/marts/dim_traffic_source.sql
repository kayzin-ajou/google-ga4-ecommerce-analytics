
    

    create  table
      "ga4_analytics"."analytics"."dim_traffic_source__dbt_tmp"
  
    
    as (
      SELECT
    md5(
        COALESCE(first_user_source, '(not set)') || '|' ||
        COALESCE(first_user_medium, '(not set)') || '|' ||
        COALESCE(first_user_campaign, '(not set)')
    ) AS traffic_source_key,

    first_user_source,
    first_user_medium,
    first_user_campaign,

    COUNT(*) AS event_count,
    COUNT(DISTINCT user_pseudo_id) AS users

FROM "ga4_analytics"."staging"."stg_events"

GROUP BY
    first_user_source,
    first_user_medium,
    first_user_campaign
    );
    
  