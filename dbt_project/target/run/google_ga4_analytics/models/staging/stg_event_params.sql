
  
  create view "ga4_analytics"."staging"."stg_event_params__dbt_tmp" as (
    SELECT
    r.event_date_clean AS event_date,
    r.event_timestamp_utc,
    r.event_name_clean AS event_name,
    r.user_pseudo_id_clean AS user_pseudo_id,
    r.ga_session_id,
    ep.key AS parameter_key,
    ep.value.string_value AS string_value,
    ep.value.int_value AS int_value,
    ep.value.double_value AS double_value,
    ep.value.float_value AS float_value

FROM "ga4_analytics"."raw"."cleaned_ga4_events" AS r
CROSS JOIN UNNEST(r.event_params) AS u(ep)
  );
