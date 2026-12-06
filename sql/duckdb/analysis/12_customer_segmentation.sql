WITH user_transactions AS (
    SELECT
        user_pseudo_id,
        COUNT(*) AS transaction_count,
        SUM(revenue_usd) AS revenue_usd

    FROM analytics.fact_transactions

    WHERE user_pseudo_id IS NOT NULL

    GROUP BY user_pseudo_id
),

user_base AS (
    SELECT
        u.user_pseudo_id,
        u.session_count,

        COALESCE(t.transaction_count, 0)
            AS transaction_count,

        COALESCE(t.revenue_usd, 0)
            AS revenue_usd

    FROM analytics.dim_users u

    LEFT JOIN user_transactions t
        ON u.user_pseudo_id = t.user_pseudo_id
),

buyer_quartiles AS (
    SELECT
        user_pseudo_id,

        NTILE(4) OVER (
            ORDER BY revenue_usd
        ) AS revenue_quartile

    FROM user_base

    WHERE transaction_count > 0
),

classified AS (
    SELECT
        u.*,

        CASE
            WHEN transaction_count = 0
                THEN 'Non-purchaser'
            WHEN transaction_count = 1
                THEN 'One-time purchaser'
            ELSE 'Repeat purchaser'
        END AS customer_segment,

        q.revenue_quartile

    FROM user_base u

    LEFT JOIN buyer_quartiles q
        ON u.user_pseudo_id = q.user_pseudo_id
)

SELECT
    customer_segment,

    CASE
        WHEN revenue_quartile IS NULL
            THEN 'Not applicable'
        ELSE 'Q' || CAST(revenue_quartile AS VARCHAR)
    END AS revenue_quartile,

    COUNT(*) AS users,

    ROUND(AVG(session_count), 2) AS avg_sessions_per_user,

    SUM(transaction_count) AS transactions,

    ROUND(SUM(revenue_usd), 2) AS revenue_usd

FROM classified

GROUP BY customer_segment, revenue_quartile

ORDER BY customer_segment, revenue_quartile
