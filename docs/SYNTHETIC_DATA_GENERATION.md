# Synthetic dataset generation — in progress

> Historical descriptions below are superseded by the final Phase 2 update at the end of this document and PHASE_2_FINAL_VERIFICATION.

Phase 2B replaces single-line baskets and the static availability pattern with multiple lines, allocated discounts and a conserved stock ledger. The previous Phase 2 observations in this document are historical where they conflict; see BUSINESS_PROCESS_SIMULATION and PHASE_2B_VERIFICATION for current behavior and remaining gaps.

The fictional business uses four Indian regions, three channels, three segments and four product categories. Default seed is 20261127; configured order dates cover local business days 2023-01-01 through 2024-12-31, with a half-open end of 2025-01-01. Event timestamps are UTC, business dates use Asia/Kolkata, and stored monetary columns are Parquet decimal128(18,2) INR. Simulated shipment and return dates may extend beyond the order window. No names, contact details, credentials, or actual people are generated.

Daily seasonal and noisy demand weights affect order timing and marketing spend; customers have heterogeneous repeat propensities and loyal customers are more likely to be selected. Products have variable prices/costs and lower-priced products are sampled more frequently. Orders use product-region-day availability, failed payments and retries determine cancellation, and delayed delivery raises return propensity probabilistically. Session and marketing data are synthetic. These are simulation assumptions, not empirical causal claims.

Important gaps: the generator currently creates orders first and constructs linked sessions afterward; marketing and session traffic share a seasonal driver rather than implementing an acquisition/conversion funnel. Customer creation precedes the simulated window and repeat propensity does not yet update from delivery experience. There are no city-level attributes. This is not yet the requested complete interconnected business process.

Use `python -m app.datasets.cli --profile test|demo|full` from `backend` with the workspace virtual environment; `--seed`, `--start`, `--end`, `--orders`, `--customers`, and `--products` override defaults within configured bounds. Snapshot publication uses opaque IDs, a temporary staging directory, checksums and atomic rename. Identical seeds/configurations yield identical logical tables before per-publication snapshot IDs; random snapshot IDs, generated timestamps and Parquet metadata make binary identity neither promised nor required. No existing snapshot is automatically deleted. Windows peak process working set is recorded for newly generated snapshots; it is process-wide, not incremental generator memory.


## Final Phase 2 update

Current generation uses campaign-driven sessions, chronological customer and inventory decisions, payment, delivery and return feedback, and daily target conditioning for baseline order counts. Noncalibrated interventions allow volumes to change. See PHASE_2_FINAL_VERIFICATION for profile counts and resource measurements.

The full clean-baseline profile uses 100 opening units and a 100-unit replenishment ceiling per product and region. Test and demo profiles use 12. Explicit scenario controls retain their own stock settings, so interventions are not forced to the clean baseline order volume.
