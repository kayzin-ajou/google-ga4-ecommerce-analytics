SELECT
    COUNT(*) AS total_sessions,

    ROUND(AVG(
        date_diff('second', session_start, session_end)
    ), 2) AS avg_session_duration_seconds,

    ROUND(quantile_cont(
        date_diff('second', session_start, session_end), 0.50
    ), 2) AS median_session_duration_seconds,

    ROUND(quantile_cont(
        date_diff('second', session_start, session_end), 0.90
    ), 2) AS p90_session_duration_seconds,

    ROUND(AVG(event_count), 2) AS avg_events_per_session,

    SUM(purchase_events) AS purchase_events,

    ROUND(SUM(revenue_usd), 2) AS session_revenue_usd

FROM analytics.fact_sessions

WHERE session_start IS NOT NULL
  AND session_end IS NOT NULL
  AND session_end >= session_start
