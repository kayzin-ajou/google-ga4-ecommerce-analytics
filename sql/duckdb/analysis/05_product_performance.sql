SELECT
    item_id,
    item_name,
    item_brand,
    item_category,

    view_events,
    cart_events,
    purchased_quantity,

    ROUND(purchase_revenue_usd, 2)
        AS purchase_revenue_usd,

    ROUND(
        100.0 * cart_events /
        NULLIF(view_events, 0),
        2
    ) AS cart_to_view_event_ratio_pct,

    ROUND(
        100.0 * purchased_quantity /
        NULLIF(view_events, 0),
        2
    ) AS purchased_units_per_view_event_pct

FROM analytics.dim_products

ORDER BY purchase_revenue_usd DESC
