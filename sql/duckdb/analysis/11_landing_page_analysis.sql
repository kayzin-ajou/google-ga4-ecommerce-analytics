WITH pageviews AS (
    SELECT
        user_pseudo_id,
        ga_session_id,
        event_timestamp_utc,

        MAX(CASE
            WHEN parameter_key = 'page_location'
            THEN string_value
        END) AS page_location

    FROM staging.stg_event_params

    WHERE event_name = 'page_view'
      AND user_pseudo_id IS NOT NULL
      AND ga_session_id IS NOT NULL

    GROUP BY
        user_pseudo_id,
        ga_session_id,
        event_timestamp_utc
),

ranked AS (
    SELECT
        *,

        ROW_NUMBER() OVER (
            PARTITION BY user_pseudo_id, ga_session_id
            ORDER BY event_timestamp_utc
        ) AS page_rank

    FROM pageviews
)

SELECT
    COALESCE(page_location, '(not available)')
        AS landing_page,

    COUNT(*) AS landing_sessions,

    COUNT(DISTINCT user_pseudo_id) AS users

FROM ranked

WHERE page_rank = 1

GROUP BY page_location

ORDER BY landing_sessions DESC
