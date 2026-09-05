"""agent-cli open-dossier and auto-persona-decision (unit S6, ADR 0053)."""
import argparse
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import List, Optional, Tuple

from agent_core.context.context_bus import ContextBus, FeatureSpecBuildApproval, PolicyGuardrailCandidate
from agent_core.models.providers import create_config_from_dict
from agent_core.agents.product_understanding import ProductUnderstandingAgent
from agent_core.agents.change_impact import ChangeImpactAnalysisAgent
from agent_core.agents.incident_learning import IncidentLearningAgent
from agent_core.agents.code_correction import CodeCorrectionAgent, apply_and_propose_patch
from agent_core.agents.feature_planning import FeaturePlanningAgent
from agent_core.agents.feature_build import FeatureBuildAgent
from agent_core.agents.pr_review import PRReviewAgent
from agent_core.agents.onboarding import RepoOnboarder, RepoOnboarderError
from agent_core.agents.audit import ArchitectureAuditAgent
from agent_core.agents.infra_audit import InfraDigestAgent
from agent_core.agents.infrastructure import InfrastructureAgent
from agent_core.audit import run_deterministic_pass
from agent_core.infra_audit import (
    discover_bicep_files,
    run_live_drift_check,
    run_live_inventory,
    run_template_parsing,
)
from agent_core.models.tenant import (
    AwsEnvironment,
    AzureEnvironment,
    GcpEnvironment,
    TenantEnvironment,
)
from agent_core.context.codebase_map import CodebaseMap
from agent_core.integrations.github_pr import (
    fetch_pr_diff,
    parse_pr_url,
    resolve_local_repo_path,
)
from agent_core.git_context import format_no_diff_help, resolve_impact_diff
from agent_core import git_credentials
from agent_core.git_redaction import redact_git_output
from agent_core.cli_config import build_llm_client, config_has_credentials, load_config, resolve_sandbox_config, truncate_diff
from agent_monitoring import db as monitoring_db
from agent_monitoring.instrumentation import finish_run_record, start_run_record

from agent_core.cli._common import *  # noqa: F401,F403 - shared helpers (ADR 0088)
from agent_core.cli.reporting import derive_and_report_baseline_section


def _derive_dossier_baseline_section(
    section: str,
    doc: dict,
    *,
    clone_dir: Path,
    repo_connection_id: str,
    produced_by: str,
    structural_paths: Optional[list] = None,
) -> None:
    """Best-effort baseline derivation for a dossier/PR section (unit D1 `tasks/02` step
    6b, ADR 0048). `cmd_open_dossier` has already hard-failed without a model, so
    credentials are present; a drafting or transport failure here is logged, not fatal
    to opening the dossier — the input-gated fail-open spool is the retry mechanism."""
    try:
        llm_client = build_llm_client(load_config(clone_dir, agent="baseline_deriver"))
        derive_and_report_baseline_section(
            section,
            doc,
            llm_client=llm_client,
            repo_connection_id=repo_connection_id,
            produced_by=produced_by,
            structural_paths=structural_paths,
        )
    except Exception as exc:  # noqa: BLE001 - baseline derivation must not break dossier open
        logger.warning(
            "Baseline section %s derivation skipped during dossier open: %s", section, exc
        )


