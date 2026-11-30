# Technical decisions

Phase 1 uses an in-memory DuckDB connection only for its connectivity calculation; configured file databases are opened read-only. PostgreSQL is never replaced with SQLite. FastAPI startup remains available without PostgreSQL, while readiness reports the missing dependency. PowerShell scripts use `npm.cmd` to avoid execution-policy changes.

The modular monolith avoids distributed infrastructure. Python 3.12, Pandas, NumPy, SciPy, statsmodels, scikit-learn and NetworkX support analytics; DuckDB/Parquet support immutable snapshots; PostgreSQL/SQLAlchemy store persistent metadata. React, TypeScript, Vite and Plotly provide interactive views; Power BI Desktop, Power Query and DAX provide an independent BI consumer. Pytest, Ruff, Vitest, Playwright and GitHub Actions are planned verification tools. Docker provides portability. Cloudflare Pages, Render and Neon are deployment candidates, subject to limits.

Do not add Redis, Kubernetes, Neo4j, mandatory paid APIs or unnecessary microservices. Open decisions: provider eligibility and quotas, public authentication and distributed abuse protection, statistical calibration after simulations, real-data redistribution rights, and actual delivery scope. Ephemeral disk cannot be authoritative storage. None of these choices is implemented or benchmarked.
