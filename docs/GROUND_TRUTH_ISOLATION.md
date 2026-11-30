# Ground-truth isolation — current guardrails

> Historical descriptions below are superseded by the final Phase 2 update at the end of this document and PHASE_2_FINAL_VERIFICATION.

Phase 2B adds a local approval registry, opaque snapshot access, and a static Dockerfile/ignore allowlist test. The registry records a generic validation mode for intentional defects but no intervention labels, seeds or baseline mappings. These controls do not create OS-level isolation; SNAPSHOT_LIFECYCLE describes the trust boundaries.

Runtime-safe synthetic snapshots use opaque UUIDs and ordinary table names; the implemented offline variants write intervention labels, seed and base mapping only to `experiments/evaluator/ground_truth/`, excluded by Git. Runtime manifests omit those fields. The backend source has an AST test against imports from `experiments`; Docker backend build context is `backend/` with an allowlist, excluding evaluator files. A test inspects variant manifests for omitted scenario/base fields. Observable duplicate and orphan findings are not hidden answers.

These are guardrails, not a proven security boundary on a developer workstation: the same OS account can read both directories and dynamic imports or alternate packaging are not exhaustively prevented. Before production, separate operating-system identities and permissions, do not mount or copy evaluator artifacts, enforce runtime filesystem/network restrictions, verify the built image contents and release manifests, and perform negative-access tests. The four currently implemented offline variants do not establish isolation for the 14 unimplemented scenarios.


## Final Phase 2 update

Current process-scenario manifests omit reconstruction seeds, which are kept in evaluator truth. A check opened all 18 scenario snapshots and found no scenario labels, seeds, hidden controls or evaluator paths in their manifests. Thirty-five earlier seed-exposing scenario snapshots were revoked without deletion. Runtime-package inventory and Docker allowlist exclude the evaluator; the same-user local filesystem is not an OS security boundary. Earlier scenario counts above are historical.
