# Quality rule catalog

Rule set version: 0.1.0. The API `/api/v1/quality/rules` exposes full relation and field requirements, metric dependencies, thresholds, classification and limitations. Synthetic rules are evaluated at their declared relation grain; UCI rules are source-specific. Statistical changes are warnings, not proof of data corruption.

| Rule | Version | Dimension | Classification | Threshold |
|---|---|---|---|---|
| `schema.required` | 1.0 | completeness | confirmed_defect | any violation |
| `key.unique` | 1.0 | uniqueness | confirmed_defect | any violation |
| `foreign_key.parent` | 1.0 | referential_integrity | confirmed_defect | any violation |
| `record.exact_duplicate` | 1.0 | uniqueness | confirmed_defect | any violation |
| `key.conflict` | 1.0 | uniqueness | confirmed_defect | any violation |
| `inventory.balance` | 1.0 | consistency | confirmed_defect | any violation |
| `inventory.demand` | 1.0 | consistency | confirmed_defect | any violation |
| `order.acquisition` | 1.0 | temporal_integrity | confirmed_defect | any violation |
| `uci.customer_id` | 1.0 | source_limitation | expected_source_limitation | any violation |
| `schema.drift` | 1.0 | validity | confirmed_defect | any violation |
| `uci.required` | 1.0 | completeness | confirmed_defect | any violation |
| `uci.types` | 1.0 | validity | confirmed_defect | any violation |
| `uci.finite` | 1.0 | validity | confirmed_defect | any violation |
| `uci.negative_price` | 1.0 | source_limitation | expected_source_limitation | any violation |
| `schema.types` | 1.0 | validity | confirmed_defect | any violation |
| `numeric.finite` | 1.0 | validity | confirmed_defect | any violation |
| `region.domain` | 1.0 | validity | confirmed_defect | any violation |
| `coverage.reporting_days` | 1.0 | timeliness | suspicious_change | any missing day |
| `statistics.payment_failure` | 1.0 | statistical | suspicious_change | 20 percentage points; at least 30 attempts in each period |
| `freshness.events` | 1.0 | timeliness | suspicious_change | more than seven days without an event |
| `statistics.missingness` | 1.0 | statistical | suspicious_change | 20 percentage points or 50 percent rate change; at least 30 orders per period |
| `statistics.row_count` | 1.0 | statistical | suspicious_change | 20 percentage points or 50 percent rate change; at least 30 orders per period |
| `statistics.duplicate_frequency` | 1.0 | statistical | suspicious_change | 20 percentage points or 50 percent rate change; at least 30 orders per period |
| `statistics.category_composition` | 1.0 | statistical | suspicious_change | 20 percentage points or 50 percent rate change; at least 30 orders per period |
| `statistics.numeric_distribution` | 1.0 | statistical | suspicious_change | 20 percentage points or 50 percent rate change; at least 30 orders per period |
| `statistics.observation_coverage` | 1.0 | statistical | suspicious_change | 20 percentage points or 50 percent rate change; at least 30 orders per period |
| `items.validity` | 1.0 | consistency | confirmed_defect | any violation |
| `payments.validity` | 1.0 | consistency | confirmed_defect | any violation |
| `orders.status` | 1.0 | consistency | confirmed_defect | any violation |
| `payments.reconciliation` | 1.0 | consistency | confirmed_defect | any violation |
| `payments.outcome` | 1.0 | consistency | confirmed_defect | any violation |
| `returns.reconciliation` | 1.0 | consistency | confirmed_defect | any violation |
| `session.order` | 1.0 | consistency | confirmed_defect | any violation |
| `shipment.chronology` | 1.0 | consistency | confirmed_defect | any violation |
| `discount.allocation` | 1.0 | consistency | confirmed_defect | any violation |
| `return.chronology` | 1.0 | consistency | confirmed_defect | any violation |
| `payment.chronology` | 1.0 | consistency | confirmed_defect | any violation |
| `session.customer` | 1.0 | consistency | confirmed_defect | any violation |
| `orders.items_present` | 1.0 | consistency | confirmed_defect | any violation |
| `customers.domain` | 1.0 | consistency | confirmed_defect | any violation |
| `products.domain` | 1.0 | consistency | confirmed_defect | any violation |
| `marketing.validity` | 1.0 | consistency | confirmed_defect | any violation |
| `payment.gateway` | 1.0 | consistency | confirmed_defect | any violation |
| `session.channel` | 1.0 | consistency | confirmed_defect | any violation |
| `session.customer_parent` | 1.0 | consistency | confirmed_defect | any violation |
| `session.order_unique` | 1.0 | consistency | confirmed_defect | any violation |
| `availability.customers` | 1.0 | consistency | confirmed_defect | any violation |
| `availability.products` | 1.0 | consistency | confirmed_defect | any violation |
| `availability.orders` | 1.0 | consistency | confirmed_defect | any violation |
| `availability.payments` | 1.0 | consistency | confirmed_defect | any violation |
| `availability.website_activity` | 1.0 | consistency | confirmed_defect | any violation |
| `availability.logistics` | 1.0 | consistency | confirmed_defect | any violation |
| `availability.returns` | 1.0 | consistency | confirmed_defect | any violation |
| `availability.delivery` | 1.0 | consistency | confirmed_defect | any violation |
| `session.acquisition` | 1.0 | consistency | confirmed_defect | any violation |
| `shipment.order_times` | 1.0 | consistency | confirmed_defect | any violation |
| `returns.validity` | 1.0 | consistency | confirmed_defect | any violation |
| `shipment.order_status` | 1.0 | consistency | confirmed_defect | any violation |
| `inventory.availability` | 1.0 | consistency | confirmed_defect | any violation |
| `inventory.continuity` | 1.0 | consistency | confirmed_defect | any violation |
| `inventory.sales` | 1.0 | consistency | confirmed_defect | any violation |
| `inventory.order_stock` | 1.0 | consistency | confirmed_defect | any violation |
| `session.demand` | 1.0 | consistency | confirmed_defect | any violation |
| `inventory.demand_units` | 1.0 | consistency | confirmed_defect | any violation |
| `inventory.demand_reconciliation` | 1.0 | consistency | confirmed_defect | any violation |
| `orders.channel` | 1.0 | consistency | confirmed_defect | any violation |
