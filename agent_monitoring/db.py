"""Agent Monitoring store — backend router.

Every caller in this codebase (`agent_monitoring/history.py`, `instrumentation.py`,
`api.py`, `agent_core/cli.py`) imports this module and calls `db.get_connection(...)`,
`db.record_run_start(...)`, etc. without knowing which backend is active — the same
config-only-swap pattern `agent_core/cli_config.py::build_llm_client` uses for the
LLMClient protocol. Set AGENT_MONITORING_DB_BACKEND=postgres (plus SUPABASE_DB_URL or
DATABASE_URL) to opt into the Postgres/Supabase backend for a shared/hosted run history;
SQLite (a local file, single-tenant) stays the default, matching Phase B v1's original
scope.
"""

import os

_BACKEND = (os.environ.get("AGENT_MONITORING_DB_BACKEND") or "sqlite").strip().lower()

if _BACKEND == "postgres":
    from agent_monitoring.db_postgres import (  # noqa: F401
        create_approval,
        create_patch_approval,
        get_approval,
        get_connection,
        get_context_snapshot,
        get_run,
        init_db,
        list_approvals,
        list_runs,
        record_run_complete,
        record_run_start,
        resolve_approval,
        save_context_snapshot,
    )
elif _BACKEND == "sqlite":
    from agent_monitoring.db_sqlite import (  # noqa: F401
        DEFAULT_DB_PATH,
        create_approval,
        create_patch_approval,
        get_approval,
        get_connection,
        get_context_snapshot,
        get_run,
        init_db,
        list_approvals,
        list_runs,
        record_run_complete,
        record_run_start,
        resolve_approval,
        resolve_db_path,
        save_context_snapshot,
    )
else:
    raise ValueError(
        f"Unknown AGENT_MONITORING_DB_BACKEND={_BACKEND!r} (expected 'sqlite' or 'postgres')"
    )
