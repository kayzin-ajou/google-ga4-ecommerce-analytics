
    

    create  table
      "ga4_analytics"."analytics"."dim_date__dbt_tmp"
  
    
    as (
      SELECT
    CAST(d AS DATE) AS date_day,
    EXTRACT(YEAR FROM d)::INTEGER AS year,
    EXTRACT(QUARTER FROM d)::INTEGER AS quarter,
    EXTRACT(MONTH FROM d)::INTEGER AS month,
    EXTRACT(DAY FROM d)::INTEGER AS day,
    EXTRACT(DOW FROM d)::INTEGER AS day_of_week,
    STRFTIME(d, '%A') AS day_name,
    STRFTIME(d, '%B') AS month_name

FROM generate_series(
    DATE '2020-11-01',
    DATE '2021-01-31',
    INTERVAL 1 DAY
) AS t(d)
    );
    
  