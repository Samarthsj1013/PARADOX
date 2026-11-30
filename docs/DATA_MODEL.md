# Data model v1

Phase 2 implements preliminary synthetic tables as described in DATA_DICTIONARY; not every constraint below is enforced yet. Returns and shipments may extend beyond the order-date window. The real UCI source has a separate invoice-line schema and GBP currency, not these synthetic tables.

Phase 2B adds order-level discount, item-level/allocated discount columns, and inventory opening, replenishment, sold, closing and substituted-demand columns. See BUSINESS_PROCESS_SIMULATION for the actual partial implementation.

IDs UUID; timestamps UTC `TIMESTAMPTZ`; business dates Asia/Kolkata; money `DECIMAL(18,2)` INR; quantities nonnegative integers. Each table includes snapshot_id and available_at. All IDs are non-null, PKs unique, FKs valid within snapshot, and event time precedes availability except explicitly documented late reporting. Queries use half-open windows and as-of availability. Cross-row checks execute at staging. Dimensions reflect values at event time.

| Table / grain | Primary key, fields and relationships |
|---|---|
| Customers / customer | customer_id; created_at, acquisition_channel, region, segment; 1:N orders and sessions |
| Products / product | product_id; category, list_price, unit_cost, created_at; nonnegative prices; 1:N items and inventory |
| Orders / order | order_id; customer_id FK, ordered_at, status, region, channel; status placed/cancelled/completed; 1:N lines, payments, shipments |
| Order items / line | (order_id,line_no); product_id FK, quantity > 0, unit_price, unit_cost, discount; discount within extended price; 1:N returns |
| Payments / attempt | payment_id; order_id FK, attempted_at, gateway, status success/failed, amount ≥ 0; retries are separate attempts |
| Inventory / product-region-day | (product_id,region,day); product_id FK, available_units ≥ 0; missing row means unknown |
| Marketing / channel-region-day | (channel,region,day); spend ≥ 0, impressions ≥ 0; no order FK |
| Website activity / session | session_id; nullable customer_id FK, started_at, region, channel, nullable converted_order_id FK; unique non-null converted order |
| Logistics / shipment | shipment_id; order_id FK, shipped_at, promised_at, nullable delivered_at; delivery not before shipment |
| Returns / return line | return_id; (order_id,line_no) FK, returned_at, quantity, refund_amount; summed quantities ≤ purchased and refund ≤ paid line value |

Aggregate items to order first; independently aggregate payments, returns and logistics before joining. Aggregate marketing separately to day/channel/region. Never join raw one-to-many facts together. Rate metrics aggregate numerator and denominator separately. Nullable customer/session and undelivered timestamps are explicit; mutable customer attributes require effective-dated history or event snapshots.

## Phase 2C.2 schema v2

No table was added. Session-grain purchase attempt and inventory outcome fields and product-region-day requested, allocated, substituted, unfulfilled and stockout fields are defined in DATA_DICTIONARY. Substitution and demand are attributed to the requested SKU; completed outflow is attributed to the actual SKU. Schema-v2 publication and persisted approval require the demand fields and verify demand accounting; v1 snapshots retain their prior schema. Inventory is evaluated in session order, not from end-of-day totals.


## Final Phase 2 update

The current synthetic schema is v2. Customers include an individual baseline propensity; sessions include prior experience and elapsed days since prior completed purchase where available. Experience changes only when payment, delivery or return events have occurred. See PHASE_2_FINAL_VERIFICATION.

## Phase 3 warehouse

The actual staging, dimension and fact view grains and permitted joins are in DIMENSIONAL_MODEL. No source records are silently repaired or new customer identifiers invented.
