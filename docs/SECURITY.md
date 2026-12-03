# Security design

The Phase 5 anomaly engine uses the existing approved-snapshot warehouse, allowlisted metrics and bounded parameters. Scenario truth is read only by offline evaluator code, not runtime anomaly modules; local same-user access remains outside this isolation boundary. The local engine is not an authenticated, multi-tenant or production security boundary.

Phase 2 raw source files and ground truth are local and ignored, not protected against another process running as the same user. No dataset upload/API was enabled. Current import scanning and Docker context restrictions are guardrails only; see GROUND_TRUTH_ISOLATION. Do not expose the preliminary UCI parser to arbitrary untrusted workbooks.

Phase 2B adds local approved-snapshot reads with checksum and revocation enforcement. Approval uses incomplete local validation and is not a security boundary against a same-user process or administrator. The expected-defect approval mechanism is a trusted offline interface requiring later authorization hardening; see SNAPSHOT_LIFECYCLE.

Phase 1 has no authentication, tenant isolation, public upload, business queries or public-deployment abuse protections. It is a local foundation, not production-ready. The sole DuckDB operation is a server-owned parameterized connectivity calculation with external access disabled. CORS allows explicit origins only. These controls do not establish the planned public security architecture.

Public demo defaults to approved synthetic read-only snapshots. No public arbitrary SQL, path, upload, scenario creation or truth access. Use server-owned templates, allowlisted identifiers, bound parameters, strict type/date/cardinality limits and least-privilege read-only principals. DuckDB external filesystem/network access and extension installation must be disabled or sandboxed and tested; identifiers cannot become SQL fragments.

If private upload is later enabled, enforce compressed and decompressed size limits, schema/row/column limits, MIME and magic checks, randomized server paths, no symlinks or traversal, quarantine and atomic publish. Reject archives and executable/formula-bearing formats unless separately secured. Uploads stay disabled until tested. Avoid PII; redact logs, errors and secrets.

Authorize every resource at repository layer by tenant, not merely opaque ID. Public demo uses an isolated tenant and session-scoped run records. Private mode needs authentication, TLS, CSRF protection for cookies, strict CORS, secret management and least privilege. Limit identity/IP requests, concurrent jobs, query count (20), duration (30 seconds), memory and response size; cancel work and return 429/503 under load. In-process rate limits alone do not protect multiple instances: configure provider edge controls before public release.

Evaluator truth is in separately permissioned offline artifacts, never public database, image, logs or reports. Negative tests cover injection, traversal, oversized input, cross-session access, truth access, secrets and resource exhaustion. These protections are requirements, not implemented controls.

## Phase 3 warehouse

DuckDB analytical connections disable external access and expose only server-owned SQL templates with bound values and allowlisted identifiers; configured ingestion has no public upload, connection-string or URL endpoint. The local registry and same-user filesystem are not a production security boundary. Warehouse timers and DuckDB memory limits do not bound registry hashing or all Arrow/process allocations. See WAREHOUSE_ARCHITECTURE and PHASE_3_CHECKPOINT for current verification limits.

## Quality assessment boundaries

Quality calls open approved snapshots through the warehouse and expose no arbitrary SQL or paths. DuckDB restrictions, registry-hashing and Arrow-memory boundaries, and same-user filesystem limitations are described in DATA_QUALITY_ENGINE. Offline evaluator data is not a runtime dependency.
