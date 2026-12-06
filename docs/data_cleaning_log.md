# GA4 Data Cleaning & Validation

## Source
Google BigQuery Public Dataset

Dataset:
`bigquery-public-data.ga4_obfuscated_sample_ecommerce`

Period: 2020-11-01 to 2021-01-31

## Cleaning Rules

1. Original raw Parquet files were preserved.
2. Event dates were parsed into DATE fields.
3. Event timestamps were normalized to UTC.
4. Event names and user identifiers were trimmed.
5. GA4 session identifiers were extracted from event_params.
6. Transaction identifiers were extracted from ecommerce
   or event_params.
7. Nested event parameters and item records were preserved.
8. Missing values were measured, not automatically deleted.
9. Negative item values were flagged for review.
10. No arbitrary event deduplication was performed.
11. No missing values were artificially imputed.
12. No source revenue or product prices were overwritten.

## Row Preservation

Raw rows: 4,295,584

Cleaned rows: 4,295,584

Difference: 0

## Quality Status

PASS_WITH_WARNINGS

Critical issues: 0

Warnings: 0

Review items: 1

Informational items: 0

## Output

`data/staging/ga4_events_clean/`

## Generated Reports

- ga4_data_quality_summary.json
- ga4_data_quality_by_day.csv
- ga4_data_quality_issues.csv
- ga4_missing_values.csv
- ga4_clean_manifest.csv
