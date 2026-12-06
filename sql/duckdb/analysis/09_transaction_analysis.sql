SELECT
    COUNT(*) AS total_transactions,

    COUNT(DISTINCT user_pseudo_id) AS purchasing_users,

    ROUND(SUM(revenue_usd), 2) AS total_revenue_usd,

    ROUND(AVG(revenue_usd), 2) AS average_order_value_usd,

    ROUND(quantile_cont(revenue_usd, 0.50), 2)
        AS median_transaction_value_usd,

    ROUND(quantile_cont(revenue_usd, 0.90), 2)
        AS p90_transaction_value_usd,

    ROUND(MIN(revenue_usd), 2) AS minimum_transaction_usd,

    ROUND(MAX(revenue_usd), 2) AS maximum_transaction_usd

FROM analytics.fact_transactions
