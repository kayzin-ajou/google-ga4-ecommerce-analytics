WITH session_device AS (
    SELECT
        user_pseudo_id,
        ga_session_id,
        COALESCE(MAX(device_category), '(not set)')
            AS device_category,

        COUNT(*) AS event_count,

        MAX(CASE WHEN event_name = 'purchase'
            THEN 1 ELSE 0 END) AS purchased,

        SUM(CASE WHEN event_name = 'purchase'
            THEN COALESCE(purchase_revenue_usd, event_value_in_usd, 0)
            ELSE 0 END) AS revenue_usd

    FROM staging.stg_events

    WHERE user_pseudo_id IS NOT NULL
      AND ga_session_id IS NOT NULL

    GROUP BY user_pseudo_id, ga_session_id
)

SELECT
    device_category,
    COUNT(*) AS sessions,

    COUNT(DISTINCT user_pseudo_id) AS users,

    SUM(purchased) AS purchasing_sessions,

    ROUND(100.0 * SUM(purchased) /
        NULLIF(COUNT(*), 0), 2) AS session_purchase_rate_pct,

    ROUND(SUM(revenue_usd), 2) AS revenue_usd,

    ROUND(AVG(event_count), 2) AS avg_events_per_session

FROM session_device

GROUP BY device_category
ORDER BY sessions DESC
