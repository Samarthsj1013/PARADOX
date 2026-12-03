# Phase 5 verification

Status: **PASSED — 25/25 criteria**. The anomaly engine is available locally; four of 13 engines are available and six of 15 phases are approved. Results below distinguish the independent evaluation from prior exploration. This is not a production-readiness claim.

| # | Original acceptance criterion | Status |
|---|---|---|
| 1 | Metric time-series foundation | PASS: bounded daily/weekly/monthly warehouse series, source capabilities, partial periods and supported event-time cutoffs are implemented and tested. |
| 2 | Versioned detector registry | PASS: four versioned definitions expose thresholds, persistence, limitations and bounded reference configuration. |
| 3 | Point detection | PASS: independent constant, zero-baseline and point fixtures pass. |
| 4 | Seasonal detection | PASS: the weekday fixture verifies a recurring pattern and a deviation given sufficient history. |
| 5 | Trend detection | PASS: the sustained-shift fixture verifies persistence. |
| 6 | Change-point detection | PASS: version 1.2 passes independent sustained-shift, noisy-reference and direction-consistency fixtures. |
| 7 | Missing and insufficient evidence | PASS: missing, partial, actual zero and sparse-reference tests pass; scenario outcomes disclose insufficient support. |
| 8 | Chronological leakage | PASS within documented synthetic event-time simulation: per-bucket cutoffs, future order/refund mutations and a later duplicate quality defect are tested; unsupported source and metric configurations remain unavailable. Historical publication and later corrections cannot be reconstructed. |
| 9 | Quality-gate integration | PASS: historical and retrospective gates, dependency scoping, inventory maturity and blocked corruption cases were verified. |
| 10 | Segment detection | PASS: bounded segment grouping and support checks pass; full-baseline East gross sales produced ten supported weekly observations in event-time mode. |
| 11 | Severity | PASS: disclosed within-metric relative-deviation categories handle zero baselines as unknown; they are not probabilities. |
| 12 | Consolidation | PASS: same-day and adjacent same-direction periods consolidate deterministically while retaining detector evidence. |
| 13 | Evidence and provenance | PASS: a typed actual approved-scenario response verifies IDs and versions, detector thresholds, support, severity, source checksums and quality qualifications. |
| 14 | Actual synthetic datasets | PASS: approved test, demo and full baselines were evaluated on the current detector; event-time and segment runs were also exercised. |
| 15 | UCI capabilities | PASS: actual UCI retrospective detection and source-specific capability API were verified; event-time mode is explicitly unavailable. |
| 16 | Controlled scenario evaluation | PASS: a separately frozen, independent three-seed supported cohort evaluated two business disruptions, matched controls, insufficient-history cases and missing/duplicate defects. One-to-one results reproduced byte-for-byte; actual misses and limitations are reported below. |
| 17 | Detection metrics | PASS for honest reporting: fixture metrics and one post hoc scenario match are reported with false alarms, delay and explicit limitations; representative scenario-wide accuracy is not claimed. |
| 18 | No-anomaly and insufficient evidence | PASS: both cases were evaluated; the no-anomaly control produced one false incident over 53 weekly observations in each of 2023 and the previously unused 2024 window, while the sparse daily control had insufficient evidence. These are reported outcomes, not a zero-false-alarm claim. |
| 19 | Snapshot and ground-truth isolation | PASS: registry-approved warehouse access, inaccessible-snapshot API rejection and anomaly runtime isolation tests pass. |
| 20 | Typed API | PASS: typed assessment, capabilities, detector discovery, summary, bounded incidents and incident details have focused API tests. |
| 21 | Frontend | PASS: API-backed preview, capability handling, chart and incident evidence pass unit and isolated live-browser tests. |
| 22 | Performance | PASS: actual synthetic, UCI, chronological and segment timings are recorded, including the 30-second resource bound. |
| 23 | Full regression | PASS: backend 137 passed, one PostgreSQL-dependent skip, 89.46% coverage; Ruff and dependency checks passed. Frontend lint, typecheck, six unit tests, production build and four live browser tests passed. |
| 24 | Documentation | PASS: methodology, API, security, experimental design, implementation status, checkpoint and this matrix describe the implementation, results and limitations. |
| 25 | Registry and Phase 6 | PASS: ingestion, quality, metrics and anomaly are available; nine engines remain planned and Phase 6 has not started. |

An exploratory retrospective screen covered all 18 scenario snapshots with a fixed metric mapping. The missing-record and duplicate-ingestion snapshots were BLOCKED. The no-anomaly control produced 40 incident dates in its first 60 days, indicating substantial false alarms under that exploratory setup. The regional scenarios screened had insufficient support; the delivery metric yielded no incident. These are not final incident-level accuracy metrics. Results were recorded before subsequent consistent minimum-support rules for retrospective rate metrics and must be refreshed in a preregistered evaluation. Precision, recall, F1 and delay remain unmeasured.

