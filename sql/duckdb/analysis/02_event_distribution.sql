SELECT
    event_name,
    COUNT(*) AS event_count,
    COUNT(DISTINCT user_pseudo_id) AS unique_users,
    COUNT(DISTINCT CASE
        WHEN ga_session_id IS NOT NULL
        THEN user_pseudo_id || '|' || CAST(ga_session_id AS VARCHAR)
    END) AS sessions,
    ROUND(
        100.0 * COUNT(*) / SUM(COUNT(*)) OVER (),
        2
    ) AS event_share_pct

FROM staging.stg_events
GROUP BY event_name
ORDER BY event_count DESC
