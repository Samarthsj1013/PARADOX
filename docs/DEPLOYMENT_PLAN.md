# Deployment plan

Candidate: Cloudflare Pages static frontend, Render free FastAPI service, Neon PostgreSQL metadata and a small approved immutable snapshot packaged in the backend or provisioned as a verified read-only artifact. Ephemeral disk is not durable state. Configure TLS, CORS, secrets, edge abuse controls, backup/export, health checks and rollback; run security, license, quota and end-to-end gates before launch. Nothing has been deployed.

Checked 2026-11-27: Render documents free web-service spin-down after 15 minutes without inbound traffic and pricing lists 512 MB RAM. Cloudflare Pages lists 500 free builds/month, one concurrent build and a 20-minute build timeout. Neon free compute/storage limits and account terms change; verify current terms before use. Free services can sleep, exhaust quotas or change terms; measure actual memory and cold starts. Power BI Desktop is local; hosted sharing can require paid licenses/capacity. See REFERENCES.

Fallback is local Docker/PostgreSQL and a packaged snapshot, or static documentation plus local reproducible demo if public hosting cannot meet security, licensing, resources or zero cost. Static documentation alone is not a working public analytics application. No paid fallback is assumed.
