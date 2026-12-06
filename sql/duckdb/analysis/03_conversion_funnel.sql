WITH session_events AS (
    SELECT
        user_pseudo_id,
        ga_session_id,

        MIN(CASE WHEN event_name = 'session_start'
            THEN event_timestamp_utc END) AS start_ts,

        MIN(CASE WHEN event_name = 'view_item'
            THEN event_timestamp_utc END) AS view_ts,

        MIN(CASE WHEN event_name = 'add_to_cart'
            THEN event_timestamp_utc END) AS cart_ts,

        MIN(CASE WHEN event_name = 'begin_checkout'
            THEN event_timestamp_utc END) AS checkout_ts,

        MIN(CASE WHEN event_name = 'purchase'
            THEN event_timestamp_utc END) AS purchase_ts

    FROM staging.stg_events

    WHERE user_pseudo_id IS NOT NULL
      AND ga_session_id IS NOT NULL

    GROUP BY user_pseudo_id, ga_session_id
),

flags AS (
    SELECT
        *,

        CASE WHEN start_ts IS NOT NULL
            THEN 1 ELSE 0 END AS step1,

        CASE WHEN start_ts IS NOT NULL
          AND view_ts >= start_ts
            THEN 1 ELSE 0 END AS step2,

        CASE WHEN view_ts IS NOT NULL
          AND cart_ts >= view_ts
            THEN 1 ELSE 0 END AS step3,

        CASE WHEN cart_ts IS NOT NULL
          AND checkout_ts >= cart_ts
            THEN 1 ELSE 0 END AS step4,

        CASE WHEN checkout_ts IS NOT NULL
          AND purchase_ts >= checkout_ts
            THEN 1 ELSE 0 END AS step5

    FROM session_events
),

counts AS (
    SELECT
        COUNT(*) AS total_sessions,
        SUM(step1) AS session_starts,
        SUM(step2) AS product_views,
        SUM(step3) AS cart_sessions,
        SUM(step4) AS checkout_sessions,
        SUM(step5) AS purchase_sessions
    FROM flags
)

SELECT
    1 AS stage_order,
    'Session Start' AS funnel_stage,
    total_sessions AS eligible_sessions,
    session_starts AS stage_sessions,
    ROUND(100.0 * session_starts /
        NULLIF(total_sessions, 0), 2) AS conversion_from_previous_pct,
    ROUND(100.0 * session_starts /
        NULLIF(total_sessions, 0), 2) AS conversion_from_start_pct
FROM counts

UNION ALL

SELECT
    2, 'Product View', total_sessions, product_views,
    ROUND(100.0 * product_views /
        NULLIF(session_starts, 0), 2),
    ROUND(100.0 * product_views /
        NULLIF(total_sessions, 0), 2)
FROM counts

UNION ALL

SELECT
    3, 'Add to Cart', total_sessions, cart_sessions,
    ROUND(100.0 * cart_sessions /
        NULLIF(product_views, 0), 2),
    ROUND(100.0 * cart_sessions /
        NULLIF(total_sessions, 0), 2)
FROM counts

UNION ALL

SELECT
    4, 'Begin Checkout', total_sessions, checkout_sessions,
    ROUND(100.0 * checkout_sessions /
        NULLIF(cart_sessions, 0), 2),
    ROUND(100.0 * checkout_sessions /
        NULLIF(total_sessions, 0), 2)
FROM counts

UNION ALL

SELECT
    5, 'Purchase', total_sessions, purchase_sessions,
    ROUND(100.0 * purchase_sessions /
        NULLIF(checkout_sessions, 0), 2),
    ROUND(100.0 * purchase_sessions /
        NULLIF(total_sessions, 0), 2)
FROM counts

ORDER BY stage_order