def cmd_open_dossier(args: argparse.Namespace) -> int:
    """Open a Feature Dossier (phase-d/06 task 02, D5/ADR 0022): ephemeral-clone the repo
    (D1/D2 — no durable server copy, regenerated fresh each time, matching
    `RepoOnboarder`), run Product Understanding always, and — only when a PR is given —
    Incident Learning + Change Impact Analysis against its diff, exactly the sequence
    `cmd_impact` already runs (Before-you-start #6: reuse the agents' entry points,
    don't reimplement them). Section 10 (Feature Build test-run evidence) is never
    re-run: Feature Build's own entry point (`agent-cli build`) requires an approved
    Task File and is invoked by the normal six-agent loop elsewhere; this only looks up
    a prior successful `build` run for the same PR. A repo with no PR yet still opens,
    with sections 11/10 left in a real "waiting for a PR" partial state (Before-you-
    start #7) rather than erroring.
    """
    org_id = args.org_id
    dossier_id = args.dossier_id
    pr_url = args.pr_url

    def get_state() -> dict:
        conn = monitoring_db.get_connection()
        try:
            return json.loads(monitoring_db.get_dossier(conn, org_id, dossier_id)["sections_json"])
        finally:
            conn.close()

    def persist_state(state: dict) -> None:
        conn = monitoring_db.get_connection()
        try:
            monitoring_db.update_dossier_sections(conn, org_id, dossier_id, state)
        finally:
            conn.close()

    state = get_state()
    onboarder = RepoOnboarder()
    clone_dir = Path(tempfile.mkdtemp(prefix="dossier-clone-"))
    home_override = Path(tempfile.mkdtemp(prefix="dossier-home-"))
    try:
        try:
            onboarder._clone(args.repo_url, clone_dir)
            onboarder._generate_map(clone_dir, args.scan_root, home_override)
        except Exception as exc:
            state = {k: "error" for k in state}
            persist_state(state)
            print(f"error: {redact_git_output(str(exc))}", file=sys.stderr)
            return 1

        modified_files: List[str] = []
        diff = ""
        pr_number = 0
        repo_label = args.repo_url
        if pr_url:
            pr_ref = parse_pr_url(pr_url)
            diff, modified_files, _pr_metadata = fetch_pr_diff(pr_ref, repo_path=clone_dir)
            diff = truncate_diff(diff)
            pr_number = pr_ref.number
            repo_label = pr_ref.full_name

        context = ContextBus(
            git_diff=diff,
            modified_files=modified_files,
            metadata={"repo_root": str(clone_dir)},
        )

        # Product Understanding is deterministic (no LLM call) — safe to run even with
        # zero modified files, drafting sections 01/03/12 against the repo as a whole.
        ProductUnderstandingAgent().execute(context)
        state["01"] = "pending_review"
        state["03"] = "pending_review"
        state["12"] = "pending_review"
        persist_state(state)

        run_record = start_run_record(
            tenant_id=org_id,
            repo=repo_label,
            pr_number=pr_number,
            action="open-dossier",
            initiated_by=_resolve_initiated_by(args, clone_dir),
        )
        conn = monitoring_db.get_connection()
        try:
            monitoring_db.set_dossier_primary_run_id(conn, org_id, dossier_id, run_record.run_id)
            # Spec 09 task 03 (D8 / ADR 0049): link this run to the dossier's bound
            # session so its digest is drawn from the run's ContextBus. A v1 session
            # spans one or two runs; a missing session (dossier opened before task 03)
            # is a no-op.
            _session = monitoring_db.get_session_by_dossier_id(conn, org_id, dossier_id)
            if _session:
                monitoring_db.add_run_to_session(conn, _session["id"], run_record.run_id)
        finally:
            conn.close()

        if not modified_files:
            state["11"] = "waiting_for_pr"
            state["10"] = "waiting_for_pr"
            persist_state(state)
            finish_run_record(
                run_record.run_id, status="succeeded", context=context,
                report="No PR given: sections 01/03/12 drafted against the repo as a whole; 11/10 waiting for a PR.",
            )
            _open_dossier_scope_and_spec_gates(org_id, run_record.run_id)
            print(json.dumps({"dossier_id": dossier_id, "run_id": run_record.run_id, "sections": state}, indent=2))
            return 0

        IncidentLearningAgent().execute(context)

        config = load_config(clone_dir)
        if not config_has_credentials(config):
            state["11"] = "error"
            persist_state(state)
            finish_run_record(run_record.run_id, status="failed", context=context, error="LLM API key not found")
            print("Error: LLM API key not found in environment or config files.", file=sys.stderr)
            return 1

        cia_agent = ChangeImpactAnalysisAgent(build_llm_client(load_config(clone_dir, agent="change_impact")))
        cia_agent.execute(context)
        state["11"] = "pending_review"
        persist_state(state)

        # Unit D1 (tasks/02 step 6b): capture section 11 into the Product Architecture
        # Baseline from the Change Impact + Incident Learning output this run already
        # produced — assembled into a deterministic input document, then the input-gated
        # BaselineDeriver. Lands `observed`. Not a re-invocation of either agent.
        from agent_core.baseline_deriver import assemble_input_document, structural_artifacts

        # unit D8 (ADR 0094 §2): the dossier is product-scoped and no longer carries a
        # `repo_connection_id`. The connection is now passed explicitly (`--connection-id`,
        # set by `api_open_dossier`) and used only as the 404 auth check on the 11/10
        # baseline ingest — the section rows themselves are product-scoped (unit D8
        # `tasks/01`). Fall back to matching `--repo-url` for a direct CLI invocation.
        repo_connection_id = getattr(args, "connection_id", None)
        if not repo_connection_id:
            conn = monitoring_db.get_connection()
            try:
                repo_connection_id = next(
                    (
                        c["id"]
                        for c in monitoring_db.list_repo_connections(conn, org_id)
                        if c.get("remote_url") == args.repo_url
                    ),
                    None,
                )
            finally:
                conn.close()

        if repo_connection_id:
            _blast = (
                context.product_understanding.blast_radius_score
                if context.product_understanding
                else None
            )
            _kw_11 = dict(
                change_impact={
                    "report": context.change_impact_report or "",
                    "blast_radius_score": _blast.model_dump() if _blast else {},
                },
                incident_records=[r.model_dump() for r in context.past_incidents],
            )
            doc_11 = assemble_input_document("11", **_kw_11)
            _derive_dossier_baseline_section(
                "11",
                doc_11,
                clone_dir=clone_dir,
                repo_connection_id=repo_connection_id,
                produced_by="baseline-deriver:change-impact+incident-learning",
                structural_paths=structural_artifacts("11", **_kw_11),
            )

        # Section 10's evidence: an existing, successful Feature Build run against this
        # same PR — never re-invoked here (Before-you-start #6). Best-effort match on
        # (org, action='build', pr_number): `runs.repo` isn't a consistent identifier
        # across call sites (cmd_build stores just the clone dirname), so pr_number is
        # the only reliable join key available without a schema change.
        conn = monitoring_db.get_connection()
        try:
            build_runs = [
                r for r in monitoring_db.list_runs(conn, org_id, status="succeeded", limit=200)
                if r.get("action") == "build" and r.get("pr_number") == pr_number
            ]
        finally:
            conn.close()
        state["10"] = "pending_review" if build_runs else "waiting_for_build"
        persist_state(state)

        # Unit D1 (tasks/02 step 6b): section 10 from the matched Feature Build run's
        # test-run evidence — never re-invoking Feature Build (Before-you-start #6).
        if repo_connection_id and build_runs:
            _ev = build_runs[0]
            _kw_10 = dict(
                feature_build_evidence={
                    "run_id": _ev.get("run_id"),
                    "status": _ev.get("status"),
                    "report": _ev.get("report") or "",
                    "pr_number": _ev.get("pr_number"),
                },
            )
            doc_10 = assemble_input_document("10", **_kw_10)
            _derive_dossier_baseline_section(
                "10",
                doc_10,
                clone_dir=clone_dir,
                repo_connection_id=repo_connection_id,
                produced_by="baseline-deriver:feature-build",
                structural_paths=structural_artifacts("10", **_kw_10),
            )

        report = context.change_impact_report or "No change impact report generated."
        finish_run_record(run_record.run_id, status="succeeded", context=context, report=report)

        _open_dossier_scope_and_spec_gates(org_id, run_record.run_id)
        if build_runs:
            conn = monitoring_db.get_connection()
            try:
                dossier = monitoring_db.get_dossier_by_run_id(conn, org_id, run_record.run_id)
                claims = json.loads(dossier["claims_json"] or "{}") if dossier else {}
                tc_id = monitoring_db.create_approval(
                    conn, run_record.run_id, "test_coverage", pr_url,
                    persona="qa_test_owner", assigned_to=claims.get("qa_test_owner"),
                )
                _enqueue_auto_decision_if_delegated(conn, org_id, dossier, "qa_test_owner", tc_id)
            finally:
                conn.close()

        print(json.dumps({"dossier_id": dossier_id, "run_id": run_record.run_id, "sections": state}, indent=2))
        return 0
    finally:
        shutil.rmtree(clone_dir, ignore_errors=True)
        shutil.rmtree(home_override, ignore_errors=True)


