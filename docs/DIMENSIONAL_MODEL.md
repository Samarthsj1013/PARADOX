# Dimensional model

The synthetic warehouse exposes source-grain views; no slowly changing dimension history is invented. Keys and cardinalities are inherited from the approved snapshot validation. A customer has many orders and sessions; a product has many item and inventory records; an order has many items, payment attempts and shipments; an order line has many return records.

| Relation | Grain / key | Allowed relationship |
|---|---|---|
| dim_date | calendar day; day | ISO weeks start Monday; synthetic reporting timezone Asia/Kolkata |
| dim_customer | customer; customer_id | one to many orders and known-customer sessions |
| dim_product | product; product_id | one to many order lines and product-region-days |
| dim_category, dim_region, dim_segment, dim_channel, dim_payment_method | distinct category / region / segment / channel / gateway | attributes, not historical dimensions |
| fact_orders | order; order_id | customer and regional/channel attributes |
| fact_order_items | order line; (order_id,line_no) | order and product; revenue grain |
| fact_payments | payment attempt; payment_id | order; retries are separate attempts |
| fact_inventory | product-region-day; (product_id,region,day) | product and region; not a sales fact |
| fact_marketing | channel-region-day; (channel,region,day) | aggregate marketing fact; no order attribution |
| fact_website_activity | session; session_id | optional customer and optional converted order |
| fact_logistics | shipment; shipment_id | order; deliveries may be pending |
| fact_returns | return line; return_id | (order_id,line_no); partial returns possible |
| UCI fact_transactions | source sheet and row | invoice-line records in source schema; no invented payment, inventory or delivery facts |

Revenue, payments, returns and marketing are aggregated independently before comparison; raw many-to-many fact joins are not permitted. Product and category order counts are distinct within each group and cannot be summed across groups when baskets span products. UCI customer identifiers are not filled in when missing.