Latest exploratory screen after change-point 1.2: cases 1, 3, 5, 9, 15, 16, 17 and 18 had insufficient evidence; 4 and 6 returned no anomaly; 11 and 12 were quality-blocked; 2, 7, 8, 10, 13 and 14 returned incidents. This supersedes the earlier screen and does not establish detection accuracy. Results are saved under experiments/evaluator. Several scenario interventions begin at day zero, so within-scenario chronological analysis has no pre-intervention history; a suitable matched baseline and predeclared evaluator protocol are needed rather than treating every outcome as a true or false positive.

A separate deterministic fixture exercise, with fixed one-to-one incident matching and warm-up excluded from the false-alarm denominator, measured TP 2, FP 3, FN 0; precision 0.40, recall 1.00, F1 0.5714, 4 false-alarm days in 100 monitored negative days, and two zero-day detection delays. One unmatched incident occurred in its control series. These illustrative fixtures do not estimate accuracy on the approved scenarios.

An evaluator-only exploratory match for scenario 15's aggregate conversion shift found TP 1, three unmatched incidents (two inside the intervention window), FN 0, precision 0.25, recall 1.00, F1 0.40, one flagged negative week out of 18 and three-day delay; quality was WARNING. The protocol was defined after inspecting the scenario and output, so these single-case values are not blind or representative. Comprehensive scenario matching remains outstanding.

A separate post-inspection proxy matches temporal direction in seven scenario windows: five matches, 13 unmatched incidents and two unmatched expected windows, yielding proxy precision 0.2778, recall 0.7143 and F1 0.40. The matched delays were 10, 20, 37, 10 and three days. Six interventions start on day zero, so no pre-intervention reference exists in those snapshots; timing and direction alone do not establish that the detector identified the intervention. These are not blind accuracy estimates.

## Independent frozen evaluation

The supported cohort used fresh seeds 82011, 82012 and 82013, with ten normal reference weeks, five intervention weeks and matched same-seed controls. Detector definitions, thresholds, windows and one-to-one matching were frozen before these snapshots were generated. Each regional and payment intervention had all five weekly observations above the 30-observation threshold. The retrospective engine matched all three payment disruptions and missed all three regional declines. All six no-anomaly control assessments returned no anomaly; all six missing/duplicate assessments were quality blocked; and all three seven-week history assessments returned insufficient evidence. A complete rerun was byte-identical.

| Seed | Regional gross sales: control → intervention (INR) | Regional outcome | Card success: control → intervention | Payment outcome |
|---|---:|---|---:|---|
| 82011 | 1,382,599.20 → 804,783.48 | Missed | 87.84% → 31.54% | Matched; 0 days |
| 82012 | 1,682,041.49 → 1,087,979.22 | Missed | 90.57% → 30.50% | Matched; 0 days |
| 82013 | 1,993,641.74 → 1,246,879.48 | Missed | 89.80% → 31.55% | Matched; 0 days |

Aggregate: **TP 3, FP 0, FN 3; precision 1.00, recall 0.50, F1 0.667**. One of 90 eligible negative weeks contained alert evidence (1.11%); it belonged to an incident matched during an intervention and extended beyond it, so the incident-level FP count is zero. Matched delays were 0, 0 and 0 calendar days at weekly resolution. Quality-blocked and insufficient-history assessments were excluded from the TP/FP/FN denominators. These are only six business intervention windows from two synthetic mechanisms, not production accuracy or causal probabilities. Matched seeds do not imply identical trajectories: pre-intervention payment aggregates were identical to controls, while regional aggregates differed by roughly 1–3% across paired snapshots.

An earlier independently seeded cohort (81001–81003) was also frozen and reproduced exactly, yielding TP 3, FP 1, FN 3 and F1 0.60. Its regional intervention weeks all had fewer than 30 orders; the frozen scoring counted those overall no-anomaly assessments as FN, but they were not valid supported detection opportunities. The second cohort was separately frozen with new seeds and greater segment support; no detector thresholds or matching rules changed. Protocols and evaluator-only results are retained under `experiments/evaluator`; prior exploratory results remain separate.

All 30 new experimental snapshots were verified through the approval registry. Their manifests contained no seed, scenario, intervention-control or ground-truth fields; the three existing baseline approvals still opened successfully. This is local application-level isolation, not protection against another process running as the same user.

Final regression: backend **137 passed, one skipped**, 89.46% coverage in 246.86 seconds; the skip requires authenticated PostgreSQL, and the existing Starlette test-client deprecation warning remains. Backend Ruff lint/format and pip check passed. Frontend ESLint, TypeScript, six Vitest tests, production build and four isolated live Playwright tests passed. Docker and authenticated PostgreSQL remain documented environment limitations. The final rerun followed correction of stale registry and smoke-test expectations after the anomaly engine became available.

The existing approved 60-day control matches the Phase 2 report's order, customer, paid-session, failed-payment and cancellation counts. Reproducible warehouse comparisons for 11 scenarios and longer runs for cases 5, 7, 14, 15 and 16 are saved under `experiments/evaluator`. For example, completed orders were 546 in control versus 342 under marketing reduction; on-time delivery was 60.73% versus 0% under the delivery disruption. The daily card-specific recurring-failure assessment had insufficient evidence. These contrasts do not provide prior in-scenario observations to the detector and must not be counted as detector successes.
