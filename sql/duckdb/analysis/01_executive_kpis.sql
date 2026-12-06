SELECT
    event_date,
    COUNT(*) AS event_count,
    COUNT(DISTINCT user_pseudo_id) AS active_users,

    COUNT(DISTINCT CASE
        WHEN user_pseudo_id IS NOT NULL
         AND ga_session_id IS NOT NULL
        THEN user_pseudo_id || '|' || CAST(ga_session_id AS VARCHAR)
    END) AS sessions,

    COUNT(DISTINCT CASE
        WHEN event_name = 'purchase'
        THEN transaction_id
    END) AS transactions,

    SUM(CASE
        WHEN event_name = 'purchase'
        THEN COALESCE(purchase_revenue_usd, event_value_in_usd, 0)
        ELSE 0
    END) AS purchase_revenue_usd

FROM staging.stg_events
GROUP BY event_date
ORDER BY event_date
