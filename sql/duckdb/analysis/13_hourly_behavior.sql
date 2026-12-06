SELECT
    EXTRACT(HOUR FROM event_timestamp_utc)::INTEGER
        AS utc_hour,

    COUNT(*) AS event_count,

    COUNT(DISTINCT user_pseudo_id) AS users,

    COUNT(DISTINCT CASE
        WHEN ga_session_id IS NOT NULL
        THEN user_pseudo_id || '|' || CAST(ga_session_id AS VARCHAR)
    END) AS sessions,

    COUNT(DISTINCT CASE
        WHEN event_name = 'purchase'
        THEN transaction_id
    END) AS transactions

FROM staging.stg_events

WHERE event_timestamp_utc IS NOT NULL

GROUP BY utc_hour

ORDER BY utc_hour
