# Data dictionary — current implementation

See DATA_MODEL for intended full contracts. All ten tables include `available_at` and `snapshot_id`; identifiers are UUID-formatted strings, not real identities. Generated event timestamps are timezone-aware UTC. Inventory and marketing `day` are Parquet DATE; monetary values are decimal128(18,2). Keys and relationships below are validated at publication.

| Table | Grain and key | Main fields and relationships |
|---|---|---|
| customers | customer, customer_id | created_at, region, segment, acquisition_channel; one-to-many orders |
| products | product, product_id | category, list_price, unit_cost, created_at; one-to-many items/inventory |
| orders | order, order_id | customer_id FK, ordered_at, status, region, channel, order_discount |
| order_items | order line, (order_id,line_no) | product_id FK, quantity, unit_price, unit_cost, item_discount, allocated_order_discount and total discount; 1–4 lines per order |
| payments | attempt, payment_id | order_id FK, attempted_at, gateway, status, amount; retries are separate rows |
| inventory | product-region-day | product_id FK, region, day, opening_units, replenished_units, sold_units, closing_units, available_units, substituted_demand_units |
| marketing | channel-region-day | day, channel, region, spend, impressions; independent daily fact |
| website_activity | session, session_id | nullable customer_id and converted_order_id, started_at, region, channel |
| logistics | shipment, shipment_id | order_id FK, shipped_at, promised_at, delivered_at, fictional provider/warehouse |
| returns | return line, return_id | (order_id,line_no) FK, returned_at, quantity, refund_amount |

Payment attempts, shipments and marketing must be aggregated independently before joining to order lines. No cross-fact revenue duplication is intentional. This preliminary validator does not yet enforce every column type, domain or business constraint listed in DATA_MODEL; see DATASET_VALIDATION.

## Schema v2 inventory demand

`website_activity` remains one row per session and adds `purchase_attempt`, `requested_units`, `fulfilled_units`, `substituted_units`, `unfulfilled_units`, `stockout_observed`, and `inventory_abandoned`. Fulfilled means allocated to a placed basket before payment; cancelled payment orders can have fulfilled demand without a physical sale. Unfulfilled includes abandoned basket quantities.

`inventory` remains one row per product-region-day and adds `requested_units`, `fulfilled_demand_units`, `unfulfilled_demand_units`, and `stockout_observations`. These and `substituted_demand_units` are attributed to the requested product. `sold_units` is attributed to the actual sold product and includes completed orders only. Demand and sales must not be added together. Each demand unit reconciles as requested = fulfilled + unfulfilled; substituted is a subset of fulfilled. The inventory balance remains opening + replenishment - completed sales = closing. Returns are not restocked. See BUSINESS_PROCESS_SIMULATION for timing and abandonment semantics.


## Final Phase 2 update

Additional v2 fields: customers.baseline_propensity is a bounded simulated individual factor; website_activity.prior_experience is the simulated prior-event score and days_since_last_purchase is nullable. Session outcomes become available at the decision time. These are synthetic values.
