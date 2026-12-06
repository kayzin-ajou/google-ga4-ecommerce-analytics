# GA4 Raw Dataset Schema

Source: Google BigQuery Public Dataset
Dataset: bigquery-public-data.ga4_obfuscated_sample_ecommerce
Period: 2020-11-01 to 2021-01-31

Total fields: 23

| Field | Data Type |
|---|---|
| `event_date` | `string` |
| `event_timestamp` | `int64` |
| `event_name` | `string` |
| `event_params` | `list<element: struct<key: string, value: struct<string_value: string, int_value: int64, float_value: double, double_value: double>>>` |
| `event_previous_timestamp` | `int64` |
| `event_value_in_usd` | `double` |
| `event_bundle_sequence_id` | `int64` |
| `event_server_timestamp_offset` | `int64` |
| `user_id` | `string` |
| `user_pseudo_id` | `string` |
| `privacy_info` | `struct<analytics_storage: int64, ads_storage: int64, uses_transient_token: string>` |
| `user_properties` | `list<element: struct<key: int64, value: struct<string_value: int64, int_value: int64, float_value: int64, double_value: int64, set_timestamp_micros: int64>>>` |
| `user_first_touch_timestamp` | `int64` |
| `user_ltv` | `struct<revenue: double, currency: string>` |
| `device` | `struct<category: string, mobile_brand_name: string, mobile_model_name: string, mobile_marketing_name: string, mobile_os_hardware_model: int64, operating_system: string, operating_system_version: string, vendor_id: int64, advertising_id: int64, language: string, is_limited_ad_tracking: string, time_zone_offset_seconds: int64, web_info: struct<browser: string, browser_version: string>>` |
| `geo` | `struct<continent: string, sub_continent: string, country: string, region: string, city: string, metro: string>` |
| `app_info` | `struct<id: string, version: string, install_store: string, firebase_app_id: string, install_source: string>` |
| `traffic_source` | `struct<medium: string, name: string, source: string>` |
| `stream_id` | `int64` |
| `platform` | `string` |
| `event_dimensions` | `struct<hostname: string>` |
| `ecommerce` | `struct<total_item_quantity: int64, purchase_revenue_in_usd: double, purchase_revenue: double, refund_value_in_usd: double, refund_value: double, shipping_value_in_usd: double, shipping_value: double, tax_value_in_usd: double, tax_value: double, unique_items: int64, transaction_id: string>` |
| `items` | `list<element: struct<item_id: string, item_name: string, item_brand: string, item_variant: string, item_category: string, item_category2: string, item_category3: string, item_category4: string, item_category5: string, price_in_usd: double, price: double, quantity: int64, item_revenue_in_usd: double, item_revenue: double, item_refund_in_usd: double, item_refund: double, coupon: string, affiliation: string, location_id: string, item_list_id: string, item_list_name: string, item_list_index: string, promotion_id: string, promotion_name: string, creative_name: string, creative_slot: string>>` |

Nested fields such as event_params, user_properties,
device, geo, ecommerce and items are preserved.