def _open_dossier_scope_and_spec_gates(org_id: str, run_id: str) -> None:
    """The two gates always opened once Product Understanding has drafted 01/03
    (Before-you-start #3): `feature_scope` (Business Stakeholder ratifies 01 at open —
    D5's "bookending") and `feature_spec` (Product Manager ratifies 01 & 03).

    `assigned_to` (phase-b/14) is resolved from any persona already claimed on the
    dossier; normally nothing is claimed yet at open, so both start NULL and are
    backfilled by `POST /api/dossiers/{id}/claim` (Review Note 3)."""
    conn = monitoring_db.get_connection()
    try:
        dossier = monitoring_db.get_dossier_by_run_id(conn, org_id, run_id)
        claims = json.loads(dossier["claims_json"] or "{}") if dossier else {}
        scope_id = monitoring_db.create_approval(
            conn, run_id, "feature_scope", None,
            persona="business_stakeholder", assigned_to=claims.get("business_stakeholder"),
        )
        spec_id = monitoring_db.create_approval(
            conn, run_id, "feature_spec", None,
            persona="product_manager", assigned_to=claims.get("product_manager"),
        )
        _enqueue_auto_decision_if_delegated(conn, org_id, dossier, "business_stakeholder", scope_id)
        _enqueue_auto_decision_if_delegated(conn, org_id, dossier, "product_manager", spec_id)
    finally:
        conn.close()


