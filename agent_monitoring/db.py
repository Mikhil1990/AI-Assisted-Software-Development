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
        add_org_member,
        cancel_job,
        claim_next_job,
        complete_job,
        create_api_token,
        create_approval,
        create_job,
        create_org,
        create_patch_approval,
        create_repo_connection,
        create_user,
        delete_repo_connection,
        get_api_token_by_hash,
        get_approval,
        get_connection,
        get_context_snapshot,
        get_job,
        get_org,
        get_org_agent_setting,
        get_repo_connection,
        get_run,
        get_stats,
        get_user,
        get_user_by_email,
        get_user_by_oidc_subject,
        init_db,
        is_org_member,
        list_api_tokens,
        list_approvals,
        list_jobs,
        list_org_agent_settings,
        list_org_members,
        list_orgs_for_user,
        list_repo_connections,
        list_runs,
        pause_job,
        record_run_complete,
        record_run_start,
        resolve_approval,
        resume_job,
        revoke_api_token,
        save_context_snapshot,
        set_job_pid,
        set_org_agent_setting,
        touch_api_token,
        update_org_name,
    )
elif _BACKEND == "sqlite":
    from agent_monitoring.db_sqlite import (  # noqa: F401
        DEFAULT_DB_PATH,
        add_org_member,
        cancel_job,
        claim_next_job,
        complete_job,
        create_api_token,
        create_approval,
        create_job,
        create_org,
        create_patch_approval,
        create_repo_connection,
        create_user,
        delete_repo_connection,
        get_api_token_by_hash,
        get_approval,
        get_connection,
        get_context_snapshot,
        get_job,
        get_org,
        get_org_agent_setting,
        get_repo_connection,
        get_run,
        get_stats,
        get_user,
        get_user_by_email,
        get_user_by_oidc_subject,
        init_db,
        is_org_member,
        list_api_tokens,
        list_approvals,
        list_jobs,
        list_org_agent_settings,
        list_org_members,
        list_orgs_for_user,
        list_repo_connections,
        list_runs,
        pause_job,
        record_run_complete,
        record_run_start,
        resolve_approval,
        resolve_db_path,
        resume_job,
        revoke_api_token,
        save_context_snapshot,
        set_job_pid,
        set_org_agent_setting,
        touch_api_token,
        update_org_name,
    )
else:
    raise ValueError(
        f"Unknown AGENT_MONITORING_DB_BACKEND={_BACKEND!r} (expected 'sqlite' or 'postgres')"
    )
