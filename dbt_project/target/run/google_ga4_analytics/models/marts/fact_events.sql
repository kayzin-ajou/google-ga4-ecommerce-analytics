
  
  create view "ga4_analytics"."analytics"."fact_events__dbt_tmp" as (
    

SELECT *
FROM "ga4_analytics"."staging"."stg_events"
  );
