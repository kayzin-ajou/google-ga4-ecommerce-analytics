from google.cloud import bigquery

PROJECT_ID = "sceneon-504913"
DATASET_ID = "bigquery-public-data.ga4_obfuscated_sample_ecommerce"

client = bigquery.Client(project=PROJECT_ID)

dataset = client.get_dataset(DATASET_ID)
tables = list(client.list_tables(dataset))

event_tables = sorted(
    table.table_id
    for table in tables
    if table.table_id.startswith("events_")
)

if not event_tables:
    raise RuntimeError("No GA4 event tables found.")

sample_table = client.get_table(
    f"{DATASET_ID}.{event_tables[-1]}"
)

print("\n========== BIGQUERY CONNECTION ==========")
print("CONNECTION: SUCCESS")
print(f"PROJECT: {PROJECT_ID}")
print(f"DATASET: {DATASET_ID}")
print(f"LOCATION: {dataset.location}")

print("\n========== GA4 DATASET ==========")
print(f"EVENT TABLES: {len(event_tables)}")
print(f"FIRST TABLE: {event_tables[0]}")
print(f"LAST TABLE: {event_tables[-1]}")
print(f"SAMPLE ROW COUNT: {sample_table.num_rows:,}")

print("\n========== SAMPLE SCHEMA ==========")
for field in sample_table.schema:
    print(f"{field.name}: {field.field_type}")

print("\nDATASET ACCESS: PASS")