def _dossier_claims(conn, org_id: str, run_id: str) -> dict:
    """The `{persona: user_id}` claim map for the dossier owning `run_id`, or `{}`."""
    dossier = monitoring_db.get_dossier_by_run_id(conn, org_id, run_id)
    if not dossier:
        return {}
    return json.loads(dossier["claims_json"] or "{}")


def _enqueue_auto_decision_if_delegated(conn, org_id: str, dossier: Optional[dict], persona: str, approval_id: str) -> None:
    """unit S6 task 02 trigger 2: after a dossier gate's `create_approval`, if that
    persona is on auto for the dossier, enqueue one `auto-persona-decision` job. Shares
    the shape of `agent_monitoring.api._enqueue_auto_persona_decision` — a covered gate
    that opens under an active delegation is resolved from a model recommendation, not
    left waiting for a human who is not coming (ADR 0053 §4)."""
    if not dossier:
        return
    delegated = {d["persona"] for d in monitoring_db.list_persona_delegations(conn, dossier["id"])}
    if persona not in delegated:
        return
    monitoring_db.create_job(
        conn, org_id, action="auto-persona-decision",
        args_json=json.dumps({"argv": [
            "--dossier-id", dossier["id"], "--persona", persona,
            "--org-id", org_id, "--approval-id", approval_id,
        ]}),
        initiated_by="auto-delegation",
    )


# --- unit S6: admin-enabled auto persona coverage (ADR 0053 §4) --------------

_AUTO_PERSONA_GATE_SECTIONS = {
    "feature_scope": ("01",),
    "feature_spec": ("01", "03"),
    "test_coverage": ("10",),
}

_AUTO_PERSONA_MANDATE = {
    "business_stakeholder": (
        "the Business Stakeholder — owns whether the feature's scope and intent are worth "
        "building and match what the business asked for"
    ),
    "product_manager": (
        "the Product Manager — owns whether the feature spec is complete, coherent, and "
        "implementable as written"
    ),
    "qa_test_owner": (
        "the QA / Test Owner — owns whether the test coverage evidence is sufficient for "
        "this change to ship"
    ),
}

_AUTO_PERSONA_PROMPT = """You are standing in for {mandate}.

An org admin has delegated this one ratification decision to you in advance, on this one
feature. Read the dossier context below and decide whether to APPROVE or REJECT the
{gate} gate.

Reply with exactly one line `VERDICT: APPROVE` or `VERDICT: REJECT`, then one short
paragraph of rationale. If the context is too thin to decide, REJECT — never guess.

--- DOSSIER CONTEXT ---
{context}
--- END CONTEXT ---
"""


def _auto_persona_gate_context(conn, org_id: str, dossier: dict, approval: dict) -> str:
    from agent_core.ontology import CURRENT_ONTOLOGY_VERSION

    sections = _AUTO_PERSONA_GATE_SECTIONS.get(approval["type"], ())
    parts: List[str] = []
    if sections:
        org = monitoring_db.get_org(conn, org_id)
        # `baseline_sections` is product-scoped (unit D8, ADR 0092 §1) — the dossier's
        # own `repo_connection_id` no longer keys it.
        product = monitoring_db.get_or_create_org_product_profile(
            conn,
            org_id,
            name=(org or {}).get("name") or "Product",
            ontology_version=CURRENT_ONTOLOGY_VERSION,
        )
    for arc42 in sections:
        row = monitoring_db.get_baseline_section(conn, org_id, product["id"], arc42)
        text = (row or {}).get("text") or "(no baseline text for this section yet)"
        parts.append(f"## arc42 section {arc42}\n{text}")
    if dossier.get("pr_url"):
        parts.append(f"PR under review: {dossier['pr_url']}")
    return truncate_diff("\n\n".join(parts), limit=20000)


