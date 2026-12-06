SELECT
    d.day_of_week,
    d.day_name,

    COUNT(*) AS event_count,

    COUNT(DISTINCT e.user_pseudo_id) AS users,

    COUNT(DISTINCT CASE
        WHEN e.ga_session_id IS NOT NULL
        THEN e.user_pseudo_id || '|' || CAST(e.ga_session_id AS VARCHAR)
    END) AS sessions,

    COUNT(DISTINCT CASE
        WHEN e.event_name = 'purchase'
        THEN e.transaction_id
    END) AS transactions,

    ROUND(SUM(CASE
        WHEN e.event_name = 'purchase'
        THEN COALESCE(e.purchase_revenue_usd, e.event_value_in_usd, 0)
        ELSE 0
    END), 2) AS revenue_usd

FROM staging.stg_events e

JOIN analytics.dim_date d
    ON e.event_date = d.date_day

GROUP BY d.day_of_week, d.day_name
ORDER BY d.day_of_week
