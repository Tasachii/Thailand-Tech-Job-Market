# Analytics warehouse

This dbt project builds a small DuckDB warehouse from the immutable Thailand snapshot. Set `THAI_JOBS_ROOT` to the repository root before running dbt so file resolution does not depend on the shell's current directory.

```bash
export THAI_JOBS_ROOT="$(pwd)"
mkdir -p build
dbt build --project-dir warehouse --profiles-dir warehouse
```

The dashboard-facing tables live in the `marts` schema of `build/market.duckdb`. Technology metrics are literal title mentions. They do not represent skills found in job descriptions.
