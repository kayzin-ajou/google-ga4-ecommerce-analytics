# Testing and Quality Assurance

## Testing Framework

Pytest is used for automated project validation.

Test file:

`tests/test_project6.py`

Run tests:

```bash
python -m pytest tests/test_project6.py -v
```

## Test Coverage

| Test | Validation |
|---|---|
| Required files | Required databases, Excel, and application files exist |
| Dashboard tables | All required data marts exist and contain records |
| Daily KPI dates | 92 unique reporting dates and expected boundaries |
| Event reconciliation | Source event count matches dashboard event count |
| KPI validity | Required metrics are non-null and non-negative |
| Funnel sequence | Ordered funnel counts are consistent |
| Product and acquisition | Product and acquisition data validity |
| Customer retention | Cohort and retention values are within valid ranges |
| Device and geography | Dimension data and UTC hour boundaries |
| Transactions | Transaction records and revenue validity |
| Excel workbook | Worksheet structure and summary charts |
| Streamlit application | Python syntax and eight navigation pages |
| Requirements | Required application and testing dependencies |

## Data Validation

The project validates:

- Source-to-dashboard event reconciliation.
- 92 distinct daily reporting records.
- Required dashboard table availability.
- Non-empty analytical tables.
- Non-negative KPI values.
- Ordered funnel stage counts.
- Cohort retention boundaries.
- Transaction record availability.
- Excel worksheet and chart structure.

## Latest Test Result

The latest user-reported successful automated test run completed all 13 tests.

A fresh test run should be performed after subsequent application, data, or dependency changes.

## Known Limitations

Automated tests validate data structure, metric consistency, application syntax, and workbook integrity.

They do not replace manual visual review of every dashboard page or independent verification of every business interpretation.
