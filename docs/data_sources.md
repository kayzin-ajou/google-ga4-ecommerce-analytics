# Data Sources and Usage

## Primary Source

**Google Analytics 4 BigQuery E-Commerce Demo Dataset**

Official documentation:

https://developers.google.com/analytics/bigquery/web-ecommerce-demo-dataset

BigQuery dataset:

`bigquery-public-data.ga4_obfuscated_sample_ecommerce`

## Dataset Characteristics

- Google Analytics 4 sample e-commerce event data.
- Historical observation period used in this project: November 1, 2020 to January 31, 2021.
- Obfuscated sample identifiers.
- Event, user, device, geographic, product, and transaction information.

## Data Access and Usage

The source is made available as a public BigQuery dataset.

Public query availability should not be interpreted as an unrestricted redistribution license.

Before distributing source or derived data files, review the applicable Google dataset terms, BigQuery terms, and any applicable usage restrictions.

The application should expose only the data required for its analytical functions.

## Data Quality Considerations

- User identifiers are pseudonymous.
- Historical sample data does not represent current market conditions.
- Missing event attributes may affect specific analyses.
- Revenue definitions depend on the source event and transaction fields.
- Custom analytical definitions should accompany reported metrics.

## Reproducibility

The project stores its processed source warehouse and dashboard data mart locally.

Data validation and transformation logic is maintained in the project scripts and SQL directories.
