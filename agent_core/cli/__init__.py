"""`agent_core.cli` — the `agent-cli` command surface.

Was a single 5,028-line `agent_core/cli.py`; split into this package on 2026-09-04
(ADR 0088). The import path is the seam: `agent_core.cli:main`, every `cmd_*`, the
module-level helpers tests reach for, and `agent_core.cli.monitoring_db` all resolve
here exactly as before. New code should import from the owning submodule
(`agent_core.cli.impact`, …); this file exists for backward compatibility."""
from agent_core.cli_config import build_llm_client, config_has_credentials, load_config
from agent_monitoring import db as monitoring_db

from agent_core.cli import (  # noqa: F401 - submodules exposed as `agent_core.cli.<name>`
    audit,
    correct,
    docs_ops,
    dossier,
    impact,
    infra,
    jobs,
    native,
    onboard,
    pipeline,
    plan_build,
    reporting,
    review,
    webhook,
)
from agent_core.cli._common import _extract_ticket_marker, _spool_lines
from agent_core.cli._main import main
from agent_core.cli.onboard import ONBOARDING_STATE_SPOOL_PATH, _run_materialize_sandboxed
from agent_core.cli.plan_build import FeatureBuildAgent, _ticket_to_request_text
from agent_core.cli.reporting import derive_and_report_baseline_section

from agent_core.cli.review import cmd_review
from agent_core.cli.onboard import cmd_onboard_repo, cmd_onboard_materialize_worker, cmd_import_product
from agent_core.cli.dossier import cmd_open_dossier, cmd_auto_persona_decision
from agent_core.cli.impact import cmd_impact, cmd_impact_pr, cmd_impact_pr_publish
from agent_core.cli.audit import cmd_audit
from agent_core.cli.infra import cmd_infra_audit, cmd_infra_propose, cmd_infra_verify
from agent_core.cli.pipeline import cmd_pipeline_audit, cmd_pipeline_rerun_proposal, cmd_pipeline_author, cmd_sre_digest
from agent_core.cli.correct import cmd_correct
from agent_core.cli.plan_build import cmd_plan, cmd_build
from agent_core.cli.native import cmd_context, cmd_plan_context, cmd_apply_patch
from agent_core.cli.reporting import cmd_report_run, cmd_report_baseline, cmd_report_docs_mirror
from agent_core.cli.docs_ops import cmd_propose_guardrail, cmd_sync_docs, cmd_index_docs, cmd_materialize_session_digests, cmd_write_session_digest
from agent_core.cli.jobs import cmd_eval, cmd_enqueue, cmd_reindex_push, cmd_jobs, cmd_schedules, cmd_worker, cmd_serve, cmd_doctor
from agent_core.cli.webhook import cmd_package_webhook
from agent_core.cli.skills import cmd_compile_skills

__all__ = [
    "main", "monitoring_db", "build_llm_client", "config_has_credentials", "load_config",
    "FeatureBuildAgent", "ONBOARDING_STATE_SPOOL_PATH", "_run_materialize_sandboxed",
    "derive_and_report_baseline_section", "_extract_ticket_marker", "_spool_lines",
    "_ticket_to_request_text",
    'cmd_review', 'cmd_onboard_repo', 'cmd_onboard_materialize_worker', 'cmd_import_product', 'cmd_open_dossier', 'cmd_auto_persona_decision', 'cmd_impact', 'cmd_impact_pr', 'cmd_impact_pr_publish', 'cmd_audit', 'cmd_infra_audit', 'cmd_infra_propose', 'cmd_infra_verify', 'cmd_pipeline_audit', 'cmd_pipeline_rerun_proposal', 'cmd_pipeline_author', 'cmd_sre_digest', 'cmd_correct', 'cmd_plan', 'cmd_build', 'cmd_context', 'cmd_plan_context', 'cmd_apply_patch', 'cmd_report_run', 'cmd_report_baseline', 'cmd_report_docs_mirror', 'cmd_propose_guardrail', 'cmd_sync_docs', 'cmd_index_docs', 'cmd_materialize_session_digests', 'cmd_write_session_digest', 'cmd_eval', 'cmd_enqueue', 'cmd_reindex_push', 'cmd_jobs', 'cmd_schedules', 'cmd_worker', 'cmd_serve', 'cmd_doctor', 'cmd_package_webhook', 'cmd_compile_skills',
]
