# Python Analytics — Business Findings

## Dataset

Google GA4 E-Commerce Sample Dataset

Observation period: November 1, 2020 – January 31, 2021

Total events analyzed: 4,295,584

## Conversion Funnel

- Sessions with session_start: 354,857
- Ordered purchases: 2,721
- Conversion rate: 0.77%
- 95% Wilson confidence interval: [np.float64(0.74), np.float64(0.8)]

## Observed Results

- Most frequent event: page_view
- Top product by recorded purchase revenue: Google Canteen Bottle Black
- Highest revenue acquisition group: google / organic

## Statistical Analysis

- Device vs Purchase Conversion: statistic=3.9883, p-value=0.136131, No statistically significant association.
- Daily Sessions vs transactions: statistic=0.6203, p-value=0.000000, Statistically significant correlation.
- Daily Sessions vs revenue_usd: statistic=0.5850, p-value=0.000000, Statistically significant correlation.

## Interpretation Limitations

- Statistical associations do not establish causation.
- Acquisition results use first-user traffic source information.
- Cohort retention uses exact calendar-day return activity.
- Product ratios are event/unit-based, not unique-user conversion rates.
- The dataset represents a historical, obfuscated sample.
- Missing GA4 identifiers may affect user and session attribution.
- UTC is used for hourly behavior analysis.
- The funnel requires ordered events within identified sessions.
