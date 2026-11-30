# Metric definitions v1

These definitions remain planned, not implemented. UCI Online Retail II is GBP invoice-line data and lacks many required source fields; REAL_WORLD_DATASET gives the explicit capability limits. Never treat missing fields as synthetic facts.

The current stockout input is `available_units = opening_units + replenished_units`, before daily sales; `closing_units` is separately recorded. Changing the metric to use closing stock requires a new metric version.

Canonical versioned SQL views will use half-open [start,end) business-day windows in Asia/Kolkata, constrained by `available_at <= as_of`. Eligible orders are non-cancelled orders placed in window; eligible lines belong to them. `line_value = quantity * unit_price - discount`. Sum over a known empty set is zero, but missing/failed source is NULL. `safe_div(a,b) = a / NULLIF(b,0)` with a null reason; aggregate numerators and denominators before division. Currency is INR. Independently pre-aggregate facts as in DATA_MODEL; report denominators and provenance.

| Metric | SQL-equivalent formula and event/window |
|---|---|
| Gross sales | SUM(line_value) for eligible lines by order date, before returns |
| Net revenue | gross sales by order date minus SUM(refund_amount) by return date in window; period flow, not cohort restatement |
| Gross profit | net revenue minus SUM(quantity*unit_cost) on eligible order date plus returned-unit cost on return date; assumes sellable recovery |
| Gross margin | gross profit / NULLIF(net revenue,0); negative revenue is possible and interpretation flagged |
| Order volume | COUNT(DISTINCT eligible order_id), order date |
| Average order value | gross sales / order volume; pre-refund |
| Conversion rate | distinct sessions linked to eligible orders / distinct sessions, by session start date, link available as of cutoff |
| Payment success rate | successful attempts / all attempts by attempt date, including retries |
| Return rate | units returned within 30 days / purchased units for orders in window with a complete 30-day follow-up; immature cohort NULL |
| Customer retention | distinct customers with eligible orders in both current and immediately preceding equal-length window / distinct customers in preceding window |
| Customer churn | 1 − retention for same cohort; operational inactivity, not permanent loss |
| Customer acquisition cost | total marketing spend / customers whose first eligible order occurs in window; unallocated aggregate |
| Marketing ROI | (net revenue − marketing spend) / marketing spend, same scope/window; descriptive revenue-to-spend proxy, not profit or causal attribution |
| Stockout rate | product-region-day rows with zero units / observed product-region-day rows; missing expected observations raise quality flag |
| On-time delivery rate | orders with all shipments delivered by promise / orders with at least one shipment and all delivered, by completion date; overdue undelivered reported separately |

Cancelled orders are excluded from order-based metrics; refunds follow their event date. Missing values are never silently treated as zero; negative period net revenue is valid. Reconcile SQL with fixtures and Power BI measures. Change metric version when semantics change.


## Final Phase 2 update

Phase 2 verification uses descriptive aggregates solely for generator acceptance; it does not implement the planned business metric engine or establish real-world causal attribution. Canonical definitions remain design contracts for Phase 3.

## Phase 3 implementation

The metric registry and SQL calculations are implemented; see SQL_ANALYTICS and PHASE_3_VERIFICATION. Conversion counts session-linked placed orders including subsequently cancelled orders, preserving the Phase 2 placement definition; this clarifies the earlier non-cancelled numerator wording. Marketing ROI is unavailable without incremental profit evidence; the historical descriptive revenue-to-spend proxy is not represented as causal ROI. Other formulas remain as documented above.

The conversion placement definition is version 2.0 because it includes orders subsequently cancelled; the earlier v1 text used non-cancelled eligible orders. Marketing ROI is version 2.0 and requires incremental profit evidence; the earlier v1 revenue-minus-spend proxy is not presented as causal ROI. Other implemented definitions retain version 1.0.

## Quality reliability

Metric values remain separate from quality gates. The gate evaluates source capabilities, required fields and relevant observations within the full snapshot; it does not establish segment-specific or event-window-specific reliability. See DATA_QUALITY_ENGINE.
