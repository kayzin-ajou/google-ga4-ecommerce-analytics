SELECT
    COALESCE(country, '(not set)') AS country,

    COUNT(DISTINCT user_pseudo_id) AS users,

    COUNT(DISTINCT CASE
        WHEN ga_session_id IS NOT NULL
        THEN user_pseudo_id || '|' || CAST(ga_session_id AS VARCHAR)
    END) AS sessions,

    COUNT(DISTINCT CASE
        WHEN event_name = 'purchase'
        THEN transaction_id
    END) AS transactions,

    ROUND(SUM(CASE
        WHEN event_name = 'purchase'
        THEN COALESCE(purchase_revenue_usd, event_value_in_usd, 0)
        ELSE 0
    END), 2) AS revenue_usd

FROM staging.stg_events

GROUP BY country
ORDER BY revenue_usd DESC
