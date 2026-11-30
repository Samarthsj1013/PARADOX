# UCI Online Retail II

Source: Chen, D. (2012), [Online Retail II](https://archive.ics.uci.edu/dataset/502/online+retail+ii), UCI Machine Learning Repository, [DOI 10.24432/C5CG6D](https://doi.org/10.24432/C5CG6D), CC BY 4.0. Attribution must credit the creator and source, link the license and identify modifications. The official archive URL, retrieval date and SHA-256 are recorded locally with the raw archive; the workbook and archive remain ignored by Git. The authoritative page and license were checked 2026-11-27.

The actual workbook contains two sheets, `Year 2009-2010` (525,461 rows) and `Year 2010-2011` (541,910), each with Invoice, StockCode, Description, Quantity, InvoiceDate, Price, Customer ID and Country. All 1,067,371 rows were ingested. Event range is 2009-12-01 07:45 to 2011-12-09 12:50, source timezone unspecified; currency is GBP, never INR. There are 243,007 missing customer IDs, 4,382 missing descriptions, 22,950 negative-quantity rows and 19,494 invoice rows with cancellation prefix. Negative quantities and cancellation identifiers were retained; these counts are not interchangeable.

| Capability | Status |
|---|---|
| Invoice-line sales, volume, products, country and descriptive trends | Supported with source cleaning/credit conventions |
| Customer repeat analysis | Partial: missing IDs and wholesale behavior affect interpretation |
| Returns/cancellations | Partial: negative quantities and credit notes exist, but matching refunds to original purchases is not guaranteed |
| Gross profit/margin, inventory, marketing spend/CAC/ROI, traffic/conversion, payment failures, delivery | Unsupported: source fields absent; do not fabricate them |
| Causal investigation | Unsupported without additional design and evidence |

Olist remains excluded pending authoritative licensing review. Real and synthetic snapshot types are distinct; no mapping invents absent variables. Workbook content is untrusted; ingestion currently validates sheet headers and file location but is not hardened for arbitrary malicious uploaded XLSX archives and must not be exposed as a public upload service.
