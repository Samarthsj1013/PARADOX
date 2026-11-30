# Dataset strategy

Phase 2 has generated preliminary test/demo/full synthetic baselines and ingested the official UCI workbook. The generation process and its material limitations are in SYNTHETIC_DATA_GENERATION and DATASET_VALIDATION; real-source counts and license are in REAL_WORLD_DATASET. The text below remains the target design where it exceeds current implementation.

The latest baselines are the Phase 2B snapshots in PHASE_2B_VERIFICATION; earlier synthetic snapshots have been revoked. Full generation is intended offline, not on free-tier public compute.

Synthetic targets: full 100,000 orders, 20,000 customers, 1,000 products, two years; public 10,000/3,000/300; test 500/200/50. Counts are targets, not existing data. Record configurable seed, generator version and parameters. India regions, INR and seasonal patterns are modeled assumptions, not demographic claims.

Generate products/customers; daily demand and marketing; sessions and conversion conditional on demand, price, gateway and availability; orders/items; payment attempts/retries; stock depletion/replenishment; shipments; returns/refunds; customer repeat propensity influenced by experience. Enforce temporal and relational constraints. Inject process changes before dependent generation. Keep interventions and oracle outcomes only in a separately permissioned offline evaluator, never in runtime snapshots, manifests, APIs or public images.

UCI Online Retail II is UK invoice-line data: Invoice, StockCode, Description, Quantity, InvoiceDate, Price, Customer ID and Country. It supports sales and customer analysis, but not invented costs, spend, inventory, sessions, attempts or delivery. UCI declares CC BY 4.0; credit the source, license and changes and follow its citation guidance. Validate cancellation and null-ID rules on ingestion.

Olist commonly contains orders, customers, order items, payments, products, sellers, geolocation, reviews and category translation. It can support order, payment and delivery analyses where fields exist; do not invent marketing spend, inventory, product costs or session funnels. Its supplied Kaggle page did not expose readable schema/license in this review: confirm authoritative schema, license, attribution and redistribution rights before use or distribution. Olist has not been downloaded.
