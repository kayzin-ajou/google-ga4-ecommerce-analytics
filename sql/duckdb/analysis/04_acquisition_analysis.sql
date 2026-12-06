WITH first_touch AS (
    SELECT
        user_pseudo_id,
        COALESCE(first_user_source, '(not set)') AS source,
        COALESCE(first_user_medium, '(not set)') AS medium,
        COALESCE(first_user_campaign, '(not set)') AS campaign

    FROM staging.stg_events

    WHERE user_pseudo_id IS NOT NULL

    QUALIFY ROW_NUMBER() OVER (
        PARTITION BY user_pseudo_id
        ORDER BY event_timestamp_utc
    ) = 1
),

user_transactions AS (
    SELECT
        user_pseudo_id,
        COUNT(*) AS transaction_count,
        SUM(revenue_usd) AS revenue_usd

    FROM analytics.fact_transactions

    WHERE user_pseudo_id IS NOT NULL

    GROUP BY user_pseudo_id
)

SELECT
    ft.source,
    ft.medium,
    ft.campaign,

    COUNT(*) AS users,

    SUM(CASE WHEN COALESCE(ut.transaction_count, 0) > 0
        THEN 1 ELSE 0 END) AS purchasing_users,

    SUM(COALESCE(ut.transaction_count, 0)) AS transactions,

    ROUND(SUM(COALESCE(ut.revenue_usd, 0)), 2)
        AS purchase_revenue_usd,

    ROUND(
        100.0 * SUM(CASE
            WHEN COALESCE(ut.transaction_count, 0) > 0
            THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0),
        2
    ) AS purchaser_rate_pct,

    ROUND(
        SUM(COALESCE(ut.revenue_usd, 0)) /
        NULLIF(COUNT(*), 0),
        2
    ) AS revenue_per_user_usd

FROM first_touch ft

LEFT JOIN user_transactions ut
    ON ft.user_pseudo_id = ut.user_pseudo_id

GROUP BY ft.source, ft.medium, ft.campaign
ORDER BY purchase_revenue_usd DESC
