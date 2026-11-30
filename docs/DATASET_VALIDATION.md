# Dataset validation — partial implementation

> Historical descriptions below are superseded by the final Phase 2 update at the end of this document and PHASE_2_FINAL_VERIFICATION.

Phase 2B adds checks for stock balance, continuity and reconciliation of completed order lines to sold units, plus preliminary stable rule IDs and affected counts where measured. Snapshot access uses the local approval registry described in SNAPSHOT_LIFECYCLE. The rule framework remains incomplete; null counts in a finding mean the affected count was not measured.

The validator checks required field presence, key nulls and duplicates, selected foreign keys, basic numeric constraints, completed-order payment success, payment totals against order lines, return amounts and quantities, ordering of selected timestamps, shipment/order status, session references, region domain, and product-region-day stock availability via an actual DuckDB join. It reports all observed issues and publication fails on any issue. Offline corruption variants bypass clean publication only deliberately; they preserve and report injected problems.

`app.datasets.audit` verifies file SHA-256 values, rereads Parquet and runs validation, with optional row/column counts, missingness, primary-key duplicate/unique counts, selected numeric and categorical distributions, date coverage and a DuckDB order count. It checks the local revocation list before reading. This is a preliminary validator, not the data quality intelligence engine: not all declared types, domains, multi-shipment semantics, temporal leakage conditions and causal relationships are checked. Generation-stage validation operates on Pandas values, while persisted currency columns use decimal; validation of stored values is also exercised by audit. Financial comparisons currently use a small floating tolerance during validation.

The first generator revision had an int8 overflow in region arithmetic. Eight previous baseline/variant snapshot IDs were revoked in the local `data/processed/revoked.json`; they were neither deleted nor changed. No server currently reads snapshots; future snapshot consumers must enforce a secure, durable revocation/approval mechanism rather than trusting this local file. The corrected snapshots were regenerated and checked with DuckDB; see PHASE_2_VERIFICATION.


## Final Phase 2 update

Current rule version is 2-final-rules-20261128d. Publication and registry approval check keys, foreign keys, required nullable-column presence, numeric types, domains, chronology, session identity, customer acquisition, payment outcomes, allocated discounts, inventory conservation and demand, and returns including a proportional partial-refund bound. Earlier rule versions require revalidation. Intentional missing/duplicate observations use narrowly scoped exception approval; unexpected defects fail.