def _parse_auto_verdict(response: str) -> Tuple[str, str]:
    """`(verdict, rationale)` from the model reply. Raises on anything unparseable or
    hedged — fail-closed, never 'default to approve' (ADR 0053 §4)."""
    match = re.search(r"VERDICT:\s*(APPROVE|REJECT)\b", response, re.IGNORECASE)
    if not match:
        raise ValueError(f"auto-persona verdict not parseable from model reply: {response[:200]!r}")
    verdict = "approve" if match.group(1).lower() == "approve" else "reject"
    rationale = response[match.end():].strip() or response.strip()
    return verdict, rationale


def _auto_persona_recommendation(conn, org_id: str, dossier: dict, approval: dict, persona: str, model_ref: Optional[str]):
    """Ask the configured `LLMClient` (ADR 0005 — provider is config) for a verdict +
    rationale. Returns `(verdict, rationale, model_id)`. Any failure raises — the caller
    leaves the gate pending."""
    repo_root = Path(os.environ.get("AGENT_REPO_ROOT") or ".")
    config = load_config(repo_root, agent="auto_persona_decision")
    if model_ref:
        setattr(config, "model", model_ref)
    if not config_has_credentials(config):
        raise RuntimeError(
            "no LLM credentials for auto-persona-decision (ADR 0053 §4 — fail-closed)"
        )
    client = build_llm_client(config)
    context = _auto_persona_gate_context(conn, org_id, dossier, approval)
    prompt = _AUTO_PERSONA_PROMPT.format(
        mandate=_AUTO_PERSONA_MANDATE.get(persona, persona),
        gate=approval["type"], context=context,
    )
    response = client.call("You are a careful ratification reviewer.", prompt)
    verdict, rationale = _parse_auto_verdict(response)
    return verdict, rationale, getattr(config, "model", None) or "unknown"


def cmd_auto_persona_decision(args: argparse.Namespace) -> int:
    """unit S6 / ADR 0053 §4: resolve a covered dossier gate from a model recommendation,
    under the standing delegation the enabling admin signed. Enqueued when an admin turns
    a persona to auto (for each pending covered gate) and when a covered gate opens under
    an active delegation.

    Resolves through `approve_approval` / `reject_approval` with a synthetic identity for
    the enabling admin — so section-flipping and `_maybe_open_closing_gate` behave exactly
    as for a human. **Fail-closed:** a model error leaves the gate `pending` and the job
    exits non-zero; it never approves or rejects on error."""
    from datetime import datetime, timezone

    org_id = args.org_id
    conn = monitoring_db.get_connection()
    try:
        dossier = monitoring_db.get_dossier(conn, org_id, args.dossier_id)
        approval = monitoring_db.get_approval(conn, org_id, args.approval_id)
        if not dossier or not approval or approval["status"] != "pending":
            print(json.dumps({"skipped": "gate not pending or dossier missing"}))
            return 0
        deleg = {
            d["persona"]: d
            for d in monitoring_db.list_persona_delegations(conn, args.dossier_id)
        }.get(args.persona)
        if not deleg:
            print(json.dumps({"skipped": "auto delegation no longer set"}))
            return 0

        try:
            verdict, rationale, model_id = _auto_persona_recommendation(
                conn, org_id, dossier, approval, args.persona, deleg.get("model_ref")
            )
        except Exception as exc:  # noqa: BLE001 — a decision that cannot be produced stays pending
            logger.error("auto-persona-decision model call failed: %s", exc)
            print(json.dumps({"failed": str(exc)}))
            return 1

        payload = {
            "auto": True,
            "enabled_by": deleg["enabled_by"],
            "model": model_id,
            "verdict": verdict,
            "rationale": rationale,
            "recommended_at": datetime.now(timezone.utc).isoformat(),
        }
        monitoring_db.update_approval_patch_data(conn, args.approval_id, json.dumps(payload))

        from agent_monitoring.api import approve_approval, reject_approval
        from agent_monitoring.auth import Identity

        identity = Identity(
            org_id=org_id, user_id=deleg["enabled_by"], email=None, auth_source="bearer"
        )
        if verdict == "approve":
            approve_approval(
                conn, org_id, args.approval_id,
                resolved_by=deleg["enabled_by"], identity=identity,
            )
        else:
            reject_approval(
                conn, org_id, args.approval_id,
                reason=f"Auto (delegated by {deleg['enabled_by']}): {rationale}",
                resolved_by=deleg["enabled_by"], identity=identity,
            )
        print(json.dumps({"resolved": verdict, "approval_id": args.approval_id}))
        return 0
    finally:
        conn.close()
