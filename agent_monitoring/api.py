import difflib
import hashlib
import hmac
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import time
import traceback
import urllib.parse
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, List, Optional, Tuple

import asyncio

from croniter import croniter
from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse
from pydantic import BaseModel, Field

from agent_monitoring import auth, db, telemetry
from agent_monitoring.staleness import recompute_section_staleness
from agent_monitoring.auth import AuthConfig, Identity

logger = logging.getLogger(__name__)

PIPELINE_STAGES = ["product_understanding", "incident_learning", "change_impact", "code_correction"]

# Placeholder starter file for the "start from a template" onboarding action (D3) — not
# LLM-generated (that's scripts/bootstrap_repo.py::generate_product_constitution, a
# separate, slower, network-dependent path this synchronous UI action deliberately
# doesn't call). A generic starting point the org edits, matching what the task asked
# for ("writes a starter product-rules.md"), not a customized one.
STARTER_PRODUCT_RULES_TEMPLATE = """# Product Overview

Describe what this application does and its core domain here.

# Repository Layout

Name the key directories and where important layers live.

# Coding Conventions

State the conventions the four agents that read this file should follow.

# Seams / Extension Points

Name anywhere a change needs an ADR or a human decision before proceeding.

# Anti-Patterns

Name what NOT to do in this codebase.

# Testing Expectations

State what "tested" means here.

# Glossary

Define domain terms a newcomer would not know.
"""


class JobCreateRequest(BaseModel):
    """POST /api/jobs body — `argv` is the exact CLI args that would follow `agent-cli
    <action>` from a terminal (see agent_core/orchestrator.py::enqueue_job's docstring
    for why: passed through verbatim rather than re-derived from a second flag-mapping
    layer that would drift from agent_core/cli.py's actual argparse definitions). No
    `tenant_id`/`org_id` field: the org is the caller's authenticated org and nothing
    else (spec-plan.md § Review Notes #1) — allowing the client to name one here would
    reopen the exact hole this task closes on the query-param routes."""

    action: str
    argv: List[str] = Field(default_factory=list)
    priority: int = 0
    timeout_seconds: int = 1800


class ScheduleCreateRequest(BaseModel):
    """POST /api/schedules body (Phase 4 spec 03). No `tenant_id` field, same reasoning
    as JobCreateRequest above: the org is the caller's authenticated org. `name` is not
    in the spec's API Contract table but is a NOT NULL column on `schedules` (Task 01's
    migration, matching the spec's own Data Changes section) — required here for the
    same reason."""

    name: str
    cron: str
    action: str
    argv: List[str] = Field(default_factory=list)
    overlap_policy: str = "skip"
    timeout_seconds: int = 1800
    enabled: bool = True


class ScheduleUpdateRequest(BaseModel):
    """PATCH /api/schedules/{id} body — any subset of mutable fields."""

    name: Optional[str] = None
    cron: Optional[str] = None
    action: Optional[str] = None
    argv: Optional[List[str]] = None
    overlap_policy: Optional[str] = None
    timeout_seconds: Optional[int] = None
    enabled: Optional[bool] = None


class OrgCreateRequest(BaseModel):
    name: str


class OrgUpdateRequest(BaseModel):
    name: str


class OrgSwitchRequest(BaseModel):
    org_id: str


class InviteCreateRequest(BaseModel):
    email: str


class MemberRoleUpdateRequest(BaseModel):
    """phase-b/10 unit S1 (VD6). Binary role — the route 422s anything but the two
    values, so the model itself stays a plain `str`."""
    role: str


class RepoConnectionCreateRequest(BaseModel):
    """`cache_config_ref` is a name resolved through agent_core/secrets.py::SecretResolver
    at use time — never a plaintext credential (ADR 0015). There is deliberately no
    `access_token` field."""

    provider: str
    remote_url: str
    default_branch: Optional[str] = None
    cache_mode: str = "customer_vpc"
    cache_config_ref: Optional[str] = None
    # unit X3 / ADR 0070 §4 — `'local'` (default): the customer's own runtime clones and
    # indexes and reports back; `'hosted'`: the hosted worker does it (explicit opt-in).
    execution_mode: str = "local"


class OnboardingStateIngestRequest(BaseModel):
    """`POST /api/orgs/{id}/repos/{repo_id}/onboarding-state` body — the whole
    `onboarding_state` blob as the runtime has it (unit X3 / ADR 0070 §4). Same
    `{"status", "steps": {...}}` shape `cli.py::persist` builds; passed through verbatim."""

    onboarding_state: dict


class ProductRulesActionRequest(BaseModel):
    """POST /api/orgs/{org_id}/repos/{repo_id}/product-rules body — D3's "start from a
    template, or skip" choice. `action="template"` seeds a starter file (applied into the
    ephemeral clone on the next onboarding/reindex run — there is no durable clone to
    write into now, D1/D2); `action="skip"` just records the explicit acknowledgment.
    Neither ever blocks onboarding (spec-plan.md Contracts: "degrade, don't block")."""

    action: str


class DossierOpenRequest(BaseModel):
    """POST /api/orgs/{org_id}/repos/{repo_id}/dossiers body (phase-d/06 task 02, D5).
    `pr_url` is optional — a dossier can open against the repo as a whole before any PR
    exists (Before-you-start #7); sections 11/10 stay a real "waiting for a PR" partial
    state rather than erroring."""

    pr_url: Optional[str] = None


class AssignPersonaRequest(BaseModel):
    """POST /api/dossiers/{id}/assignments body (phase-b/15 unit S3, ADR 0050 §1). An
    admin assigns a persona slot on a dossier to an org member — replaces ADR 0022's
    self-service claim."""

    persona: str
    user_id: str


class AssignOrgPersonaRequest(BaseModel):
    """POST /api/orgs/{org_id}/personas body (unit R7, ADR 0063 §2). An admin assigns an
    org-level persona slot to one of the org's members. `persona` must be in
    `ALLOWED_ORG_PERSONAS` (`sre_ops` in v1)."""

    persona: str
    user_id: str


class RuntimeConfigUpdateRequest(BaseModel):
    """PUT /api/orgs/{org_id}/runtime-config body (unit P7, ADR 0065 §2/§4). The org
    admin's per-org runtime routing config. Every binding field is an ADR 0015
    *reference* (`https://…vault.azure.net`, an ARN, a GCP project id) — never a
    plaintext credential; the route rejects a token-looking value. Exactly one binding
    is set and it must match `cloud_provider`. Artifact URIs are deliberately absent —
    a hosted org's artifacts come from the per-run cache (ADR 0015)."""

    deployment_model: str = "B"
    cloud_provider: Optional[str] = None
    key_vault_uri: Optional[str] = None
    secrets_manager_arn: Optional[str] = None
    secret_manager_project: Optional[str] = None
    github_installation_id: Optional[int] = None
    ado_organization: Optional[str] = None
    ado_project: Optional[str] = None


class CloudGrantCreateRequest(BaseModel):
    """POST /api/orgs/{org_id}/cloud-grants body (unit R12, ADR 0078 §5, spec phase-b/30
    `tasks/01`). An admin connects one cloud and ticks the feature scopes it may read.

    There is **no credential field, and never will be** — that is the whole point of
    ADR 0078. The customer creates the trust in their own console; we hold nothing. The
    opaque audience / external id are minted server-side (VD6) and are not settable by the
    caller, since a caller-chosen value would be guessable."""

    cloud: str
    feature_scopes: List[str] = []
    # The pre-flight readiness declaration (unit R14, ADR 0082 §2): can the admin create
    # the identity this cloud's connect artifact needs? `"yes"` / `"no"` / `"unknown"`
    # (*I don't know*, first-class). We cannot verify it — there is no cloud access at
    # connect time — so it routes the flow (self-serve vs delegated, `tasks/02`) rather
    # than gating it. Optional: the scripted path never asks, and a NULL column is the
    # honest "not declared".
    preflight_can_create_identity: Optional[str] = None


class CloudGrantUpdateRequest(BaseModel):
    """PATCH /api/orgs/{org_id}/cloud-grants/{cloud} body. The admin pastes back what
    *their* console produced — a role ARN, a WIF provider resource name plus the
    service-account email, or their Entra tenant id and a claim that they consented.

    Every field here is a **reference or an identifier**. Marking consent is a claim, not
    a state change: only a passing `validate` sets `status == "active"` (VD4)."""

    feature_scopes: Optional[List[str]] = None
    aws_role_arn: Optional[str] = None
    # unit R16 (ADR 0087 §1, VD1): the region list this AWS grant reads from. `None` keeps
    # the stored value; `[]` explicitly clears it back to unconfigured (VD2 — blocking,
    # never a fallback). AWS-only in practice; ignored for azure/gcp.
    aws_regions: Optional[List[str]] = None
    gcp_workload_identity_provider: Optional[str] = None
    gcp_service_account_email: Optional[str] = None
    azure_tenant_id: Optional[str] = None
    azure_consent_status: Optional[str] = None
    # tasks/04 (migration 0032): the scope the granted roles are assigned at, and the
    # workspace an observability read targets. References, never credentials — a
    # subscription GUID authorizes nothing without the consent and role assignments
    # that live in the customer's own tenant.
    azure_subscription_id: Optional[str] = None
    azure_resource_group: Optional[str] = None
    azure_log_analytics_workspace_id: Optional[str] = None
    # Mutable after creation (unit R14): an admin who answered *I don't know* and then
    # learns they can create the identity should not have to delete the grant — which
    # re-mints the audience (VD2) — to move to the self-serve flow.
    preflight_can_create_identity: Optional[str] = None


class CloudGrantDelegationRequest(BaseModel):
    """POST /api/orgs/{org_id}/cloud-grants/{cloud}/delegation body (unit R14, ADR 0082
    §3, spec phase-b/32 `tasks/02`). An admin hands the cloud step to whoever actually
    holds cloud access, by minting a signed single-purpose link.

    `recipient` is who the admin says they will send it to — a name or an email, free
    text. We do not send the link (the hosted deployment holds no mailer, and an emailed
    capability is a worse artifact to leak than a copied one); the admin copies it. The
    value is shown back in the wait state so a hand-off that stalled is distinguishable
    from one that was ignored."""

    recipient: str


class CloudProposalRequest(BaseModel):
    """POST /api/cloud-proposals body (unit R7, ADR 0063 §5 / spec phase-b/22 VD5–VD6).
    The execution runtime posts a `ChangeProposal` (VD1 structure) with a bearer PAT; the
    hosted side creates an `infra-propose` run record + one `cloud_change` approval
    assigned to the org's SRE/Ops slot. `tenant_id` / `initiated_by` come from the
    authenticated Identity, never the body."""

    repo: str
    action: str = "infra-propose"
    summary: str
    proposal: dict  # the full ChangeProposal.to_dict()
    pr_url: Optional[str] = None


class AutoDelegationRequest(BaseModel):
    """POST /api/dossiers/{id}/auto-delegations body (unit S6, ADR 0053 §2). An admin
    turns a persona slot to *auto* for one Feature Dossier — a standing delegation,
    attributed to the admin. `model_ref` is an optional pin of the model config; `null`
    ⇒ the org's configured default at decision time."""

    persona: str
    model_ref: Optional[str] = None


class RecommendationCreateRequest(BaseModel):
    """POST /api/approvals/{id}/recommendations body (unit S4, ADR 0037 / ADR 0062). Any
    org member may attach advice to a pending decision — input, never a signature. `body`
    is required and must be non-empty after strip (422 otherwise)."""

    body: str


class UrgencyRaiseRequest(BaseModel):
    """POST /api/approvals/{id}/urgency body (unit S5, ADR 0035 amendment). A stakeholder
    other than the item's assignee marks it urgent, *with a reason* — urgency without a
    reason is noise. `reason` is required and must be non-empty after strip (400 otherwise).
    There is no self-declared priority field: the raiser is never the assignee (403)."""

    reason: str


class ApiTokenCreateRequest(BaseModel):
    name: str
    expires_in_days: Optional[int] = None


class NotificationPreferenceUpdateRequest(BaseModel):
    """PUT /api/me/notification-preferences body (Phase D spec 08, task 02, D4/D5)."""

    event_type: str
    channel: str
    frequency: str


class AgentSettingUpdateRequest(BaseModel):
    """PATCH /api/orgs/{org_id}/agents/{name} body — enabled is the only writable state
    (D2): no `repo_scope`, per D2's org-wide-only resolution."""

    enabled: bool


# Terminal states only — a native run has already executed elsewhere by the time it is
# reported (phase-b/13 VD3); "running" is rejected with 422.
_TERMINAL_RUN_STATES = {"succeeded", "failed", "pending_approval"}


class RunIngestRequest(BaseModel):
    """POST /api/runs body (phase-b/13, ADR 0044) — a completed native-skill run reported
    to the hosted backend after the fact. `initiated_by` and `tenant_id` are NOT fields:
    the server stamps them from the authenticated Identity (Review Note 1). `deployment_model`
    is likewise server-controlled (`"native"`)."""

    action: str
    repo: str
    status: str
    started_at: str
    completed_at: str
    pr_number: int = 0
    report: Optional[str] = None
    error: Optional[str] = None
    context_snapshot: Optional[dict] = None
    # phase-b/11 (P6, ADR 0046 §1) — optional cost/token passthrough so a future native
    # mechanism needs no endpoint change. `agent-cli report-run` does not populate these
    # yet (nothing on the native side can). No `prompt_hash` — a native run has no single
    # effective prompt our code composed (VD10).
    cost_usd: Optional[float] = None
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None


class BaselineSectionIngestRequest(BaseModel):
    """POST /api/baseline/sections body (unit D1, ADR 0047) — one derived arc42 section
    reported from the runtime by `agent-cli report-baseline`. `tenant_id` is NOT a field:
    the server stamps it from the authenticated Identity and the connection it names.
    `status`/`version` are server-controlled — a re-derivation only ever writes `observed`
    (ratification is the approval-resolve path, tasks/02)."""

    repo_connection_id: str
    arc42_section: str
    text: str
    produced_by: Optional[str] = None
    # sha256(canonical_json(input_document) + "\n" + prompt_version) — the input-gate
    # (ADR 0048 §2). A stored-digest match makes the upsert a no-op (no version bump).
    input_digest: Optional[str] = None
    # Correspondence edges (unit D2, spec phase-d/11): `[{artifact_path, source}]` for
    # this section, `source` in {structural, llm}. Replaces the section's edge set unless
    # the upsert was an input-digest no-op (same input ⇒ same edges). Optional — older
    # spooled records without it are fine.
    correspondence: Optional[list[dict]] = None


class ProfileAnswerIngestRequest(BaseModel):
    """POST /api/profile/answers body (unit D6, ADR 0071 §2/§4, tasks/02) — one
    onboarding-interview answer, the `POST /api/baseline/sections` sibling. `tenant_id`
    comes from the authenticated Identity, never the body. `unknown=True` records an
    "I don't know" answer state (`value` is ignored in that case) — a first-class,
    terminal state, not an empty string."""

    product_profile_id: str
    field_key: str
    value: Optional[Any] = None
    produced_by: Optional[str] = None
    unknown: bool = False


class DocMirrorFileEntry(BaseModel):
    """One file in a `POST /api/docs-mirror/files` batch (unit D7, ADR 0075)."""

    path: str
    text: str


class DocMirrorIngestRequest(BaseModel):
    """POST /api/docs-mirror/files body (unit D7, ADR 0075) — the *complete* current
    documentation file set for one repo connection, reported from the runtime by
    `agent-cli report-docs-mirror`. `tenant_id` is NOT a field: the server stamps it from
    the authenticated Identity. The store reconciles to exactly this list — a path
    previously mirrored but absent here is deleted (ADR 0075 Decision 3), so a partial
    batch would silently forget files; the reporter is always expected to send the whole
    set for the connection, not an incremental diff."""

    repo_connection_id: str
    files: list[DocMirrorFileEntry]


class SectionRatificationOpenRequest(BaseModel):
    """POST /api/baseline/sections/{section_id}/ratification body (unit D1, ADR 0047 §5).
    `persona` is a self-service claim (ADR 0022 mechanism) — recorded on the approval, not
    permission-checked, for every persona except `sre_ops`: a `persona="sre_ops"` open
    resolves `assigned_to` server-side and is approver-gated on resolve (unit D4, ADR
    0074). The section's current `version` is the ratification target, read server-side,
    never from the body."""

    persona: Optional[str] = None


def _run_gh(args: List[str], cwd: Optional[Path] = None) -> Tuple[int, str, str]:
    """Shell out to the `gh` CLI. Isolated so tests can monkeypatch it."""
    try:
        result = subprocess.run(
            ["gh", *args],
            capture_output=True,
            text=True,
            check=False,
            cwd=str(cwd) if cwd is not None else None,
        )
        return result.returncode, result.stdout, result.stderr
    except Exception as exc:
        return -1, "", str(exc)


def derive_pipeline_stages(action: str, context: Optional[dict], run_status: str) -> List[dict]:
    """Derive per-stage reached/skipped/failed status from a persisted ContextBus snapshot.

    Only meaningful for `impact`/`correct` actions (the four-agent loop). A run record is
    only ever created *after* Product Understanding and Incident Learning have already
    completed (see agent_core/cli.py) — an earlier failure there means no run row exists
    at all — so both stages are "reached" whenever a run row exists for these actions.
    """
    if action not in ("impact", "correct"):
        return []

    context = context or {}
    stages = [
        {"name": "product_understanding", "label": "Product Understanding", "status": "reached"},
        {"name": "incident_learning", "label": "Incident Learning", "status": "reached"},
    ]

    change_impact_report = context.get("change_impact_report")
    if change_impact_report:
        cia_status = "reached"
    elif run_status == "failed":
        cia_status = "failed"
    else:
        cia_status = "skipped"
    stages.append({"name": "change_impact", "label": "Change Impact Analysis", "status": cia_status})

    if action == "correct":
        code_correction = context.get("code_correction")
        if code_correction:
            cc_status = "reached"
        elif run_status == "failed" and cia_status == "reached":
            cc_status = "failed"
        else:
            cc_status = "skipped"
        stages.append({"name": "code_correction", "label": "Code Correction", "status": cc_status})

    return stages


def _age_days(created_at: str) -> int:
    """Whole days a queue item has been waiting (unit S5, ADR 0035 amendment). Derived from
    `approvals.created_at` on every read — there is no stored age column; a stored age is
    wrong the moment it is written. The SPA maps this to a colour band (ADR 0006: the API
    returns the number, the display owns the bands)."""
    try:
        delta = datetime.now(timezone.utc) - datetime.fromisoformat(created_at)
    except (ValueError, TypeError):
        return 0
    return max(0, delta.days)


def _agent_card(entry: dict, org_id: str, org_setting: Optional[dict]) -> dict:
    """Join a registry.py entry (spec: phase-d/02, D1) with this org's
    org_agent_settings row — a missing row means default-enabled (spec's Data Changes
    note)."""
    return {**entry, "enabled": org_setting["enabled"] if org_setting else True}


def _approve_patch_approval(conn, approval: dict, org_id: str, resolved_by: str) -> dict:
    """Resume the pre-apply gate: a human approved the patch, so now actually apply it
    on a branch, run the sandbox test command, and open a PR if it passes. On success,
    chains a new `code_correction_pr` approval for the usual merge-approval step; on
    failure, resolves this approval as 'apply_failed' rather than 'approved' since the
    human's approval didn't actually result in a PR to review."""
    from agent_core.agents.code_correction import apply_and_propose_patch
    from agent_monitoring.notifications import notify_approval_created

    data = json.loads(approval["patch_data"] or "{}")
    result = apply_and_propose_patch(
        repo_root=Path(data["repo_root"]),
        patch=data["patch"],
        explanation=data["explanation"],
        test_command=data["test_command"],
        incident_titles=data["incident_titles"],
        change_impact_report=data["change_impact_report"],
        branch_prefix=data.get("branch_prefix", "code-correction"),
    )

    if result.status == "proposed" and result.pr_url:
        db.resolve_approval(conn, approval["id"], status="approved", resolved_by=resolved_by)
        if approval["run_id"]:
            new_approval_id = db.create_approval(
                conn, approval["run_id"], "code_correction_pr", result.pr_url, persona="tech_lead"
            )
            db.record_run_complete(conn, approval["run_id"], status="succeeded")
            notify_approval_created(
                "code_correction_pr",
                approval["run_id"],
                pr_url=result.pr_url,
                conn=conn,
                org_id=org_id,
                approval_id=new_approval_id,
            )
    else:
        db.resolve_approval(
            conn, approval["id"], status="apply_failed", reason=result.detail or result.status, resolved_by=resolved_by
        )
        if approval["run_id"]:
            db.record_run_complete(conn, approval["run_id"], status="failed", error=result.detail or result.status)
    return db.get_approval(conn, org_id, approval["id"])


_GUARDRAIL_CATEGORY_HEADINGS = {
    "always_do": "Always Do",
    "ask_first": "Ask First",
    "never_do": "Never Do",
}


def _guardrail_entry_text(data) -> str:
    lines = [f"- {data.rule_text}", f"  - Source incident: {data.source_incident}"]
    if data.implicated_files:
        lines.append(f"  - Implicated files: {', '.join(data.implicated_files)}")
    if data.rationale:
        lines.append(f"  - Rationale: {data.rationale}")
    return "\n".join(lines) + "\n"


def _append_guardrail_entry(rules_path: Path, category: str, data) -> None:
    """Insert the rule as a bullet with a provenance trail directly under its category
    heading (matching the vocabulary Phase 0 Spec 03 already defines); appends a new
    heading at the end of the file when the category isn't present yet. A bullet list
    rather than a table row so this works whether or not the target repo's
    product-rules.md formats its guardrails as a table (Step 3)."""
    heading = _GUARDRAIL_CATEGORY_HEADINGS[category]
    content = rules_path.read_text(encoding="utf-8") if rules_path.is_file() else ""
    entry = _guardrail_entry_text(data)

    lines = content.splitlines(keepends=True)
    heading_idx = None
    for i, line in enumerate(lines):
        stripped = line.strip().strip("#").strip("*").strip()
        if stripped.lower() == heading.lower():
            heading_idx = i
            break

    if heading_idx is None:
        if content and not content.endswith("\n"):
            content += "\n"
        new_content = content + f"\n## {heading}\n\n{entry}"
    else:
        insert_at = heading_idx + 1
        while insert_at < len(lines) and lines[insert_at].strip() == "":
            insert_at += 1
        new_content = "".join(lines[:insert_at] + [entry] + lines[insert_at:])

    rules_path.parent.mkdir(parents=True, exist_ok=True)
    rules_path.write_text(new_content, encoding="utf-8")


def _write_guardrail_rule_locked(repo_root: Path, rules_path: Path, data, branch_prefix: str):
    from agent_core.context.codebase_map import ProductRules
    from agent_core.context.context_bus import GuardrailWriteResult
    from agent_core.git_context import run_command

    branch = f"{branch_prefix}/{int(time.time())}"
    code, _, err = run_command(["git", "checkout", "-b", branch], repo_root)
    if code != 0:
        return GuardrailWriteResult(status="write_failed", detail=f"Could not create branch {branch}: {err}")

    _append_guardrail_entry(rules_path, data.category, data)

    try:
        parsed = ProductRules(rules_path)
        if not parsed.content.strip():
            raise ValueError("product-rules.md parsed as empty after the edit")
    except Exception as exc:
        # Parse check failed — abort before commit, same treatment as a failed test
        # command (Task 02 Step 3/Decision 1): revert the edit and leave no commit,
        # no push, no PR.
        run_command(["git", "checkout", "--", str(rules_path)], repo_root)
        return GuardrailWriteResult(status="write_failed", detail=f"product-rules.md failed to parse after edit: {exc}")

    commit_message = f"policy-guardrail: {data.category} rule from {data.source_incident}"
    # Path-scoped add — never `git add -A`, which would sweep unrelated working-tree
    # changes into the commit (ADR 0089 §4).
    run_command(["git", "add", str(rules_path)], repo_root)
    code, _, err = run_command(["git", "commit", "-m", commit_message], repo_root)
    if code != 0:
        return GuardrailWriteResult(status="write_failed", branch=branch, detail=f"Commit failed: {err}")

    code, _, err = run_command(["git", "push", "-u", "origin", branch], repo_root)
    if code != 0:
        return GuardrailWriteResult(status="write_failed", branch=branch, detail=f"Push failed: {err}")

    pr_body = (
        "Automated constitution guardrail proposed from an incident, approved by a human "
        "reviewer in the Agent Platform.\n\n"
        f"**Category:** {data.category}\n\n"
        f"**Source incident:** {data.source_incident}\n\n"
        f"**Rationale:** {data.rationale or '(none given)'}\n\n"
        "This PR was generated automatically after human approval — review before merging."
    )
    code, out, err = _run_gh([
        "pr", "create",
        "--title", f"Policy guardrail: {data.category} — {data.source_incident}",
        "--body", pr_body,
        "--head", branch,
    ])
    if code != 0:
        return GuardrailWriteResult(status="write_failed", branch=branch, detail=f"PR creation failed: {err or out}")

    return GuardrailWriteResult(status="proposed", branch=branch, pr_url=out.strip())


def _write_guardrail_rule(conn, org_id: str, approval_id: str, branch_prefix: str = "policy-guardrail"):
    """The only path that may write product-rules.md for a guardrail. Independently
    re-fetches and re-verifies the approval is a pending `policy_guardrail` row before
    touching the file — even though `approve_approval` already checked this — so the
    write can never be reached with anything but a resolved-pending approval (spec's
    non-negotiable: enforced in code, not by trusting the caller). Serialized via
    RepoLock exactly like `apply_and_propose_patch`, for the same reason: an approval
    resume racing a concurrent CLI invocation against the same checkout."""
    from agent_core.context.context_bus import GuardrailWriteResult, PolicyGuardrailCandidate
    from agent_core.orchestrator import RepoLock, RepoLockTimeout

    approval = db.get_approval(conn, org_id, approval_id)
    if not approval or approval["type"] != "policy_guardrail":
        return GuardrailWriteResult(status="write_failed", detail=f"No policy_guardrail approval {approval_id}")
    if approval["status"] != "pending":
        return GuardrailWriteResult(
            status="write_failed", detail=f"Approval {approval_id} is not pending (status={approval['status']})"
        )

    data = PolicyGuardrailCandidate.model_validate_json(approval["patch_data"] or "{}")
    repo_root = Path(data.repo_root)
    rules_path = repo_root / data.rules_path

    try:
        with RepoLock(repo_root):
            return _write_guardrail_rule_locked(repo_root, rules_path, data, branch_prefix)
    except RepoLockTimeout as exc:
        return GuardrailWriteResult(status="write_failed", detail=str(exc))


def _approve_guardrail_approval(conn, approval: dict, org_id: str, resolved_by: str) -> dict:
    """Resume the guarded write path: a human approved the candidate rule, so now
    actually append it to product-rules.md on a branch, run the ProductRules parse
    check in place of a test command, and open a PR if it passes. On success, chains a
    `policy_guardrail_pr` approval for the merge-approval step, mirroring how
    `_approve_patch_approval` chains `code_correction_pr`; on failure, resolves this
    approval as 'write_failed' rather than 'approved' — nothing was written."""
    from agent_monitoring.notifications import notify_approval_created

    result = _write_guardrail_rule(conn, org_id, approval["id"])

    if result.status == "proposed" and result.pr_url:
        db.resolve_approval(conn, approval["id"], status="approved", resolved_by=resolved_by)
        if approval["run_id"]:
            new_approval_id = db.create_approval(
                conn, approval["run_id"], "policy_guardrail_pr", result.pr_url, persona="tech_lead"
            )
            db.record_run_complete(conn, approval["run_id"], status="succeeded")
            notify_approval_created(
                "policy_guardrail_pr",
                approval["run_id"],
                pr_url=result.pr_url,
                conn=conn,
                org_id=org_id,
                approval_id=new_approval_id,
            )
    else:
        db.resolve_approval(conn, approval["id"], status="write_failed", reason=result.detail, resolved_by=resolved_by)
        if approval["run_id"]:
            db.record_run_complete(conn, approval["run_id"], status="failed", error=result.detail)
    return db.get_approval(conn, org_id, approval["id"])


def _approve_feature_spec_build_approval(conn, approval: dict, org_id: str, resolved_by: str) -> dict:
    """Resume the spec-approval gate: a PM approved the generated spec, so submit
    `agent-cli build` to the job queue rather than running it inline (Verified Decision 2,
    ADR 0024's call shape). `task_file_content` is written fresh to a file scoped to this
    approval — the original `task.md` on disk can't be trusted to still hold this exact
    content by approval time (Task 02's Before-you-start note)."""
    from agent_core.context.context_bus import FeatureSpecBuildApproval
    from agent_core.orchestrator import enqueue_job

    data = FeatureSpecBuildApproval.model_validate_json(approval["patch_data"] or "{}")

    approved_dir = Path(data.repo_root) / "feature-plans" / "approved"
    approved_dir.mkdir(parents=True, exist_ok=True)
    task_file_path = approved_dir / f"{approval['id']}.md"
    task_file_path.write_text(data.task_file_content)

    build_argv = ["--task-file", str(task_file_path)] + data.build_argv_extra

    try:
        job_id = enqueue_job("build", build_argv, org_id)
    except Exception as exc:
        db.resolve_approval(
            conn, approval["id"], status="enqueue_failed", reason=str(exc), resolved_by=resolved_by
        )
        if approval["run_id"]:
            db.record_run_complete(conn, approval["run_id"], status="failed", error=str(exc))
        return db.get_approval(conn, org_id, approval["id"])

    db.resolve_approval(conn, approval["id"], status="approved", resolved_by=resolved_by, job_id=job_id)
    return db.get_approval(conn, org_id, approval["id"])


def _approve_pr_review(conn, approval: dict, org_id: str, resolved_by: str) -> dict:
    """Resume the hosted Model B PR-review gate (unit R11, ADR 0064): a human approved
    the Change Impact assessment, so enqueue the `impact-pr-publish` worker job that
    posts the assessment as the sticky PR comment. The GitHub write happens in the
    worker, never here (ADR 0059). Mirrors `_approve_feature_spec_build_approval`'s
    resolve-then-enqueue shape and its `enqueue_failed` handling."""
    from agent_core.orchestrator import enqueue_job

    try:
        job_id = enqueue_job(
            "impact-pr-publish",
            ["--approval-id", approval["id"], "--decision", "approve", "--tenant-id", org_id],
            org_id,
        )
    except Exception as exc:
        db.resolve_approval(
            conn, approval["id"], status="enqueue_failed", reason=str(exc), resolved_by=resolved_by
        )
        if approval["run_id"]:
            db.record_run_complete(conn, approval["run_id"], status="failed", error=str(exc))
        return db.get_approval(conn, org_id, approval["id"])

    db.resolve_approval(
        conn, approval["id"], status="approved", resolved_by=resolved_by, job_id=job_id
    )
    return db.get_approval(conn, org_id, approval["id"])


def _approve_connector_escalation(conn, approval: dict, org_id: str, resolved_by: str) -> dict:
    """A human sre_ops approver ratified a T3 escalation (unit R15 `tasks/03`, ADR 0083
    §5, Step 8). Grows the shared cache so the next org to hit this exact signature is
    answered with no lookup at all (Criterion 10) — the same `connector_remediation_cache`
    table `tasks/02` built, through the same `RemediationCache` protocol
    (`_DbRemediationCache`). **Never merges or deploys the PR** (ADR 0064): that stays the
    approver's own act in GitHub, entirely outside the platform — this function makes no
    `gh`/git call at all."""
    from agent_core.connector_remediation import CachedRemediation

    try:
        data = json.loads(approval.get("patch_data") or "{}")
    except (ValueError, TypeError):
        data = {}

    signature = data.get("signature")
    failure_class = data.get("failure_class")
    if signature and failure_class:
        evidence = (data.get("evidence") or "").strip()
        _DbRemediationCache(conn).set(
            failure_class,
            signature,
            CachedRemediation(
                explanation=evidence
                or "Our team confirmed this was a change on the provider's side; a fix has been reviewed.",
                command=None,
                retry=True,
                redacted_query=data.get("redacted_provider_text") or "",
                learned_from="connector_remediation_escalation",
            ),
        )

    db.resolve_approval(conn, approval["id"], status="approved", resolved_by=resolved_by)
    if approval["run_id"]:
        db.record_run_complete(conn, approval["run_id"], status="succeeded")
    return db.get_approval(conn, org_id, approval["id"])


def _reject_connector_escalation(conn, approval: dict, org_id: str, reason: str, resolved_by: str) -> dict:
    """A human decided this was not a provider change after all. Nothing to act on
    externally — the PR is left for a human to close, mirroring the `cloud_change` reject
    path (ADR 0063 §5) rather than R11's own `pr_review` reject (which posts an ADR 0013
    blocking comment to a customer's PR — wrong audience here)."""
    db.resolve_approval(conn, approval["id"], status="rejected", reason=reason, resolved_by=resolved_by)
    if approval["run_id"]:
        db.record_run_complete(conn, approval["run_id"], status="rejected", error=f"Rejected: {reason}")
    return db.get_approval(conn, org_id, approval["id"])


SECTION_RATIFICATION_GATE = "section_ratification"
PROFILE_RATIFICATION_GATE = "profile_ratification"

DOSSIER_GATE_TYPES = ("feature_scope", "feature_spec", "test_coverage")
# unit S6 (ADR 0053 §3): auto coverage applies only to the three approvals-backed gates,
# keyed here by persona. tech_lead / domain_expert (sections 11/12) ratify with no
# approvals row — nowhere to hang the accountability payload — so auto for them is
# deferred with a record and the enable route returns 422.
COVERED_AUTO_PERSONAS = ("business_stakeholder", "product_manager", "qa_test_owner")
DOSSIER_GATE_SECTION = {"feature_spec": "03", "test_coverage": "10"}
DOSSIER_RATIFIABLE_SECTIONS = ("11", "12")
DOSSIER_SECTION_PERSONA = {"11": "tech_lead", "12": "domain_expert"}
DOSSIER_PERSONAS = (
    "business_stakeholder",
    "product_manager",
    "domain_expert",
    "tech_lead",
    "qa_test_owner",
)


class DossierGateForbidden(PermissionError):
    pass


def _require_assigned_or_substitute(conn, dossier: dict, persona: str, identity: Identity) -> None:
    """phase-b/15 unit S3 / ADR 0050 §2: a dossier gate may be resolved by the person
    assigned to its persona slot (`dossiers.claims_json`, set by an admin via
    `POST /api/dossiers/{id}/assignments`) OR by any org admin acting as substitute
    decider (ADR 0045 §5, tier 1b) — unenforced: the admin self-certifies that the
    assigned person cannot act (ADR 0039, "surfaced not enforced"). Confined to the
    dossier flow's own gate types; no other route checks `persona`."""
    if identity is None:
        raise DossierGateForbidden("No acting identity for this dossier gate")
    claims = json.loads(dossier["claims_json"] or "{}")
    if identity.user_id and claims.get(persona) == identity.user_id:
        return
    if identity.user_id and db.get_org_role(conn, identity.org_id, identity.user_id) == "admin":
        return
    raise DossierGateForbidden(
        f"Persona '{persona}' on dossier {dossier['id']} is not assigned to you, "
        f"and you are not an org admin"
    )


# unit R7 (ADR 0063): org-scoped persona slots. `sre_ops` is the only value in v1 — the
# human approver on every Track C `cloud_change` proposal gate (R7/R8/R9). A later
# "reliability lead" / "release manager" slot is a new value here, not a migration.
ALLOWED_ORG_PERSONAS = ("sre_ops",)
CLOUD_CHANGE_GATE_TYPE = "cloud_change"

# unit P7 (ADR 0065): per-org runtime routing config.
ALLOWED_DEPLOYMENT_MODELS = ("A", "B", "A-prime")
# cloud_provider -> the one secret-store binding field it may set (an ADR 0015 reference)
CLOUD_BINDING_FIELD = {
    "azure": "key_vault_uri",
    "aws": "secrets_manager_arn",
    "gcp": "secret_manager_project",
}
_RUNTIME_CONFIG_BINDING_FIELDS = tuple(CLOUD_BINDING_FIELD.values())

# unit R12 (ADR 0078 §5): the feature scopes a customer's cloud grant may carry, and the
# clouds each is expressible on. Derived from the actual call sites in the built code —
# nothing speculative. `pipeline_read` is **AWS-only** and that asymmetry is deliberate:
# Azure Pipelines authenticates with an ADO PAT and GitHub Actions with an App token, so
# neither is on a cloud IAM plane at all. Do not add an Azure or GCP pipeline scope for
# symmetry (spec Review Note 7).
CLOUD_GRANT_CLOUDS = ("azure", "aws", "gcp")
CLOUD_GRANT_FEATURE_SCOPES = {
    "infra_read": ("azure", "aws", "gcp"),
    "observability_read": ("azure", "aws", "gcp"),
    "pipeline_read": ("aws",),
}
# A grant's status lifecycle. `active` is reachable only through a passing validate (VD4).
CLOUD_GRANT_STATUSES = ("pending", "active", "invalid", "revoked")
# The pre-flight readiness declaration (unit R14, ADR 0082 §2, migration 0034). Self-
# reported and unverifiable at connect time by design — a routing input, not a gate. NULL
# (the column default, and what the scripted API path leaves) is a fourth state: "not
# declared". `unknown` is the deliberate "I don't know" answer, first-class, never a
# dead end.
CLOUD_GRANT_PREFLIGHT_ANSWERS = ("yes", "no", "unknown")


def _validate_preflight(value: Optional[str]) -> Optional[str]:
    """Normalize the pre-flight answer, or 400 if it is not one of the three. `None` passes
    through unchanged — the field is optional and its absence means "not declared"."""
    if value is None:
        return None
    v = str(value).strip().lower()
    if not v:
        return None
    if v not in CLOUD_GRANT_PREFLIGHT_ANSWERS:
        raise HTTPException(
            status_code=400,
            detail=(
                f"preflight_can_create_identity must be one of "
                f"{list(CLOUD_GRANT_PREFLIGHT_ANSWERS)}"
            ),
        )
    return v
# What the customer must delete in their OWN console — deleting our row revokes nothing
# (VD7). Named per cloud so the DELETE response can say the one true thing.
CLOUD_GRANT_REVOCATION_STEP = {
    "aws": "delete the IAM role and the IAM OIDC identity provider in your AWS account",
    "gcp": "delete the Workload Identity Pool provider and the service account in your GCP project",
    "azure": "delete the enterprise application in your Entra tenant",
}


def _split_scopes(raw: Optional[str]) -> List[str]:
    return [s for s in (raw or "").split(",") if s]


# --- The connector remediation pass call site (unit R15, ADR 0083) ---------------------
#
# The pass itself lives in `agent_core.connector_remediation` behind the model-client seam
# (ADR 0083 §2, VD2): this module holds no model vocabulary, no provider knowledge and no
# model import — it calls one function the way it calls `cloud_credentials.validate_*` and
# persists the telemetry the pass has no DB handle to write itself.


class _DbRemediationCache:
    """The concrete `RemediationCache` (unit R15 `tasks/02`, ADR 0083 VD8) — a thin adapter
    over `connector_remediation_cache` (migration `0037`). Structurally identical to how
    telemetry is already persisted: the pass in `agent_core/` sees only the protocol, never
    this connection, and this class carries no model vocabulary of its own — `get`/`set`
    move plain strings and booleans, exactly like every other `db.*` call in this module."""

    def __init__(self, conn):
        self._conn = conn

    def get(self, failure_class: str, signature: str):
        row = db.get_remediation_cache_entry(self._conn, failure_class, signature)
        if not row:
            return None
        from agent_core.connector_remediation import CachedRemediation

        return CachedRemediation(
            explanation=row["explanation"],
            command=row["command"],
            retry=bool(row["retry"]),
            redacted_query=row.get("redacted_query") or "",
            learned_from=row.get("learned_from") or "",
        )

    def set(self, failure_class: str, signature: str, entry) -> None:
        db.set_remediation_cache_entry(
            self._conn,
            failure_class=failure_class,
            signature=signature,
            explanation=entry.explanation,
            command=entry.command,
            retry=entry.retry,
            redacted_query=entry.redacted_query,
            learned_from=entry.learned_from,
        )


_REMEDIATION_REFERENCE_KEYS = (
    "cloud",
    "status",
    "aws_role_arn",
    "gcp_workload_identity_provider",
    "gcp_service_account_email",
    "azure_tenant_id",
    "azure_subscription_id",
    "azure_resource_group",
    "azure_log_analytics_workspace_id",
)


def _remediation_reference_fields(conn, org_id: str, cloud: str, row: dict) -> dict:
    """The grant's **non-secret** reference fields for the pass (ADR 0083 §2). Never the
    `audience` or `external_id` — those are the per-grant isolation control, and `tasks/02`
    strips them at the egress boundary anyway."""
    keep = {k: str(row[k]) for k in _REMEDIATION_REFERENCE_KEYS if row.get(k)}
    try:
        from agent_core import cloud_credentials

        if cloud == "gcp":
            hint = cloud_credentials.gcp_project_hint(dict(row))
            if hint:
                keep["gcp_project"] = hint
        elif cloud == "aws":
            # unit R16 (ADR 0087 §2, VD2): the grant's own configured region(s), never
            # `AGENT_AWS_REGION`/`"us-east-1"`. Omitted entirely when unconfigured — a
            # missing hint is honest; a substituted one would misdirect the remediation.
            regions = cloud_credentials.parse_aws_regions(row.get("aws_regions"))
            if regions:
                keep["aws_region"] = regions[0]
            if row.get("external_id"):
                keep["aws_stack_name"] = cloud_credentials.aws_grant_stack_name(row["external_id"])
    except Exception:  # noqa: BLE001 — a hint is best-effort; the pass copes without it
        logger.debug("remediation reference-field enrichment failed", exc_info=True)
    return keep


def _render_grant_artifact_text(conn, org_id: str, cloud: str, row: dict) -> Optional[str]:
    """The artifact we generated for this grant, as text — one of the pass's inputs
    (ADR 0083 §2). Best-effort: `None` if it cannot be rendered (no issuer configured, a
    half-filled Azure grant). Rendering text is not execution (ADR 0015)."""
    try:
        from agent_core import cloud_credentials, cloud_issuer as issuer_mod

        scopes = _split_scopes(row.get("feature_scopes"))
        if cloud == "azure":
            rendered = cloud_credentials.render_azure_grant_template(
                app_client_id=os.environ.get(cloud_credentials.AZURE_GRANT_APP_CLIENT_ID_ENV, ""),
                tenant_id=row.get("azure_tenant_id"),
                feature_scopes=scopes,
                subscription_id=row.get("azure_subscription_id"),
                resource_group=row.get("azure_resource_group"),
            )
            return "\n".join(rendered.get("commands") or [])
        issuer = issuer_mod.issuer_url()
        if not issuer:
            return None
        subject = issuer_mod.subject_for_org(org_id)
        if cloud == "gcp":
            rendered = cloud_credentials.render_gcp_grant_template(
                issuer_url=issuer,
                audience=row.get("audience"),
                subject=subject,
                feature_scopes=scopes,
                project_id=(db.get_org_runtime_config(conn, org_id) or {}).get("secret_manager_project"),
            )
            return "\n".join(rendered.get("gcloud") or [])
        template = cloud_credentials.render_aws_cloudformation_template(
            issuer_url=issuer,
            audience=row.get("audience"),
            subject=subject,
            feature_scopes=scopes,
            external_id=row.get("external_id") or "",
        )
        return json.dumps(template) if isinstance(template, dict) else str(template)
    except Exception:  # noqa: BLE001
        return None


def _decisive_failed_operation(outcome: dict) -> str:
    """The operation of the last failing check — `exchange`, `read:<scope>`, or `validate`
    — so the pass and R13's `service_disabled` remediation helper agree on which API to
    name."""
    for check in reversed(outcome.get("checks") or []):
        if check.get("checked") and check.get("ok") is False:
            name = str(check.get("check") or "")
            if "exchange" in name:
                return "exchange"
            if "read" in name:
                return name
    return "validate"


def _attach_connector_remediation(conn, org_id: str, cloud: str, row: dict, outcome: dict) -> Optional[dict]:
    """Run T1 Guide for a non-`active` validate outcome, persist its telemetry, and return
    the typed guide for the response. Never raises — a connector flow must not break because
    the pass did (ADR 0083 §Consequences)."""
    try:
        from agent_core import connector_remediation

        result_outcome = connector_remediation.guide(
            failure_class=outcome.get("failure_class"),
            provider=cloud,
            operation=_decisive_failed_operation(outcome),
            provider_raw_text=outcome.get("last_error") or "",
            grant_reference_fields=_remediation_reference_fields(conn, org_id, cloud, row),
            requested_scopes=_split_scopes(row.get("feature_scopes")),
            generated_artifact=_render_grant_artifact_text(conn, org_id, cloud, row),
            preflight_declaration=row.get("preflight_can_create_identity"),
            cache=_DbRemediationCache(conn),
        )
        db.record_model_pass_telemetry(
            conn,
            tenant_id=org_id,
            pass_kind="connector_remediation",
            cloud=cloud,
            **result_outcome.telemetry.as_row(),
        )
        return result_outcome.result.as_dict()
    except Exception:  # noqa: BLE001
        logger.exception("connector remediation attach failed; returning validate outcome without a guide")
        return None


# --- T2 re-render and T3 escalation (unit R15 `tasks/03`, ADR 0083 §1/§3/§5) ------------
#
# `agent_core/connector_escalation.py` holds the two things that touch a model or a
# renderer's structured inputs: `render_correction` (T2, pure) and `judge_escalation` (the
# one bounded LLM call). Everything that *writes* anything — the branch/commit/PR, the
# dedup and rate-limit lookups, the `pr_review` approval, the cache growth on approval —
# lives here, exactly the way `_write_guardrail_rule_locked` already opens a PR from this
# module and the redacted-cache adapter (`_DbRemediationCache`) already lives here while
# the protocol lives in `agent_core/`. That split is what keeps
# `grep -rniE "merge|auto_merge|automerge|deploy|publish"` and the write-verb grep
# (Criteria 9 and 11) clean against `agent_core/` — there is no git, no `gh`, no cloud SDK
# call anywhere in that package.

#: The `patch_data.source` marker distinguishing a T3-opened `pr_review` row from R11's own
#: (unassigned) rows of the same `type` — never a second approval type (VD9).
CONNECTOR_ESCALATION_SOURCE = "connector_remediation_escalation"

#: Rate-limit backstop (Step 6, Criterion 8) — independent of the signature dedup above it.
_ESCALATION_RATE_LIMIT = int(os.environ.get("CONNECTOR_REMEDIATION_ESCALATION_RATE_LIMIT") or "5")
_ESCALATION_RATE_WINDOW_SECONDS = int(
    os.environ.get("CONNECTOR_REMEDIATION_ESCALATION_RATE_WINDOW_SECONDS") or "3600"
)


class ConnectorEscalationPublisher:
    """The git + `gh` side of a T3 escalation (ADR 0089).

    The base is a **no-op**: `publish(...)` returns `None`, which
    `_maybe_escalate_connector_failure` already treats as "no PR was opened". With this
    default in place a `/validate` call still builds the evidence, runs the cross-org
    dedup and the rate-limit queries, and returns — but never touches a working tree, a
    remote, or `gh`. This is what the test suite gets, so a test run can no longer mutate
    real git history (the 2026-09-04 defect).

    A hosted deployment opts in by setting `AGENT_PLATFORM_ESCALATION_PUBLISH`, which swaps
    in `_GitWorktreeEscalationPublisher`.
    """

    #: Advertised so a caller can report why T3 stopped short of a PR.
    enabled = False

    def publish(
        self,
        *,
        repo_root: Path,
        branch: str,
        evidence_relpath: str,
        evidence_markdown: str,
        commit_message: str,
        pr_title: str,
        pr_body: str,
    ) -> Optional[dict]:
        return None


class _GitWorktreeEscalationPublisher(ConnectorEscalationPublisher):
    """Opens the escalation PR without ever reading or writing `repo_root`'s own `HEAD` or
    index. A detached `git worktree` is created in a temp directory, the single evidence
    file is written and **path-scoped** added there, the branch is committed and pushed,
    `gh pr create` runs with that worktree as its cwd, and the worktree is removed.

    Never merges and never deploys (ADR 0064). Fail-open: any git/`gh` failure logs and
    returns `None`, and T3 degrades to "classified, deduped, not published"."""

    enabled = True

    def publish(
        self,
        *,
        repo_root: Path,
        branch: str,
        evidence_relpath: str,
        evidence_markdown: str,
        commit_message: str,
        pr_title: str,
        pr_body: str,
    ) -> Optional[dict]:
        from agent_core.git_context import run_command

        worktree = Path(tempfile.mkdtemp(prefix="connector-escalation-"))
        try:
            code, _, err = run_command(
                ["git", "worktree", "add", "--detach", str(worktree), "HEAD"], repo_root
            )
            if code != 0:
                logger.warning("connector escalation: worktree add failed: %s", err)
                return None
            code, _, err = run_command(["git", "checkout", "-b", branch], worktree)
            if code != 0:
                logger.warning("connector escalation: branch %s failed: %s", branch, err)
                return None

            evidence_path = worktree / evidence_relpath
            evidence_path.parent.mkdir(parents=True, exist_ok=True)
            evidence_path.write_text(evidence_markdown, encoding="utf-8")

            # Path-scoped — never `git add -A` (ADR 0089 §4).
            run_command(["git", "add", evidence_relpath], worktree)
            code, _, err = run_command(["git", "commit", "-m", commit_message], worktree)
            if code != 0:
                logger.warning("connector escalation: commit failed: %s", err)
                return None
            code, _, err = run_command(["git", "push", "-u", "origin", branch], worktree)
            if code != 0:
                logger.warning("connector escalation: push failed: %s", err)
                return None

            code, out, err = _run_gh(
                [
                    "pr", "create",
                    "--title", pr_title,
                    "--body", pr_body,
                    "--head", branch,
                ],
                cwd=worktree,
            )
            if code != 0:
                logger.warning("connector escalation: PR creation failed: %s", err or out)
                return None
            return {"pr_url": out.strip(), "branch": branch}
        finally:
            run_command(["git", "worktree", "remove", "--force", str(worktree)], repo_root)
            shutil.rmtree(worktree, ignore_errors=True)


#: Resolved once in `create_app`; the base no-op unless `AGENT_PLATFORM_ESCALATION_PUBLISH` is set.
_NULL_ESCALATION_PUBLISHER = ConnectorEscalationPublisher()


def _resolve_escalation_publisher() -> ConnectorEscalationPublisher:
    raw = os.environ.get("AGENT_PLATFORM_ESCALATION_PUBLISH", "").strip().lower()
    if raw in ("1", "true", "yes", "on"):
        return _GitWorktreeEscalationPublisher()
    return _NULL_ESCALATION_PUBLISHER


def _iso_minus_seconds(seconds: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(seconds=seconds)).isoformat()


def _t2_render_correction(
    conn, org_id: str, cloud: str, row: dict, failure_class: str, generated_artifact: Optional[str], *, force: bool
) -> Optional[dict]:
    """T2 (Step 1-3). `force=True` is how a `judge_escalation` `verdict == "rerender"` for a
    class outside the three deterministic ones reaches the renderer — still gated on the
    caller having decided to trust that verdict, never on this function re-deriving
    anything. Drops the grant to `pending` on trigger; never touches `audience` or
    `external_id` (Criterion 3 — `set_org_cloud_grant_status` has no parameter for them)."""
    from agent_core import connector_escalation

    outcome = connector_escalation.render_correction(
        failure_class,
        render_fn=lambda: _render_grant_artifact_text(conn, org_id, cloud, row),
        previous_artifact=generated_artifact,
        force=force,
    )
    if not outcome.triggered:
        return None
    db.set_org_cloud_grant_status(conn, org_id, cloud, "pending", updated_by="connector_remediation:t2")
    return {
        "corrected_artifact": outcome.corrected_artifact,
        "diff": outcome.diff,
        "message": outcome.message,
    }


def _open_connector_escalation_pr(
    repo_root: Path,
    failure_class: str,
    provider: str,
    evidence: str,
    redacted_raw_text: str,
    signature: str,
    publisher: ConnectorEscalationPublisher,
) -> Optional[dict]:
    """Builds the branch name, the one evidence file and the PR text for an escalation
    against **this** repository — never the customer's (ADR 0083 §5) — then hands them to
    `publisher` to actually write. The default publisher is a no-op (ADR 0089): a written
    report, never a renderer code diff (Review Note 3), and never a working-tree mutation
    unless a hosted deployment has opted in. A human sre_ops approver makes the actual
    renderer fix in this same PR before merging it themselves, entirely outside the
    platform (ADR 0064 — never merges, never deploys)."""
    branch = f"connector-remediation-escalation/{signature[:12]}-{int(time.time())}"
    evidence_relpath = f"docs/status/connector-remediation-escalations/{signature}.md"
    evidence_markdown = (
        "# Connector remediation escalation\n\n"
        f"**Failure class:** {failure_class}\n\n"
        f"**Provider:** {provider}\n\n"
        f"**Signature:** {signature}\n\n"
        "**Redacted provider text:**\n\n"
        f"```\n{redacted_raw_text}\n```\n\n"
        "**Evidence (model-drafted, human-ratified — never a security artifact):**\n\n"
        f"{evidence}\n\n"
        "This escalation was opened automatically by the connector remediation pass "
        "(unit R15, ADR 0083 §5). It never merges and never deploys — an sre_ops approver "
        "reviews this evidence, makes the renderer fix here if warranted, and merges it "
        "themselves through the normal GitHub flow.\n"
    )
    commit_message = f"connector-remediation: escalate {failure_class} ({provider}) {signature[:12]}"
    pr_body = (
        "Automated connector-remediation escalation (unit R15, ADR 0083 §5) — a customer's "
        "cloud connect failure looked like a provider change, not a customer configuration "
        "issue.\n\n"
        f"**Failure class:** {failure_class}\n\n**Provider:** {provider}\n\n{evidence}\n\n"
        "This PR never merges or deploys automatically. Review the evidence, make the "
        "renderer fix if warranted, and merge it yourself."
    )
    return publisher.publish(
        repo_root=repo_root,
        branch=branch,
        evidence_relpath=evidence_relpath,
        evidence_markdown=evidence_markdown,
        commit_message=commit_message,
        pr_title=f"Connector remediation escalation: {failure_class} ({provider})",
        pr_body=pr_body,
    )


def _maybe_escalate_connector_failure(
    conn,
    db_path,
    org_id: str,
    classified,
    grant_reference_fields: dict,
    evidence: str,
    publisher: ConnectorEscalationPublisher = _NULL_ESCALATION_PUBLISHER,
) -> Optional[dict]:
    """T3 (Step 4-6, VD9/VD10). Dedup by failure signature across **every** org, then a
    rate-limit backstop, before ever opening a PR — built before the first live failure,
    not after (Review Note 7). `classified` is a
    `connector_remediation.ClassifiedFailure`. `publisher` performs the git/`gh` side of
    the PR and defaults to the no-op (ADR 0089)."""
    from agent_core.connector_remediation import cache_signature_and_redacted_text

    signature, redacted_raw = cache_signature_and_redacted_text(
        classified.failure_class, classified.provider, classified.raw_text, grant_reference_fields
    )

    existing = db.find_open_connector_escalation(conn, signature)
    if existing:
        return {"status": "already_open", "approval_id": existing["id"], "pr_url": existing.get("pr_url")}

    window_start = _iso_minus_seconds(_ESCALATION_RATE_WINDOW_SECONDS)
    if db.count_recent_connector_escalations(conn, window_start) >= _ESCALATION_RATE_LIMIT:
        logger.warning("connector remediation: escalation rate limit hit; skipping T3 for %s", signature)
        return {"status": "rate_limited"}

    if not publisher.enabled:
        # No-op publisher (the default, and every test): evidence built, dedup and
        # rate-limit checked, but nothing is pushed and no approval row is created
        # (ADR 0089).
        return {"status": "disabled", "signature": signature}

    repo_root = Path(os.environ.get("AGENT_PLATFORM_REPO_ROOT") or Path.cwd())
    opened = _open_connector_escalation_pr(
        repo_root, classified.failure_class, classified.provider, evidence, redacted_raw, signature, publisher
    )
    if not opened:
        return {"status": "pr_open_failed"}

    from agent_monitoring.history import AgentHistoryEngine, AgentRunRecord

    now = _now_iso()
    run_id = str(uuid.uuid4())
    record = AgentRunRecord(
        run_id=run_id,
        tenant_id=org_id,
        repo=opened.get("branch", ""),
        pr_number=0,
        action="connector-remediation-escalation",
        deployment_model="native",
        status="pending_approval",
        started_at=now,
        completed_at=now,
        initiated_by="connector_remediation",
    )
    AgentHistoryEngine(sqlite_path=db_path).record_terminal_run(record)

    assignee, is_substitute = _resolve_org_persona_assignee(conn, org_id, "sre_ops")
    approval_id = db.create_pr_review_approval(
        conn,
        run_id,
        opened["pr_url"],
        json.dumps(
            {
                "source": CONNECTOR_ESCALATION_SOURCE,
                "signature": signature,
                "failure_class": classified.failure_class,
                "provider": classified.provider,
                "evidence": evidence,
                "redacted_provider_text": redacted_raw,
                "branch": opened.get("branch"),
                "assignee_is_substitute": is_substitute,
            }
        ),
        persona="sre_ops",
        assigned_to=assignee,
    )
    try:
        from agent_monitoring.notifications import notify_approval_created

        notify_approval_created(
            "connector_remediation_escalation",
            run_id,
            pr_url=opened["pr_url"],
            detail=f"Approval ID: {approval_id}",
            conn=conn,
            org_id=org_id,
            approval_id=approval_id,
        )
    except Exception:  # noqa: BLE001
        pass
    return {
        "status": "escalated",
        "approval_id": approval_id,
        "pr_url": opened["pr_url"],
        "assigned_to": assignee,
        "assignee_is_substitute": is_substitute,
    }


def _attach_connector_t2_t3(
    conn,
    db_path,
    org_id: str,
    cloud: str,
    row: dict,
    outcome: dict,
    generated_artifact: Optional[str],
    publisher: ConnectorEscalationPublisher = _NULL_ESCALATION_PUBLISHER,
) -> dict:
    """T2 + T3 for a non-`active` validate outcome. Never raises — same discipline as
    `_attach_connector_remediation`; a connector flow must not break because this pass
    did (ADR 0083 §Consequences). `publisher` performs T3's git/`gh` side and defaults
    to the no-op (ADR 0089)."""
    result: dict = {"t2": None, "t3": None}
    try:
        from agent_core import connector_escalation, connector_remediation

        failure_class = outcome.get("failure_class") or "unclassified"
        classified = connector_remediation.ClassifiedFailure(
            failure_class=failure_class,
            provider=cloud,
            operation=_decisive_failed_operation(outcome),
            raw_text=outcome.get("last_error") or "",
        )
        ref_fields = _remediation_reference_fields(conn, org_id, cloud, row)
        requested_scopes = _split_scopes(row.get("feature_scopes"))

        # T2's three deterministic classes (Step 1) need no model call at all.
        t2 = _t2_render_correction(conn, org_id, cloud, row, failure_class, generated_artifact, force=False)

        # The one bounded judgment call — only for a class T2 does not already cover
        # deterministically, and only when a model is actually configured (fail-open).
        judgment = None
        if failure_class not in connector_escalation.RENDER_TRIGGER_CLASSES:
            client = connector_remediation.resolve_client()
            if client is not None:
                judgment = connector_escalation.judge_escalation(
                    client, classified, generated_artifact, requested_scopes, ref_fields
                )

        if t2 is None and judgment is not None and judgment.verdict == "rerender":
            t2 = _t2_render_correction(conn, org_id, cloud, row, failure_class, generated_artifact, force=True)

        result["t2"] = t2

        if judgment is not None and judgment.verdict == "renderer_bug":
            result["t3"] = _maybe_escalate_connector_failure(
                conn, db_path, org_id, classified, ref_fields, judgment.evidence, publisher
            )
    except Exception:  # noqa: BLE001
        logger.exception("connector escalation attach failed; returning validate outcome without T2/T3")
    return result


def _validate_feature_scopes(cloud: str, scopes: Optional[List[str]]) -> List[str]:
    """The granted scopes, normalized — or a 400 naming exactly why one was refused.

    A scope that is not expressible on this cloud is **rejected, never silently dropped**:
    an admin who ticked "pipeline read" on GCP has a wrong expectation, and quietly
    ignoring it would leave them believing they granted something they did not.
    """
    requested = [str(s).strip().lower() for s in (scopes or []) if str(s).strip()]
    out: List[str] = []
    for scope in requested:
        clouds = CLOUD_GRANT_FEATURE_SCOPES.get(scope)
        if clouds is None:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Unknown feature scope '{scope}' — must be one of "
                    f"{sorted(CLOUD_GRANT_FEATURE_SCOPES)}"
                ),
            )
        if cloud not in clouds:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"feature scope '{scope}' is not available on {cloud} — it is "
                    f"{'/'.join(clouds)}-only. Azure Pipelines authenticates with an ADO "
                    "PAT and GitHub Actions with a GitHub App token, so neither is on a "
                    "cloud IAM plane and neither can be part of a cloud grant "
                    "(ADR 0078 §5)."
                ),
            )
        if scope not in out:
            out.append(scope)
    return out


_GCP_PROJECT_RE = re.compile(r"^[a-z][a-z0-9-]{4,28}[a-z0-9]$")


def _validate_binding_reference(field: str, value: str) -> None:
    """A binding is a secret-store *reference*, never a credential (ADR 0015 / ADR 0065
    §4). Accept only the shape each cloud's reference takes; a token-looking value 422s."""
    v = value.strip()
    ok = False
    if field == "key_vault_uri":
        ok = v.startswith("https://") and "vault.azure.net" in v
    elif field == "secrets_manager_arn":
        ok = v.startswith("arn:aws:secretsmanager:")
    elif field == "secret_manager_project":
        ok = bool(_GCP_PROJECT_RE.match(v))
    if not ok:
        raise HTTPException(
            status_code=422,
            detail=(
                f"{field} must be a secret-store reference "
                "(a Key Vault URI, a Secrets Manager ARN, or a GCP project id) — "
                "not a credential value (ADR 0015)."
            ),
        )


_SCP_LIKE_RE = re.compile(r"^[^@\s]+@[^:\s/]+:[^\s]+$")

EXECUTION_MODES = ("local", "hosted")


def _validate_execution_mode(value: str) -> None:
    if value not in EXECUTION_MODES:
        raise HTTPException(
            status_code=422,
            detail=f"execution_mode must be one of {list(EXECUTION_MODES)} (ADR 0070 §4), not {value!r}",
        )


def _mark_reindex_awaited_from_runtime(conn, org_id: str, repo: dict) -> None:
    """A `local` connection has no hosted worker to run the clone — record in
    `onboarding_state` that an onboard/reindex is now due *from the customer's runtime*, so
    the checklist can say so (`tasks/03` Before-you-start #3: surface it, do not silently
    do nothing, do not invent a queue)."""
    raw = repo.get("onboarding_state")
    state = json.loads(raw) if raw else {"status": "not_started", "steps": {}}
    state["awaiting_runtime"] = True
    db.update_repo_connection_onboarding_state(conn, org_id, repo["id"], json.dumps(state))


def enqueue_reindex_job(conn, org_id: str, repo: dict, initiated_by: str) -> Optional[str]:
    """The one onboard/reindex entry point — shared by the checklist onboard, the manual
    `/reindex` action, and the push-webhook fan-out (`cli.cmd_reindex_push`). Returns the
    queued job id for a `hosted` connection; for a `local` connection it enqueues **no**
    job (there is no hosted worker to run it — ADR 0070 §4), marks the reindex as awaited
    from the runtime, and returns `None`. Gating here rather than per-caller is
    `tasks/03` Before-you-start #3."""
    if (repo.get("execution_mode") or "local") == "local":
        _mark_reindex_awaited_from_runtime(conn, org_id, repo)
        return None
    return db.create_job(
        conn,
        org_id,
        action="onboard-repo",
        args_json=json.dumps({
            "argv": [
                "--repo-url", repo["remote_url"],
                "--scan-root", "src",
                "--org-id", org_id,
                "--connection-id", repo["id"],
            ]
        }),
        initiated_by=initiated_by,
    )


def local_onboard_command(org_id: str, repo: dict) -> str:
    """The exact command an admin runs on their own runtime to onboard a `local`
    connection (`tasks/03` Step 4 — what `POST …/onboard` returns and the checklist
    renders)."""
    return (
        f"agent-cli onboard --repo-url {repo['remote_url']} "
        f"--org-id {org_id} --connection-id {repo['id']}"
    )


def _validate_remote_url(url: str) -> None:
    """Write-time validation for `repo_connections.remote_url` (unit X3 / ADR 0070 §5).
    Sibling of `_validate_binding_reference` — a bad value must never reach `git clone` on
    the hosted worker, and by clone time it is already stored and already served by the
    read endpoints, so this is the only place it stays out (ADR 0070 § Rejected
    alternatives). Raises `HTTPException(422, ...)` naming what was rejected; nothing is
    stored on rejection."""
    raw = url or ""
    if raw != raw.strip():
        raise HTTPException(status_code=422, detail="remote_url must not have leading or trailing whitespace")
    v = raw
    if not v:
        raise HTTPException(status_code=422, detail="remote_url is required")
    if any(c in v for c in ("\n", "\r", "\x00")) or " " in v or "\t" in v:
        raise HTTPException(status_code=422, detail="remote_url must not contain whitespace or control characters")
    if v.startswith("-"):
        raise HTTPException(status_code=422, detail="remote_url must not begin with '-' (git argument injection)")

    scheme_match = re.match(r"^([a-zA-Z][a-zA-Z0-9+.\-]*)://", v)
    if scheme_match:
        scheme = scheme_match.group(1).lower()
        if scheme not in ("https", "ssh"):
            raise HTTPException(
                status_code=422,
                detail=(
                    f"remote_url transport '{scheme}://' is not allowed — use https:// or "
                    "ssh:// (file://, ext::, git://, http:// are rejected)"
                ),
            )
        authority = v[scheme_match.end():].split("/", 1)[0]
        # `user@`/`user:pass@` in an https authority is an embedded credential (rejected).
        # For ssh://, `git@host` is the SSH username, not a credential — allowed.
        if scheme == "https" and "@" in authority:
            raise HTTPException(
                status_code=422,
                detail="remote_url must not embed credentials (user:pass@) — inject them per-provider, never in the URL (ADR 0070 §3)",
            )
        return
    if _SCP_LIKE_RE.match(v):
        # git@host:owner/repo — the SSH SCP form; the credential is an SSH key, not in the URL.
        return
    raise HTTPException(
        status_code=422,
        detail="remote_url must be an https:// URL, an ssh:// URL, or the git@host:owner/repo form",
    )


def _repo_full_name_from_remote_url(url: str) -> Optional[str]:
    """`owner/repo` from the URL forms onboarding stores in `repo_connections.remote_url`
    (`https://host/owner/repo(.git)`, `git@host:owner/repo(.git)`). `TenantConfig.repos`
    is a list of these full-names (unit P7 task 02 — `GET /api/runtime/tenant-config`)."""
    if not url:
        return None
    v = url.strip()
    if v.endswith(".git"):
        v = v[:-4]
    if v.startswith("git@") and ":" in v:
        v = v.split(":", 1)[1]
    parts = [p for p in v.replace("://", "/").split("/") if p]
    if len(parts) >= 2:
        return "/".join(parts[-2:])
    return None


def _build_tenant_config_dict(conn, org_id: str) -> dict:
    """A `TenantConfig`-shaped dict (unit P7, ADR 0065 §3) for one hosted org
    (`org_id ≡ tenant_id`): `deployment_model` / installation id / ADO fields from the
    `org_runtime_config` store, `repos` from the org's `repo_connections`, `environment`
    carrying only the secret-store binding **reference** (ADR 0015 — never a resolved
    secret). Artifact URIs are absent by design: a hosted org's artifacts come from the
    per-run cache (ADR 0015)."""
    from agent_core.models.tenant import TenantConfig

    row = db.get_org_runtime_config(conn, org_id) or {}
    repos = []
    for rc in db.list_repo_connections(conn, org_id):
        full_name = _repo_full_name_from_remote_url(rc.get("remote_url") or "")
        if full_name:
            repos.append(full_name)

    provider = row.get("cloud_provider")
    environment = None
    if provider:
        environment = {"tenant_id": org_id, "cloud_provider": provider}
        binding_field = CLOUD_BINDING_FIELD.get(provider)
        if binding_field:
            environment[provider] = {binding_field: row.get(binding_field)}

    config = TenantConfig(
        tenant_id=org_id,
        deployment_model=row.get("deployment_model") or "B",
        github_installation_id=row.get("github_installation_id"),
        repos=repos,
        environment=environment,
        ado_organization=row.get("ado_organization"),
        ado_project=row.get("ado_project"),
    )
    return config.model_dump()


def _resolve_org_persona_assignee(conn, org_id: str, persona: str):
    """(user_id, is_substitute) for a new gate keyed to an org-scoped persona slot
    (ADR 0063 §3, generalized by ADR 0074 for `section_ratification`): the org's assigned
    `persona` slot, else the earliest org admin as substitute (ADR 0045), else
    `(None, False)` if the org has no admin at all (should not happen — the first member
    is always an admin, ADR 0045)."""
    slot = db.get_org_persona(conn, org_id, persona)
    if slot and slot.get("user_id"):
        return slot["user_id"], False
    admins = [m for m in db.list_org_members(conn, org_id) if m.get("role") == "admin"]
    if admins:
        return admins[0]["user_id"], True  # list_org_members orders by joined_at ASC
    return None, False


def _require_cloud_change_approver(conn, approval: dict, identity: Identity) -> None:
    """A `cloud_change` gate (ADR 0063 §3 / §5) may be resolved by the person it is
    assigned to (the org's SRE/Ops slot) OR by any org admin acting as substitute
    (ADR 0045). Not the dossier-bound `_require_assigned_or_substitute` — a cloud change
    has no dossier."""
    if identity is None or not identity.user_id:
        raise DossierGateForbidden("No acting identity for this cloud-change gate")
    if identity.user_id == approval.get("assigned_to"):
        return
    if db.get_org_role(conn, identity.org_id, identity.user_id) == "admin":
        return
    raise DossierGateForbidden(
        "This cloud-change proposal is not assigned to you, and you are not an org admin"
    )


def _approve_cloud_change_gate(conn, approval: dict, org_id: str, resolved_by: str, identity) -> dict:
    """Approving a `cloud_change` gate records that the plan is **sanctioned to run** — it
    applies nothing. There is no on-approve hook (ADR 0057 / R7 Review Notes): the human
    runs the `commands[]` in the coding tool's terminal, then `agent-cli infra-verify`."""
    _require_cloud_change_approver(conn, approval, identity)
    db.resolve_approval(conn, approval["id"], status="approved", resolved_by=resolved_by)
    return db.get_approval(conn, org_id, approval["id"])


def _maybe_open_closing_gate(conn, org_id: str, dossier_id: str) -> None:
    """Business Stakeholder's go/no-go (D5's "bookending" pattern) is the last gate
    resolved, once every other section is ratified — a second `feature_scope` approval,
    created only when 03/11/12/10 are all `ratified` and no such closing gate is open or
    already resolved yet."""
    dossier = db.get_dossier(conn, org_id, dossier_id)
    if not dossier or dossier["status"] != "open" or not dossier["primary_run_id"]:
        return
    sections = json.loads(dossier["sections_json"])
    if any(sections.get(s) != "ratified" for s in ("03", "11", "12", "10")):
        return
    existing = [
        a for a in db.list_approvals(conn, org_id)
        if a["run_id"] == dossier["primary_run_id"] and a["type"] == "feature_scope"
    ]
    if not existing or any(g["status"] == "pending" for g in existing):
        # No opening gate yet (shouldn't happen — it's created alongside feature_spec),
        # or it's still unresolved: the closing go/no-go can't be the next gate to act
        # on while an earlier feature_scope approval is still open.
        return
    if len(existing) >= 2:
        return  # the opening gate plus the closing gate already exist
    claims = json.loads(dossier["claims_json"] or "{}")
    closing_gate_id = db.create_approval(
        conn, dossier["primary_run_id"], "feature_scope", None,
        persona="business_stakeholder", assigned_to=claims.get("business_stakeholder"),
    )
    # unit S6 trigger 2 (Review Note 12): the closing go/no-go is a covered gate too — if
    # business_stakeholder is on auto, it is auto-resolved like the opening one.
    _enqueue_auto_persona_decision(
        conn, org_id, dossier["id"], "business_stakeholder", closing_gate_id
    )


def _enqueue_auto_persona_decision(
    conn, org_id: str, dossier_id: str, persona: str, approval_id: str, initiated_by: Optional[str] = None
) -> Optional[str]:
    """unit S6 (ADR 0053 §4): if `persona` is on auto for this dossier, enqueue one
    `auto-persona-decision` job to resolve `approval_id` from a model recommendation
    under the standing delegation. No-op (returns None) when no delegation exists — a
    covered gate on a non-auto persona is resolved by a human as before.

    Called from two places: `POST .../auto-delegations` (for gates already pending when
    auto is switched on) and every dossier-gate `create_approval` site (for gates that
    open while a delegation is active — task 02 trigger 2)."""
    delegations = {d["persona"] for d in db.list_persona_delegations(conn, dossier_id)}
    if persona not in delegations:
        return None
    return db.create_job(
        conn,
        org_id,
        action="auto-persona-decision",
        args_json=json.dumps(
            {
                "argv": [
                    "--dossier-id", dossier_id,
                    "--persona", persona,
                    "--org-id", org_id,
                    "--approval-id", approval_id,
                ]
            }
        ),
        initiated_by=initiated_by or "auto-delegation",
    )


def _approve_dossier_gate(conn, approval: dict, org_id: str, resolved_by: str, identity: "Identity") -> dict:
    dossier = db.get_dossier_by_run_id(conn, org_id, approval["run_id"]) if approval["run_id"] else None
    if not dossier:
        raise LookupError(f"No dossier found for approval {approval['id']}")
    _require_assigned_or_substitute(conn, dossier, approval["persona"], identity)

    db.resolve_approval(conn, approval["id"], status="approved", resolved_by=resolved_by)

    if approval["type"] == "feature_scope":
        sections = json.loads(dossier["sections_json"])
        if sections.get("01") == "ratified":
            # A second feature_scope approval on this dossier is the closing go/no-go —
            # the first one (created at open) already ratified section 01.
            db.close_dossier(conn, org_id, dossier["id"])
        else:
            sections["01"] = "ratified"
            db.update_dossier_sections(conn, org_id, dossier["id"], sections)
    else:
        sections = json.loads(dossier["sections_json"])
        sections[DOSSIER_GATE_SECTION[approval["type"]]] = "ratified"
        db.update_dossier_sections(conn, org_id, dossier["id"], sections)
        _maybe_open_closing_gate(conn, org_id, dossier["id"])

    return db.get_approval(conn, org_id, approval["id"])


def _require_section_ratification_approver(conn, approval: dict, identity: Identity) -> None:
    """A `section_ratification` gate is self-service for every persona except `sre_ops`
    (unit D4, ADR 0074) — a no-op here for those, exactly as D1 built it. For
    `persona == "sre_ops"` it mirrors `_require_cloud_change_approver`: the assignee or
    any org admin, else refuse. Branches on `approval["persona"]`, never on
    `arc42_section` — any current or future section ratified under `sre_ops` inherits
    the gate for free, and 01/03/12/10 (and 11 under any other persona) stay unpermissioned."""
    if approval.get("persona") != "sre_ops":
        return
    if identity is None or not identity.user_id:
        raise DossierGateForbidden("No acting identity for this sre_ops ratification gate")
    if identity.user_id == approval.get("assigned_to"):
        return
    if db.get_org_role(conn, identity.org_id, identity.user_id) == "admin":
        return
    raise DossierGateForbidden(
        "This ratification is not assigned to you, and you are not an org admin"
    )


def _require_pr_review_escalation_approver(conn, approval: dict, identity: Identity) -> None:
    """A `pr_review` gate is open to any org member by default (ADR 0064 §4) — R11's own
    rows stay exactly that way (`persona` NULL). A T3 escalation (unit R15 `tasks/03`,
    ADR 0083 §5) is the one `pr_review` row routed to a slot: `persona == "sre_ops"`, and
    this mirrors `_require_section_ratification_approver`'s `sre_ops` branch exactly — the
    assignee or any org admin, else refuse. Branches on `approval["persona"]`, never on
    `patch_data`'s `source` marker, so the gate is enforced the same way regardless of
    which producer opened the row."""
    if approval.get("persona") != "sre_ops":
        return
    if identity is None or not identity.user_id:
        raise DossierGateForbidden("No acting identity for this sre_ops escalation gate")
    if identity.user_id == approval.get("assigned_to"):
        return
    if db.get_org_role(conn, identity.org_id, identity.user_id) == "admin":
        return
    raise DossierGateForbidden(
        "This escalation is not assigned to you, and you are not an org admin"
    )


def _approve_section_ratification(conn, approval: dict, org_id: str, resolved_by: str) -> dict:
    """Resolve a `section_ratification` gate (unit D1, ADR 0047 §5). The **only** code
    path that moves a `baseline_sections` row to `status='ratified'`, and it writes
    `ratified_against_version` = the section's `version` at resolve time.

    If the section's `version` has moved since the gate opened, the gate is
    stale-on-arrival: refuse the resolve rather than ratify against the old version
    (tasks/02 Before-you-start #2). This is a hard refuse, not staleness *behaviour* —
    nothing is re-queued, flagged, or annotated (ADR 0039, unit D3)."""
    payload = json.loads(approval["patch_data"] or "{}")
    section = db.get_baseline_section_by_id(conn, org_id, payload.get("baseline_section_id"))
    if not section:
        raise LookupError(
            f"baseline section {payload.get('baseline_section_id')!r} for this ratification gate not found"
        )
    if section["version"] != payload.get("target_version"):
        raise ValueError(
            f"section {section['arc42_section']} is now v{section['version']}, but this "
            f"ratification gate was opened against v{payload.get('target_version')} — open a "
            f"fresh gate against the current version"
        )
    db.ratify_baseline_section(
        conn,
        org_id,
        section_id=section["id"],
        ratified_against_version=section["version"],
        ratified_by=resolved_by,
    )
    db.resolve_approval(conn, approval["id"], status="approved", resolved_by=resolved_by)
    # Snapshot what was signed onto the record (unit D3, VD3) — `baseline_sections`
    # overwrites `text` in place on a version bump, so "the version you signed" needs a
    # body here, not just a number.
    db.set_ratification_snapshot(
        conn, approval["id"], text=section["text"], version=section["version"]
    )
    return db.get_approval(conn, org_id, approval["id"])


def _approve_profile_ratification(conn, approval: dict, org_id: str, resolved_by: str) -> dict:
    """Resolve a `profile_ratification` gate (unit D6, ADR 0071 §5, tasks/02 Step 5).
    Unassigned by default, admin-resolvable — no special approver check beyond the
    normal pending-approval-resolve permission any member already has (spec Step 5)."""
    payload = json.loads(approval["patch_data"] or "{}")
    db.ratify_profile_answers(
        conn,
        org_id,
        product_profile_id=payload.get("product_profile_id"),
        category=payload.get("category"),
        ratified_by=resolved_by,
        target_versions=payload.get("target_versions") or {},
    )
    db.resolve_approval(conn, approval["id"], status="approved", resolved_by=resolved_by)
    return db.get_approval(conn, org_id, approval["id"])


def _reject_dossier_gate(conn, approval: dict, org_id: str, reason: str, resolved_by: str) -> dict:
    db.resolve_approval(conn, approval["id"], status="rejected", reason=reason, resolved_by=resolved_by)
    return db.get_approval(conn, org_id, approval["id"])


def approve_approval(conn, org_id: str, approval_id: str, resolved_by: str, identity: Optional["Identity"] = None) -> dict:
    approval = db.get_approval(conn, org_id, approval_id)
    if not approval:
        raise LookupError(f"Approval {approval_id} not found")
    if approval["status"] != "pending":
        raise ValueError(f"Approval {approval_id} is not pending (status={approval['status']})")

    if approval["type"] == "code_correction_patch":
        return _approve_patch_approval(conn, approval, org_id, resolved_by)
    if approval["type"] == "policy_guardrail":
        return _approve_guardrail_approval(conn, approval, org_id, resolved_by)
    if approval["type"] == "feature_spec_build":
        return _approve_feature_spec_build_approval(conn, approval, org_id, resolved_by)
    if approval["type"] == "pr_review":
        if approval.get("persona") == "sre_ops":
            # Unit R15 `tasks/03`, ADR 0083 §5: a T3 escalation shares R11's `pr_review`
            # type but is routed to a slot, so it is gated before it is resolved — R11's
            # own (unassigned) rows fall through to `_approve_pr_review` unchanged.
            _require_pr_review_escalation_approver(conn, approval, identity)
            return _approve_connector_escalation(conn, approval, org_id, resolved_by)
        return _approve_pr_review(conn, approval, org_id, resolved_by)
    if approval["type"] in DOSSIER_GATE_TYPES:
        return _approve_dossier_gate(conn, approval, org_id, resolved_by, identity)
    if approval["type"] == CLOUD_CHANGE_GATE_TYPE:
        return _approve_cloud_change_gate(conn, approval, org_id, resolved_by, identity)
    if approval["type"] == SECTION_RATIFICATION_GATE:
        _require_section_ratification_approver(conn, approval, identity)
        return _approve_section_ratification(conn, approval, org_id, resolved_by)
    if approval["type"] == PROFILE_RATIFICATION_GATE:
        return _approve_profile_ratification(conn, approval, org_id, resolved_by)

    code, out, err = _run_gh(["pr", "merge", approval["pr_url"], "--merge"])
    if code != 0:
        raise RuntimeError(f"gh pr merge failed: {err or out}")

    db.resolve_approval(conn, approval_id, status="approved", resolved_by=resolved_by)
    return db.get_approval(conn, org_id, approval_id)


def reject_approval(
    conn, org_id: str, approval_id: str, reason: str, resolved_by: str, identity: Optional["Identity"] = None
) -> dict:
    if not reason or not reason.strip():
        raise ValueError("A reject reason is required")

    approval = db.get_approval(conn, org_id, approval_id)
    if not approval:
        raise LookupError(f"Approval {approval_id} not found")
    if approval["status"] != "pending":
        raise ValueError(f"Approval {approval_id} is not pending (status={approval['status']})")

    if approval["type"] == "pr_review":
        if approval.get("persona") == "sre_ops":
            # Unit R15 `tasks/03`: same routing gate as the approve branch above.
            _require_pr_review_escalation_approver(conn, approval, identity)
            return _reject_connector_escalation(conn, approval, org_id, reason, resolved_by)
        # Unit R11 / ADR 0064: record the rejection, then enqueue `impact-pr-publish`
        # which posts the ADR 0013 blocking comment to the PR (installation token, in the
        # worker — never the `gh` CLI path below).
        from agent_core.orchestrator import enqueue_job

        db.resolve_approval(
            conn, approval_id, status="rejected", reason=reason, resolved_by=resolved_by
        )
        if approval["run_id"]:
            db.record_run_complete(
                conn, approval["run_id"], status="rejected", error=f"Rejected: {reason}"
            )
        try:
            enqueue_job(
                "impact-pr-publish",
                ["--approval-id", approval_id, "--decision", "reject", "--tenant-id", org_id],
                org_id,
            )
        except Exception:
            logger.exception("impact-pr-publish enqueue failed for rejected pr_review %s", approval_id)
        return db.get_approval(conn, org_id, approval_id)
    if approval["type"] in (
        "code_correction_patch",
        "feature_spec_build",
        "policy_guardrail",
        SECTION_RATIFICATION_GATE,
        PROFILE_RATIFICATION_GATE,
    ):
        # section_ratification / profile_ratification: rejecting closes the approval;
        # the underlying row(s) stay `observed`, no version change, nothing else touched
        # (unit D1 ADR 0047 §5 / unit D6 ADR 0071 §5). No branch/PR exists yet at this
        # stage — nothing to close on GitHub, just record it. `feature_spec_build`/
        # `policy_guardrail` share this path with `code_correction_patch`: the generic
        # fallthrough below assumes a `pr_url`, which none of these have yet.
        if approval["type"] == SECTION_RATIFICATION_GATE:
            _require_section_ratification_approver(conn, approval, identity)
        db.resolve_approval(conn, approval_id, status="rejected", reason=reason, resolved_by=resolved_by)
        if approval["run_id"]:
            db.record_run_complete(conn, approval["run_id"], status="rejected", error=f"Rejected: {reason}")
        return db.get_approval(conn, org_id, approval_id)
    if approval["type"] in DOSSIER_GATE_TYPES:
        dossier = db.get_dossier_by_run_id(conn, org_id, approval["run_id"]) if approval["run_id"] else None
        if not dossier:
            raise LookupError(f"No dossier found for approval {approval['id']}")
        _require_assigned_or_substitute(conn, dossier, approval["persona"], identity)
        return _reject_dossier_gate(conn, approval, org_id, reason, resolved_by)
    if approval["type"] == CLOUD_CHANGE_GATE_TYPE:
        # Rejecting a cloud-change proposal records the plan is not sanctioned. Nothing to
        # act on externally — the draft PR (if any) is left for a human to close.
        _require_cloud_change_approver(conn, approval, identity)
        db.resolve_approval(conn, approval_id, status="rejected", reason=reason, resolved_by=resolved_by)
        if approval["run_id"]:
            db.record_run_complete(conn, approval["run_id"], status="rejected", error=f"Rejected: {reason}")
        return db.get_approval(conn, org_id, approval_id)

    # ADR 0013: rejection pushes a blocking comment back to the PR — the same write-back
    # channel approval already uses (ADR 0001) — but does not close the PR or otherwise
    # act on it; that's a larger decision the ADR explicitly leaves open. D6: link to the
    # app only, no approve/reject affordance in the comment itself.
    comment_lines = [
        "🚫 **Rejected — blocking**",
        "",
        "This change was rejected during human review in the Agent Platform and should "
        "not be merged as-is.",
        "",
        f"**Reason:** {reason}",
    ]
    app_base_url = os.environ.get("AGENT_MONITORING_APP_BASE_URL")
    if app_base_url:
        comment_lines += ["", f"View in Agent Platform: {app_base_url}/orgs/{org_id}/approvals"]

    code, out, err = _run_gh(["pr", "comment", approval["pr_url"], "--body", "\n".join(comment_lines)])
    if code != 0:
        raise RuntimeError(f"gh pr comment failed: {err or out}")

    db.resolve_approval(conn, approval_id, status="rejected", reason=reason, resolved_by=resolved_by)
    return db.get_approval(conn, org_id, approval_id)


def _check_csrf(identity: Identity, provided: Optional[str]) -> None:
    """CSRF only applies to cookie-authenticated requests (D9/ADR 0020) — a bearer PAT
    has no ambient browser credential for a forged cross-site request to ride on, so it
    is exempt by construction."""
    if identity.auth_source != "cookie":
        return
    if not provided or not identity.csrf or not hmac.compare_digest(provided, identity.csrf):
        raise HTTPException(status_code=403, detail="CSRF token missing or invalid")


def get_identity(request: Request) -> Identity:
    """The one auth dependency for every `/api/*` route (phase-b/12). Two extractors —
    a session cookie or an `Authorization: Bearer` PAT — both resolving to the same
    (user, org) shape; `auth_source` only gates CSRF enforcement. There is no
    unauthenticated path: a request with neither credential is a 401.

    Hoisted to module scope (not a closure over `create_app`) so the test suite can
    target this exact callable in `app.dependency_overrides[get_identity]` (VD2).

    Fail-closed (ADR 0042 decision 2): credential verification is a local DB read; if
    that read *raises* (DB unreachable, partial outage) the request gets a 503, never a
    fall-through to a resolved identity and never a silent 401 that hides an infra fault.
    """
    auth_config: AuthConfig = request.app.state.auth_config
    db_path = request.app.state.db_path

    cookie_token = request.cookies.get(auth.SESSION_COOKIE_NAME)
    if cookie_token:
        payload = auth.decode_session_token(auth_config, cookie_token)
        if payload:
            try:
                conn = db.get_connection(db_path)
                try:
                    user = db.get_user(conn, payload["sub"])
                finally:
                    conn.close()
            except Exception as exc:  # noqa: BLE001 — fail closed, never a partial Identity
                raise HTTPException(status_code=503, detail="Cannot verify credential") from exc
            return Identity(
                org_id=payload["org_id"],
                user_id=payload["sub"],
                email=user["email"] if user else None,
                auth_source="cookie",
                csrf=payload.get("csrf"),
            )

    authz_header = request.headers.get("authorization", "")
    if authz_header.lower().startswith("bearer "):
        token = authz_header[len("bearer "):].strip()
        token_hash = auth.hash_api_token(token)
        try:
            conn = db.get_connection(db_path)
            try:
                token_row = db.get_api_token_by_hash(conn, token_hash)
                if token_row and (not token_row["expires_at"] or token_row["expires_at"] > _now_iso()):
                    db.touch_api_token(conn, token_row["id"])
                    user = db.get_user(conn, token_row["user_id"])
                    identity = Identity(
                        org_id=token_row["org_id"],
                        user_id=token_row["user_id"],
                        email=user["email"] if user else None,
                        auth_source="bearer",
                    )
                else:
                    identity = None
            finally:
                conn.close()
        except Exception as exc:  # noqa: BLE001 — fail closed on an unverifiable credential
            raise HTTPException(status_code=503, detail="Cannot verify credential") from exc
        if identity is not None:
            return identity

    raise HTTPException(status_code=401, detail="Authentication required")


def require_csrf_header(request: Request, identity: Identity = Depends(get_identity)) -> Identity:
    _check_csrf(identity, request.headers.get("x-csrf-token"))
    return identity


def _require_org_membership(conn, identity: Identity, org_id: str) -> dict:
    """Permission-denied distinguishable from not-found (spec-plan.md Implementation
    Plan step 8): an org that doesn't exist is 404; an org that exists but the caller
    isn't a member of is 403. Only used for routes that name an org explicitly in the
    path — the run/job/approval routes never let the caller name an org at all, so
    there's no "exists but not yours" case to distinguish there."""
    org = db.get_org(conn, org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Org not found")
    if not db.is_org_member(conn, org_id, identity.user_id):
        raise HTTPException(status_code=403, detail="Not a member of this org")
    return org


def _require_org_admin(conn, identity: Identity, org_id: str) -> dict:
    """Admin-only org-configuration mutations (phase-b/10 unit S1, VD3/VD4). Keeps
    `_require_org_membership`'s 404-vs-403 split: an absent org is 404; a member who
    is not an admin — and a non-member — is 403 (the membership check runs first).
    Reads and approval resolve/reject deliberately do NOT use this (VD3 — who decides
    an approval is unit S3's call)."""
    org = _require_org_membership(conn, identity, org_id)
    if db.get_org_role(conn, org_id, identity.user_id) != "admin":
        raise HTTPException(status_code=403, detail="Admin role required")
    return org


# --- The cloud-grant delegation capability (unit R14, spec phase-b/32 tasks/02, ADR 0082 §3) --
#
# The first capability in the product that is not an org session. It authorizes a closed,
# exhaustive list — read this grant, read its template, submit its paste-back, run its
# validate — for exactly one `(org, cloud)`. Every other route keeps `_require_org_admin`
# / `_require_org_membership`; a delegation JWT presented to one of those is not a PAT
# hash, so `get_identity` 401s it. That is the refusal matrix, enforced by construction.

_DELEGATION_REJECTED = (
    "This connection link is invalid, has expired, or has been revoked. Ask the person "
    "who sent it to you to issue a new one."
)


class _GrantActor:
    """Who is acting on a cloud grant: an org admin, or a delegation capability. `actor`
    is what lands in the evidence / `updated_by` column — the admin's user id, or
    `delegation:<jti>` so a delegated action is attributed to the link, never to the admin
    who issued it (ADR 0082 §3)."""

    __slots__ = ("is_delegate", "actor", "identity")

    def __init__(self, *, is_delegate: bool, actor: str, identity: Optional[Identity] = None):
        self.is_delegate = is_delegate
        self.actor = actor
        self.identity = identity


def _delegation_state(row: Optional[dict]) -> Optional[dict]:
    """The wait state for the delegated cloud step (ADR 0082 §3), derived entirely from
    the grant row (spec VD1) so the issuing admin sees it identically from any device.
    `None` until a link has been issued. Never exposes the `jti` or the token — only who,
    when, opened-or-not, expiry, and whether the link is still live."""
    if not row or not row.get("delegation_issued_at"):
        return None
    expires_at = row.get("delegation_expires_at")
    revoked_at = row.get("delegation_revoked_at")
    active = (
        bool(row.get("delegation_jti"))
        and not revoked_at
        and bool(expires_at)
        and expires_at > _now_iso()
    )
    return {
        "recipient": row.get("delegation_recipient"),
        "issued_by": row.get("delegation_issued_by"),
        "issued_at": row.get("delegation_issued_at"),
        "expires_at": expires_at,
        "opened_at": row.get("delegation_opened_at"),
        "revoked_at": revoked_at,
        "active": active,
    }


def _delegation_claims(request: Request) -> Optional[dict]:
    """A structurally-valid, correctly-purposed, unexpired delegation token's claims, if
    the request carries one as `Authorization: Bearer` — else `None`. `None` covers a bad
    signature, a tampered payload, an expired `exp`, a wrong purpose, and simply no bearer
    at all (a PAT falls through here and is handled by `get_identity`)."""
    authz = request.headers.get("authorization", "")
    if not authz.lower().startswith("bearer "):
        return None
    raw = authz[len("bearer "):].strip()
    return auth.decode_cloud_delegation_token(request.app.state.auth_config, raw)


def _authorize_cloud_grant_action(
    request: Request, conn, org_id: str, cloud: str, *, mutating: bool
) -> _GrantActor:
    """Authorize one of the four operations a delegation capability may reach. A valid
    capability is accepted only when its `org_id`/`cloud` match this route AND its `jti`
    still equals `org_cloud_grants.delegation_jti` AND the row is neither revoked nor past
    `delegation_expires_at` — a live DB read every request, so a revoke or a re-issue
    lands within the same cycle (Evaluation Criteria 4, 6). Otherwise: the hosted identity
    (`get_identity`) + the org-admin check (ADR 0045), plus a CSRF header for a mutating
    call from a cookie session."""
    claims = _delegation_claims(request)
    if claims is not None:
        row = db.get_org_cloud_grant(conn, org_id, cloud)
        current = str((row or {}).get("delegation_jti") or "")
        presented = str(claims.get("jti") or "")
        ok = (
            claims.get("org_id") == org_id
            and claims.get("cloud") == cloud
            and row is not None
            and current != ""
            and hmac.compare_digest(current, presented)
            and not row.get("delegation_revoked_at")
            and bool(row.get("delegation_expires_at"))
            and row["delegation_expires_at"] > _now_iso()
        )
        if not ok:
            raise HTTPException(status_code=403, detail=_DELEGATION_REJECTED)
        return _GrantActor(is_delegate=True, actor=f"delegation:{current}")

    identity = get_identity(request)
    _require_org_admin(conn, identity, org_id)
    if mutating:
        _check_csrf(identity, request.headers.get("x-csrf-token"))
    return _GrantActor(is_delegate=False, actor=identity.user_id or "", identity=identity)


def _require_session_repo_root(app: FastAPI) -> Path:
    """Phase D spec 09 (task 02): the three session routes that touch the repo's
    `session-digests/` doc root (close, digest PATCH, /api/files/context) need a real
    filesystem path. User-confirmed for this pass: a single `AGENT_REPO_ROOT` env var,
    read once at process start into `app.state.session_repo_root` — local/single-repo
    deployments only, not a per-org resolver (none exists in this codebase yet)."""
    repo_root = app.state.session_repo_root
    if repo_root is None:
        raise HTTPException(
            status_code=503,
            detail="Session digests are unavailable: AGENT_REPO_ROOT is not configured on this server",
        )
    return repo_root


def _materialize_and_index_session_digests(repo_root: Path, sessions_with_digests: list) -> None:
    """The one materialisation+reindex sequence shared by every session-digest write path
    (standalone close route, digest PATCH, and the dossier-close hook). Re-projects every
    session in the org and rebuilds the bridge with the `session-digests/` root added —
    `DEFAULT_DOC_ROOTS` itself is never mutated (spec 09 task 01 invariant)."""
    from agent_core.context import docs_bridge

    docs_bridge.materialize_session_digests(repo_root, sessions_with_digests)
    docs_bridge.build_index(
        repo_root,
        doc_roots=docs_bridge.DEFAULT_DOC_ROOTS + (docs_bridge.SESSION_DIGESTS_ROOT,),
    )


def _write_session_digest_stage1(conn, org_id: str, session_id: str, closed_at: str):
    """Stage 1 (spec 09 task 03, D9 / ADR 0049): render the deterministic digest for a
    just-closed session and persist it. Returns `(session_row, sessions_with_digests)`;
    the caller materialises once it has a `repo_root`. Never calls a model."""
    from agent_core.agents import session_digest as session_digest_mod
    from agent_core.context import docs_bridge

    runs = db.list_session_runs(conn, session_id)
    context_jsons = [db.get_context_snapshot(conn, r["run_id"]) for r in runs]
    session = db.get_session(conn, org_id, session_id)
    digest_markdown = session_digest_mod.render_digest(session, runs, context_jsons)
    expires_at = session_digest_mod.compute_expires_at(closed_at)
    db.save_session_digest(
        conn,
        session_id,
        digest_markdown,
        digest_path=f"{docs_bridge.SESSION_DIGESTS_ROOT}/{session_id}.md",
        expires_at=expires_at,
    )
    session = db.get_session(conn, org_id, session_id)
    return session, db.list_org_sessions_with_digests(conn, org_id)


def _close_bound_session_for_dossier(conn, app: FastAPI, org_id: str, dossier: dict, resolved_by: str) -> None:
    """A session binds 1:1 to a Feature Dossier (D7 / ADR 0049): when the dossier's
    closing go/no-go gate is approved, close the bound session, write the Stage-1
    deterministic digest inline (never blocking, never failing the gate), and enqueue the
    Stage-2 `write-session-digest` job. Every failure path here is swallowed — the gate
    approval is the user's action; the digest is a side effect."""
    session = db.get_session_by_dossier_id(conn, org_id, dossier["id"])
    if not session or session.get("closed_at"):
        return  # no bound session (dossier predates task 03), or already closed

    closed_at = _now_iso()
    db.close_session(conn, session["id"], org_id, closed_at)

    sessions_with_digests = None
    try:
        _session, sessions_with_digests = _write_session_digest_stage1(
            conn, org_id, session["id"], closed_at
        )
    except Exception:
        logger.exception(
            "Stage-1 session digest failed for dossier %s; session %s closed without a digest",
            dossier["id"], session["id"],
        )

    repo_root = app.state.session_repo_root
    if repo_root is None:
        logger.warning(
            "AGENT_REPO_ROOT unset — session digest for dossier %s not materialised", dossier["id"]
        )
    elif sessions_with_digests is not None:
        try:
            _materialize_and_index_session_digests(repo_root, sessions_with_digests)
        except Exception:
            logger.exception("session-digest materialisation failed for dossier %s", dossier["id"])

    try:
        db.create_job(
            conn, org_id, action="write-session-digest",
            args_json=json.dumps({"argv": ["--session-id", session["id"], "--org-id", org_id]}),
            initiated_by=resolved_by,
        )
    except Exception:
        logger.exception("failed to enqueue write-session-digest job for dossier %s", dossier["id"])


SPA_DIST_DIR = Path(__file__).parent / "frontend" / "dist"


def create_app(
    db_path: Optional[Path] = None,
    enable_worker_pool: bool = True,
    enable_digest_scheduler: bool = True,
    enable_scheduler_loop: bool = True,
) -> FastAPI:
    # Orchestrator v1's JobWorkerPool (agent_core/orchestrator.py) runs inside this
    # process — `agent-cli serve` is the only long-running process this wedge has, so
    # that's where the background job dispatcher lives too, started/stopped via the
    # app's lifespan. `enable_worker_pool=False` lets callers (or tests, if they ever
    # start using TestClient's context-manager form, which triggers lifespan) opt out
    # without needing a separate create_app variant.
    worker_pool = None
    if enable_worker_pool:
        from agent_core.orchestrator import JobWorkerPool

        worker_pool = JobWorkerPool(
            max_workers=int(os.environ.get("AGENT_ORCHESTRATOR_MAX_WORKERS", "2")),
            max_per_tenant=int(os.environ.get("AGENT_ORCHESTRATOR_MAX_PER_TENANT", "1")),
            agent_cli_command=os.environ.get("AGENT_ORCHESTRATOR_CLI_COMMAND", "agent-cli"),
            db_path=db_path,
        )

    # ADR 0023: digest-frequency notification email is a second daemon thread in this
    # same process, started/stopped the same way as worker_pool. In local/CLI mode (ADR
    # 0016) no conn/org_id ever reach notify_approval_created, so nothing is ever queued
    # and each pass is a harmless no-op — no need to gate this on auth mode.
    digest_scheduler = None
    if enable_digest_scheduler:
        from agent_core.orchestrator import DigestScheduler

        digest_scheduler = DigestScheduler(
            interval_seconds=float(os.environ.get("AGENT_DIGEST_INTERVAL_SECONDS", "3600")),
            db_path=db_path,
        )

    # Phase 4 spec 03 (Scheduled Audit Runner): a third daemon thread in this same
    # process, started/stopped the same way as worker_pool and digest_scheduler — the
    # shared cron trigger Cases 6/7 depend on. Only ever writes `jobs` rows via
    # enqueue_job(); never executes a scheduled action directly.
    scheduler_loop = None
    if enable_scheduler_loop:
        from agent_core.scheduler import SchedulerLoop

        scheduler_loop = SchedulerLoop(
            poll_interval=float(os.environ.get("AGENT_SCHEDULER_POLL_INTERVAL_SECONDS", "60")),
            db_path=db_path,
        )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if worker_pool:
            worker_pool.start()
        if digest_scheduler:
            digest_scheduler.start()
        if scheduler_loop:
            scheduler_loop.start()
        yield
        if worker_pool:
            worker_pool.stop()
        if digest_scheduler:
            digest_scheduler.stop()
        if scheduler_loop:
            scheduler_loop.stop()

    # Read once at process start (D11) — every request below consults this same
    # cached value, never re-reads config, never infers the mode from OIDC presence.
    # `hosted` with incomplete OIDC config raises here, failing the app's construction
    # (and therefore `agent-cli serve`'s boot) rather than serving unauthenticated.
    auth_config: AuthConfig = auth.load_auth_config()

    # Phase D spec 09 (task 02): session digests and file-context retrieval need a
    # filesystem path to the repo being worked on (to write/read `session-digests/*.md`
    # so docs_bridge can index them) — no per-org/per-repo filesystem resolver exists
    # anywhere else in this codebase (repo_connections only stores a remote_url and a
    # secrets-ref, never a local checkout path). Read once at process start, same
    # single-config-read convention as auth_config just above. `None` when unset — the
    # three routes that need it degrade to a clear 503 rather than a repo_root of ".".
    # User-confirmed scope for this pass: local/single-repo deployments only.
    repo_root_env = os.environ.get("AGENT_REPO_ROOT")
    session_repo_root: Optional[Path] = Path(repo_root_env).resolve() if repo_root_env else None

    app = FastAPI(title="Agent Monitoring Platform", lifespan=lifespan)
    app.state.db_path = db_path
    app.state.worker_pool = worker_pool
    app.state.digest_scheduler = digest_scheduler
    app.state.scheduler_loop = scheduler_loop
    app.state.auth_config = auth_config
    app.state.session_repo_root = session_repo_root
    # T3 connector-escalation git/`gh` publisher — the no-op base unless a hosted
    # deployment sets AGENT_PLATFORM_ESCALATION_PUBLISH (ADR 0089). Off by default so a
    # `/validate` call — including one made by the test suite — never mutates this repo.
    app.state.connector_escalation_publisher = _resolve_escalation_publisher()

    # Both no-ops unless their env var is set — see agent_monitoring/telemetry.py.
    telemetry.configure_azure_monitor(app)
    telemetry.configure_debug_capture(app)

    # The SPA bundle shipped ~242 KB uncompressed (~73 KB gzipped) because nothing
    # compressed it — the single biggest item on a cold dashboard load. 500 bytes is
    # above the point where framing overhead stops paying for itself, and text/event-stream
    # is excluded automatically by Starlette (it never buffers a streaming response).
    app.add_middleware(GZipMiddleware, minimum_size=500)

    # CORS for the Vite dev server (`npm run dev`, default port 5173) hitting /api/* on
    # this process's port (default 8000) during local frontend development. Backend still
    # binds 127.0.0.1 only (see agent-cli serve) — this only widens which *origins* on the
    # same machine may call it, not which hosts can reach it.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
        allow_credentials=True,
    )

    from authlib.integrations.starlette_client import OAuth
    from starlette.middleware.sessions import SessionMiddleware

    # Transient storage for the OIDC authorization-code+PKCE round trip's
    # state/nonce/code_verifier only — unrelated to, and a different cookie than,
    # the long-lived HttpOnly session cookie auth.py issues on a successful callback.
    app.add_middleware(
        SessionMiddleware,
        secret_key=auth_config.session_secret,
        session_cookie="agent_platform_oauth_state",
        max_age=600,
        same_site="lax",
        https_only=True,
    )

    oauth = OAuth()
    oauth.register(
        name="oidc",
        server_metadata_url=f"{auth_config.oidc_issuer.rstrip('/')}/.well-known/openid-configuration",
        client_id=auth_config.oidc_client_id,
        client_secret=auth_config.oidc_client_secret,
        client_kwargs={"scope": "openid email profile", "code_challenge_method": "S256"},
    )
    oauth_client = oauth.oidc

    def get_conn():
        conn = db.get_connection(app.state.db_path)
        try:
            yield conn
        finally:
            conn.close()

    # --- Auth (D1/D9/D11, ADR 0020) --------------------------------------

    def _me_payload(conn, identity: Identity, org_id: Optional[str] = None) -> dict:
        """Shared by `GET /api/me` and `POST /api/session/switch-org` so there is one
        representation of the identity shape, not two (spec-plan.md task 01 step 1).
        `org_id` overrides `identity.org_id` for the switch-org response, where the new
        cookie's org differs from the `Identity` resolved from the *old* cookie earlier
        in the same request."""
        effective_org = org_id or identity.org_id
        orgs = [
            {
                "id": o["id"],
                "name": o["name"],
                "role": db.get_org_role(conn, o["id"], identity.user_id),
            }
            for o in db.list_orgs_for_user(conn, identity.user_id)
        ]
        return {
            "user_id": identity.user_id,
            "org_id": effective_org,
            # Caller's role in the *effective* org (Review Note 7 — per-current-org, not
            # global). Drives the SPA's admin-control gating; server-enforced by
            # `_require_org_admin` (ADR 0045, spec phase-b/10).
            "role": db.get_org_role(conn, effective_org, identity.user_id),
            "orgs": orgs,
        }

    @app.get("/api/me")
    def api_me(identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            return _me_payload(conn, identity)
        finally:
            conn.close()

    @app.post("/auth/logout")
    def auth_logout():
        resp = JSONResponse({"ok": True})
        resp.delete_cookie(auth.SESSION_COOKIE_NAME)
        resp.delete_cookie(auth.CSRF_COOKIE_NAME)
        return resp

    @app.get("/auth/login")
    async def auth_login(request: Request):
        redirect_uri = request.url_for("auth_callback")
        return await oauth_client.authorize_redirect(request, redirect_uri)

    @app.get("/auth/callback")
    async def auth_callback(request: Request):
        """Thin wrapper around the real callback. This route used to fail as a bare 500 with
        no logging anywhere, which made a production sign-in outage undiagnosable — the
        container's stdout is block-buffered on App Service, so nothing reached the log
        stream either. Log the traceback (flushed, so buffering cannot swallow it) and
        return it in the response body only when AGENT_MONITORING_DEBUG_AUTH_ERRORS is set."""
        try:
            return await _auth_callback_impl(request)
        except HTTPException:
            # A deliberate, already-meaningful status (e.g. the 403 for an unverified
            # address trying to adopt an account) — not an unexpected failure.
            raise
        except Exception:
            tb = traceback.format_exc()
            logger.exception("OIDC callback failed")
            # print(flush=True) because uvicorn's stdout is block-buffered in the container;
            # logger alone has been observed not to reach the platform log stream.
            print("OIDC callback failed:\n" + tb, flush=True)
            if os.environ.get("AGENT_MONITORING_DEBUG_AUTH_ERRORS"):
                return JSONResponse(
                    status_code=500,
                    content={"error": "oidc_callback_failed", "traceback": tb.splitlines()[-30:]},
                )
            raise

    async def _auth_callback_impl(request: Request):
        token = await oauth_client.authorize_access_token(request)
        userinfo = token.get("userinfo")
        if not userinfo:
            userinfo = await oauth_client.userinfo(token=token)
        oidc_subject = userinfo["sub"]
        raw_email = userinfo.get("email")
        email = raw_email or f"{oidc_subject}@unknown"
        # Only a provider-verified address may adopt an existing account (see below).
        email_verified = bool(raw_email) and userinfo.get("email_verified") is True

        def _personal_org(conn, user_id: str) -> str:
            org_id = str(uuid.uuid4())
            db.create_org(conn, org_id, name=f"{email}'s Org")
            db.add_org_member(conn, org_id, user_id, role="admin")
            return org_id

        def _resolve_user() -> Tuple[str, str]:
            conn = db.get_connection(app.state.db_path)
            try:
                user = db.get_user_by_oidc_subject(conn, oidc_subject)
                if user is None:
                    # The identity provider changed (Entra ID -> Auth0, phase-b/12): the same
                    # person returns with a new `sub`, so no row matches on subject even though
                    # their account exists. Adopt it instead of inserting a duplicate, which
                    # violated UNIQUE(users.email) and broke sign-in in production.
                    #
                    # Linking on email is only safe for a provider-verified address, so an
                    # unverified one must never adopt an account — that would be an account
                    # takeover. Exactly one issuer is configured, so a verified address here
                    # identifies the same person across connections.
                    existing = db.get_user_by_email(conn, email)
                    if existing is not None:
                        if not email_verified:
                            raise HTTPException(
                                status_code=403,
                                detail="An account with this email already exists, but the "
                                "identity provider did not report the address as verified.",
                            )
                        db.update_user_oidc_subject(conn, existing["id"], oidc_subject)
                        orgs = db.list_orgs_for_user(conn, existing["id"])
                        org_id = orgs[0]["id"] if orgs else _personal_org(conn, existing["id"])
                        return existing["id"], org_id
                    # First sign-in (D3): a personal org is created in the same pass,
                    # so a solo user never sees an org-creation step.
                    user_id = str(uuid.uuid4())
                    db.create_user(
                        conn, user_id, email=email, oidc_subject=oidc_subject, display_name=userinfo.get("name")
                    )
                    return user_id, _personal_org(conn, user_id)
                orgs = db.list_orgs_for_user(conn, user["id"])
                org_id = orgs[0]["id"] if orgs else _personal_org(conn, user["id"])
                return user["id"], org_id
            finally:
                conn.close()

        # Blocking DB work in an async route — off the event loop, same reason as
        # the activity stream above. This one runs on every sign-in, and on a first
        # sign-in it does three writes.
        user_id, org_id = await asyncio.to_thread(_resolve_user)

        csrf_value = auth.new_csrf_token()
        session_token = auth.create_session_token(auth_config, user_id, org_id, csrf_value)
        resp = RedirectResponse(url="/app")
        resp.set_cookie(
            auth.SESSION_COOKIE_NAME,
            session_token,
            httponly=True,
            secure=True,
            samesite="lax",
            max_age=auth.SESSION_TTL_SECONDS,
        )
        resp.set_cookie(
            auth.CSRF_COOKIE_NAME,
            csrf_value,
            httponly=False,
            secure=True,
            samesite="lax",
            max_age=auth.SESSION_TTL_SECONDS,
        )
        return resp

    # --- Orgs, members, invites, repo connections ------------------------

    @app.get("/api/orgs")
    def api_list_orgs(identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            return db.list_orgs_for_user(conn, identity.user_id)
        finally:
            conn.close()

    @app.post("/api/orgs")
    def api_create_org(body: OrgCreateRequest, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            org_id = str(uuid.uuid4())
            db.create_org(conn, org_id, body.name)
            db.add_org_member(conn, org_id, identity.user_id, role="admin")
            return db.get_org(conn, org_id)
        finally:
            conn.close()

    @app.patch("/api/orgs/{org_id}")
    def api_update_org(org_id: str, body: OrgUpdateRequest, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            if not body.name.strip():
                raise HTTPException(status_code=422, detail="Org name cannot be empty")
            db.update_org_name(conn, org_id, body.name.strip())
            return db.get_org(conn, org_id)
        finally:
            conn.close()

    @app.post("/api/session/switch-org")
    def api_switch_org(body: OrgSwitchRequest, identity: Identity = Depends(require_csrf_header)):
        """Re-mints the session cookie for a different org (phase-d/04 D4, task 01 step 1).
        `identity.org_id` is baked into the cookie/PAT at mint time (auth.py's
        create_session_token) — there is no other way to change which org a session is
        scoped to. Cookie sessions only: a PAT is already minted per-org (spec 07's
        model), and `local` mode has exactly one org, so both 403 rather than switching."""
        if identity.auth_source != "cookie":
            raise HTTPException(
                status_code=403,
                detail="Only a cookie-authenticated web session can switch org. A PAT is minted for one org — mint a new one for the target org instead.",
            )
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, body.org_id)
            payload = _me_payload(conn, identity, org_id=body.org_id)
        finally:
            conn.close()

        csrf_value = auth.new_csrf_token()
        session_token = auth.create_session_token(auth_config, identity.user_id, body.org_id, csrf_value)
        resp = JSONResponse(payload)
        resp.set_cookie(
            auth.SESSION_COOKIE_NAME,
            session_token,
            httponly=True,
            secure=True,
            samesite="lax",
            max_age=auth.SESSION_TTL_SECONDS,
        )
        resp.set_cookie(
            auth.CSRF_COOKIE_NAME,
            csrf_value,
            httponly=False,
            secure=True,
            samesite="lax",
            max_age=auth.SESSION_TTL_SECONDS,
        )
        return resp

    @app.get("/api/orgs/{org_id}/members")
    def api_list_members(org_id: str, identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            return db.list_org_members(conn, org_id)
        finally:
            conn.close()

    @app.get("/api/orgs/{org_id}/personas")
    def api_list_org_personas(org_id: str, identity: Identity = Depends(get_identity)):
        """Org-level persona slots (unit R7, ADR 0063 §2). Any member may read — display
        is open to all (ADR 0037). Returns `[{persona, user_id, assigned_by, assigned_at}]`."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            return db.list_org_personas(conn, org_id)
        finally:
            conn.close()

    @app.post("/api/orgs/{org_id}/personas")
    def api_assign_org_persona(
        org_id: str, body: AssignOrgPersonaRequest, identity: Identity = Depends(require_csrf_header)
    ):
        """An org admin assigns an org-level persona slot to one of the org's members
        (unit R7, ADR 0063 §2 — the SRE/Ops approver on every Track C `cloud_change`
        gate). Reassigning is an admin act, not a `409`: it overwrites and re-points every
        still-pending `cloud_change` approval for the org (mirrors S3's backfill)."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            if body.persona not in ALLOWED_ORG_PERSONAS:
                raise HTTPException(
                    status_code=422,
                    detail=f"Unknown org persona '{body.persona}' (allowed: {list(ALLOWED_ORG_PERSONAS)})",
                )
            members = {m["user_id"] for m in db.list_org_members(conn, org_id)}
            if body.user_id not in members:
                raise HTTPException(status_code=422, detail="user_id is not a member of this org")
            db.set_org_persona(
                conn, org_id, body.persona, body.user_id, assigned_by=identity.user_id
            )
            db.reassign_pending_cloud_change_approvals(conn, org_id, body.user_id)
            return db.get_org_persona(conn, org_id, body.persona)
        finally:
            conn.close()

    @app.post("/api/orgs/{org_id}/invites")
    def api_create_invite(org_id: str, body: InviteCreateRequest, identity: Identity = Depends(require_csrf_header)):
        """No roles in v1 (D6) — an invite is membership grant, nothing more. A teammate
        who has never signed in yet has no `users` row (users are created only via OIDC
        sign-in, matched on `oidc_subject`), so there is nothing to add to `org_members`
        until they sign in themselves; this route only completes for an email that
        already has an account."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            invitee = db.get_user_by_email(conn, body.email)
            if not invitee:
                raise HTTPException(
                    status_code=404,
                    detail="No account exists yet for that email — they must sign in once before they can be added.",
                )
            db.add_org_member(conn, org_id, invitee["id"])
            return {"org_id": org_id, "user_id": invitee["id"], "email": body.email}
        finally:
            conn.close()

    @app.put("/api/orgs/{org_id}/members/{user_id}")
    def api_set_member_role(
        org_id: str,
        user_id: str,
        body: MemberRoleUpdateRequest,
        identity: Identity = Depends(require_csrf_header),
    ):
        """Change a member's org role (phase-b/10 unit S1, VD6). Admin-only. The last
        admin cannot be demoted — demoting the sole admin (or, for any future member-
        removal path, removing them) would make the org unrecoverable through the API,
        so it 409s. An admin may demote themselves while another admin remains."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            if body.role not in ("admin", "member"):
                raise HTTPException(status_code=422, detail="role must be 'admin' or 'member'")
            current = db.get_org_role(conn, org_id, user_id)
            if current is None:
                raise HTTPException(status_code=404, detail="Not a member of this org")
            if body.role == "member" and current == "admin" and db.count_org_admins(conn, org_id) <= 1:
                raise HTTPException(status_code=409, detail="Cannot remove the last admin")
            db.set_org_role(conn, org_id, user_id, body.role)
            return {"user_id": user_id, "role": body.role}
        finally:
            conn.close()

    def _runtime_config_body(row: Optional[dict]) -> dict:
        """Shape `GET /api/orgs/{id}/runtime-config` returns — the stored row, or the
        defaults for an org an admin has not configured yet. Every field here is a
        reference or a routing value; there is no credential to withhold (ADR 0015)."""
        row = row or {}
        return {
            "deployment_model": row.get("deployment_model", "B"),
            "cloud_provider": row.get("cloud_provider"),
            "key_vault_uri": row.get("key_vault_uri"),
            "secrets_manager_arn": row.get("secrets_manager_arn"),
            "secret_manager_project": row.get("secret_manager_project"),
            "github_installation_id": row.get("github_installation_id"),
            "ado_organization": row.get("ado_organization"),
            "ado_project": row.get("ado_project"),
            "updated_at": row.get("updated_at"),
            "updated_by": row.get("updated_by"),
            "configured": bool(row),
        }

    @app.get("/api/orgs/{org_id}/runtime-config")
    def api_get_org_runtime_config(org_id: str, identity: Identity = Depends(get_identity)):
        """The org's per-org runtime routing config (unit P7, ADR 0065). Any member may
        read — display is open to all (ADR 0037); admin-only controls edit it. task 02
        adds the runtime's scoped-PAT consumption of this same endpoint."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            return _runtime_config_body(db.get_org_runtime_config(conn, org_id))
        finally:
            conn.close()

    @app.put("/api/orgs/{org_id}/runtime-config")
    def api_put_org_runtime_config(
        org_id: str,
        body: RuntimeConfigUpdateRequest,
        identity: Identity = Depends(require_csrf_header),
    ):
        """Set the org's runtime routing config — admin-only (ADR 0045, config mutation).
        Validates: `deployment_model` in the literal set; `cloud_provider` (if set) names
        exactly the one binding field that is populated; each binding value is a
        secret-store *reference*, never a credential (ADR 0015 / ADR 0065 §4)."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            if body.deployment_model not in ALLOWED_DEPLOYMENT_MODELS:
                raise HTTPException(
                    status_code=422,
                    detail=f"deployment_model must be one of {list(ALLOWED_DEPLOYMENT_MODELS)}",
                )
            set_bindings = {
                f: getattr(body, f) for f in _RUNTIME_CONFIG_BINDING_FIELDS if getattr(body, f)
            }
            if body.cloud_provider is not None:
                if body.cloud_provider not in CLOUD_BINDING_FIELD:
                    raise HTTPException(
                        status_code=422,
                        detail=f"cloud_provider must be one of {list(CLOUD_BINDING_FIELD)}",
                    )
                expected = CLOUD_BINDING_FIELD[body.cloud_provider]
                if set(set_bindings) - {expected}:
                    raise HTTPException(
                        status_code=422,
                        detail=(
                            f"cloud_provider='{body.cloud_provider}' allows only the "
                            f"'{expected}' binding; got {sorted(set_bindings)}"
                        ),
                    )
            elif set_bindings:
                raise HTTPException(
                    status_code=422,
                    detail="a secret-store binding requires cloud_provider to be set",
                )
            for field, value in set_bindings.items():
                _validate_binding_reference(field, value)
            db.upsert_org_runtime_config(
                conn,
                org_id,
                deployment_model=body.deployment_model,
                cloud_provider=body.cloud_provider,
                key_vault_uri=body.key_vault_uri or None,
                secrets_manager_arn=body.secrets_manager_arn or None,
                secret_manager_project=body.secret_manager_project or None,
                github_installation_id=body.github_installation_id,
                ado_organization=body.ado_organization or None,
                ado_project=body.ado_project or None,
                updated_by=identity.user_id,
            )
            return _runtime_config_body(db.get_org_runtime_config(conn, org_id))
        finally:
            conn.close()

    # --- The cloud-grant OIDC issuer (unit R12, ADR 0078 §1) -------------------
    #
    # These two routes are DELIBERATELY UNAUTHENTICATED and must stay that way.
    # AWS STS and GCP STS fetch them anonymously, from outside our network, at every
    # token exchange. Behind `get_identity` they would pass every test in this repo and
    # fail in production with an opaque `InvalidIdentityToken` from a customer's STS
    # (spec phase-b/30 Review Note 2). They are registered with no auth dependency for
    # the same reason `/healthz` is, and `tests/agent_monitoring/test_cloud_grants.py`
    # asserts a 200 with neither a cookie nor an Authorization header.
    #
    # They serve AWS and GCP only. The Azure leg does not use this issuer — it federates
    # through a managed identity in our own tenant (ADR 0080).

    @app.get("/.well-known/openid-configuration")
    def api_cloud_issuer_discovery(request: Request):
        """The OIDC discovery document a customer's cloud reads to find our JWKS.
        Public, unauthenticated, cacheable."""
        from agent_core import cloud_issuer as issuer_mod

        base = str(request.base_url).rstrip("/")
        return issuer_mod.discovery_document(issuer=issuer_mod.issuer_url(default=base))

    @app.get("/.well-known/jwks.json")
    def api_cloud_issuer_jwks():
        """Our public signing keys. **Every** configured key is published, not just the
        one we sign with — that overlap is what makes rotation safe (Review Note 3).
        Returns `{"keys": []}` rather than erroring when the issuer is not configured:
        a 200 with nothing to offer is honest; a 500 on a public route is not."""
        from agent_core import cloud_issuer as issuer_mod

        return issuer_mod.jwks_document()

    # --- Customer-granted cloud access (unit R12, ADR 0078 + ADR 0080) ------------

    def _cloud_grant_body(row: dict) -> dict:
        """What a grant looks like over the wire. Safe to return whole: under ADR 0078
        there is no customer credential in existence, so there is nothing to withhold —
        every field is a reference, an identifier, or lifecycle state.

        The evidence fields (unit R13, ADR 0081 §1) are what makes the panel stateless
        with respect to validation: `checks` / `warnings` / `write_capable_roles` are the
        *stored* outcome of the last validate that actually got an answer from the
        customer's cloud, not whatever the in-memory HTTP response of a validate call
        happened to hold. A `check_failed` grant still carries them, dated by
        `last_validated_at`, alongside `last_check_attempted_at` naming when the failed
        attempt itself ran (VD3).

        The `denial_is_evidence` fields (unit R14 `tasks/03`, ADR 0081 §5) are the one
        place the "is this denial proof of a least-privilege boundary?" judgment is made:
        it is `connector_failures.is_evidence_of_least_privilege` and nothing else — `True`
        for `permission_denied` and no other class, because a `service_disabled` denial is
        byte-identical on an over-privileged account and proves nothing. The evidence panel
        reads these booleans instead of re-deriving the rule or matching a provider message
        (spec Evaluation Criterion 3)."""
        from agent_core import connector_failures

        def _annotate_check(check: dict) -> dict:
            denied = check.get("ok") is False
            return {
                **check,
                "denial_is_evidence": bool(
                    denied
                    and connector_failures.is_evidence_of_least_privilege(
                        check.get("failure_class")
                    )
                ),
            }

        return {
            "cloud": row["cloud"],
            "audience": row["audience"],
            "external_id": row["external_id"],
            "feature_scopes": _split_scopes(row["feature_scopes"]),
            "aws_role_arn": row["aws_role_arn"],
            # unit R16 (ADR 0087 §1) — the AWS-only region list; `[]` when unconfigured
            # (the blocked state, VD2), never a substituted default.
            "aws_regions": _split_scopes(row.get("aws_regions")),
            "gcp_workload_identity_provider": row["gcp_workload_identity_provider"],
            "gcp_service_account_email": row["gcp_service_account_email"],
            "azure_tenant_id": row["azure_tenant_id"],
            "azure_consent_status": row["azure_consent_status"],
            "azure_subscription_id": row["azure_subscription_id"],
            "azure_resource_group": row["azure_resource_group"],
            "azure_log_analytics_workspace_id": row["azure_log_analytics_workspace_id"],
            "preflight_can_create_identity": row["preflight_can_create_identity"],
            "status": row["status"],
            "last_validated_at": row["last_validated_at"],
            "last_error": row["last_error"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "updated_by": row["updated_by"],
            "checks": [_annotate_check(c) for c in (row.get("validation_checks") or [])],
            "warnings": row.get("validation_warnings") or [],
            "write_capable_roles": row.get("write_capable_roles") or [],
            "validation_failure_class": row.get("validation_failure_class"),
            # `True` only when the stored top-level class is `permission_denied` — the
            # panel's badge-adjacent "verified boundary" wording is gated on this, never
            # on the HTTP status or the class string in the client (ADR 0081 §5).
            "validation_denial_is_evidence": connector_failures.is_evidence_of_least_privilege(
                row.get("validation_failure_class")
            ),
            "validation_raw_error": row.get("validation_raw_error"),
            "validated_by": row.get("validated_by"),
            "last_check_attempted_at": row.get("last_check_attempted_at"),
            # The delegated-cloud-step wait state (unit R14, ADR 0082 §3) — row-derived
            # (VD1), `None` until a link is issued, never carrying the `jti` or the token.
            "delegation": _delegation_state(row),
        }

    @app.get("/api/orgs/{org_id}/cloud-grants")
    def api_list_cloud_grants(org_id: str, identity: Identity = Depends(get_identity)):
        """Every cloud this org has connected. An org with none gets `200` and an empty
        list — not a `404`; "no cloud connected yet" is a state, not an error.

        **Membership, not admin** (amended in `tasks/05`). [ADR 0045](../docs/decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
        gates configuration *mutation*; a read is not a mutation, and "which clouds are we
        connected to, and are they healthy?" is state every member of the org should be
        able to see. There is nothing to withhold: under ADR 0078 no customer credential
        exists, so `_cloud_grant_body` is references and lifecycle state only. Every other
        grant route — create, patch, template, validate, delete — stays admin-only."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            return {"grants": [_cloud_grant_body(r) for r in db.list_org_cloud_grants(conn, org_id)]}
        finally:
            conn.close()

    @app.get("/api/orgs/{org_id}/cloud-grants/{cloud}")
    def api_get_cloud_grant(org_id: str, cloud: str, request: Request):
        """One grant. Reachable by an org **member** (state, not a mutation — like the list
        route) or by a **delegation capability** for exactly this `(org, cloud)` (unit R14,
        ADR 0082 §3). The capability's first successful read is what stamps
        `delegation_opened_at` — the admin's wait state turning from "sent" to "opened"."""
        conn = db.get_connection(app.state.db_path)
        try:
            cloud = (cloud or "").strip().lower()
            if _delegation_claims(request) is not None:
                _authorize_cloud_grant_action(request, conn, org_id, cloud, mutating=False)
                db.mark_org_cloud_grant_delegation_opened(conn, org_id, cloud)
            else:
                _require_org_membership(conn, get_identity(request), org_id)
            row = db.get_org_cloud_grant(conn, org_id, cloud)
            if not row:
                raise HTTPException(status_code=404, detail=f"No {cloud} grant for this org")
            return _cloud_grant_body(row)
        finally:
            conn.close()

    @app.post("/api/orgs/{org_id}/cloud-grants", status_code=201)
    def api_create_cloud_grant(
        org_id: str,
        body: CloudGrantCreateRequest,
        identity: Identity = Depends(require_csrf_header),
    ):
        """Start connecting one cloud — admin-only (ADR 0045: a grant is a config
        mutation). Mints the grant's opaque identifiers and stores it `pending`; it does
        not become usable until a live `validate` passes (VD4)."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            cloud = (body.cloud or "").strip().lower()
            if cloud not in CLOUD_GRANT_CLOUDS:
                raise HTTPException(
                    status_code=422, detail=f"cloud must be one of {list(CLOUD_GRANT_CLOUDS)}"
                )
            scopes = _validate_feature_scopes(cloud, body.feature_scopes)
            if db.get_org_cloud_grant(conn, org_id, cloud):
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"This org already has a {cloud} grant. Delete it first — an "
                        "audience is minted once and never rotated in place (VD6)."
                    ),
                )
            from agent_core import cloud_issuer as issuer_mod

            # VD6a / ADR 0080 §3: an Entra managed-identity federated credential takes the
            # fixed audience `api://AzureADTokenExchange` and can carry no per-org claim,
            # so an azure grant stores NULL rather than a minted-but-inert value that a
            # later reader would mistake for a control.
            mint = cloud != "azure"
            db.upsert_org_cloud_grant(
                conn,
                org_id,
                cloud,
                audience=issuer_mod.mint_opaque_identifier() if mint else None,
                external_id=issuer_mod.mint_opaque_identifier() if mint else None,
                feature_scopes=",".join(scopes),
                preflight_can_create_identity=_validate_preflight(
                    body.preflight_can_create_identity
                ),
                status="pending",
                updated_by=identity.user_id,
            )
            return _cloud_grant_body(db.get_org_cloud_grant(conn, org_id, cloud))
        finally:
            conn.close()

    @app.patch("/api/orgs/{org_id}/cloud-grants/{cloud}")
    def api_update_cloud_grant(
        org_id: str,
        cloud: str,
        body: CloudGrantUpdateRequest,
        request: Request,
    ):
        """Record what the admin's — or the delegate's — own console produced. Read-merge-
        write, so a partial body never clobbers a field it did not mention (the failure
        mode VD1 cited when it chose a table over columns on `org_runtime_config`).

        Reachable under a **delegation capability** for this one grant (unit R14, ADR 0082
        §3) — that is the paste-back half of the delegated flow. A delegate **cannot**
        change `feature_scopes` (they are baked into the artifact at render time, and
        widening them in a delegate's browser would produce a grant that no longer matches
        the deployed role) or the pre-flight routing answer: those stay admin-only, and a
        capability that carries either is a 403, not a silent drop.

        Marking Azure consent here is a **claim**, not an activation: `status` is
        untouched, and only a passing validate sets `active` (VD4)."""
        conn = db.get_connection(app.state.db_path)
        try:
            cloud = (cloud or "").strip().lower()
            access = _authorize_cloud_grant_action(
                request, conn, org_id, cloud, mutating=True
            )
            if access.is_delegate and (
                body.feature_scopes is not None
                or body.preflight_can_create_identity is not None
            ):
                raise HTTPException(
                    status_code=403,
                    detail=(
                        "A connection link cannot change what this grant can read or its "
                        "readiness answer — ask an org admin."
                    ),
                )
            row = db.get_org_cloud_grant(conn, org_id, cloud)
            if not row:
                raise HTTPException(status_code=404, detail=f"No {cloud} grant for this org")
            scopes = (
                _validate_feature_scopes(cloud, body.feature_scopes)
                if body.feature_scopes is not None
                else _split_scopes(row["feature_scopes"])
            )

            def _merge(field: str):
                value = getattr(body, field)
                return row[field] if value is None else (value.strip() or None)

            # unit R16 (ADR 0087 §1): `aws_regions` is a list, not a scalar reference
            # string, so it gets its own merge — `None` keeps what is stored, `[]` (or a
            # list of only blanks) explicitly clears it back to unconfigured (VD2).
            aws_regions = (
                row.get("aws_regions")
                if body.aws_regions is None
                else (",".join(r.strip() for r in body.aws_regions if r and r.strip()) or None)
            )

            db.upsert_org_cloud_grant(
                conn,
                org_id,
                cloud,
                feature_scopes=",".join(scopes),
                aws_role_arn=_merge("aws_role_arn"),
                aws_regions=aws_regions,
                gcp_workload_identity_provider=_merge("gcp_workload_identity_provider"),
                gcp_service_account_email=_merge("gcp_service_account_email"),
                azure_tenant_id=_merge("azure_tenant_id"),
                azure_consent_status=_merge("azure_consent_status"),
                azure_subscription_id=_merge("azure_subscription_id"),
                azure_resource_group=_merge("azure_resource_group"),
                azure_log_analytics_workspace_id=_merge(
                    "azure_log_analytics_workspace_id"
                ),
                preflight_can_create_identity=(
                    row["preflight_can_create_identity"]
                    if body.preflight_can_create_identity is None
                    else _validate_preflight(body.preflight_can_create_identity)
                ),
                status=row["status"],
                # Attributed to the link, not to the admin who issued it, for a delegated
                # paste-back (ADR 0082 §3, Evaluation Criterion 8).
                updated_by=access.actor,
            )
            return _cloud_grant_body(db.get_org_cloud_grant(conn, org_id, cloud))
        finally:
            conn.close()

    @app.get("/api/orgs/{org_id}/cloud-grants/{cloud}/template")
    def api_cloud_grant_template(org_id: str, cloud: str, request: Request):
        """The artifact the admin — or the delegate — runs in their **own** console to
        create the trust (VD2). Reachable under a **delegation capability** for this one
        grant (unit R14, ADR 0082 §3): reading the template, including the ADR 0084 signed
        quick-create URL the AWS branch mints, is one of the four operations the link may
        reach.

        Rendering text is not execution, so [ADR 0015](../docs/decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)
        is not in tension: nothing here reaches a customer's cloud. The AWS branch returns a
        CloudFormation template carrying an IAM OIDC provider for this issuer and a role
        whose trust policy pins **both** this grant's audience and its subject with
        `StringEquals`, plus an inline policy holding exactly the actions for the granted
        scopes. `ReadOnlyAccess` is never emitted (ADR 0078 §5, Review Note 6).

        The GCP branch returns a `gcloud` sequence **and** an equivalent Terraform snippet
        building a Workload Identity Pool, an OIDC provider pinning this grant's audience
        and subject, a service account carrying only the roles for the granted scopes, and a
        single-`principal://` impersonation binding. `roles/viewer` is never emitted and no
        `principalSet://…/*` binding is ever produced. Azure is `tasks/04`.
        """
        conn = db.get_connection(app.state.db_path)
        try:
            cloud = (cloud or "").strip().lower()
            _authorize_cloud_grant_action(request, conn, org_id, cloud, mutating=False)
            row = db.get_org_cloud_grant(conn, org_id, cloud)
            if not row:
                raise HTTPException(status_code=404, detail=f"No {cloud} grant for this org")
            from agent_core import cloud_credentials, cloud_issuer as issuer_mod

            # Azure returns BEFORE the issuer check on purpose: the Azure leg federates
            # through a managed identity in our own tenant and our OIDC issuer has no part
            # in it (ADR 0080 §1), so a deployment with no issuer configured can still
            # render an Azure artifact. Requiring the issuer here would fail the Azure
            # branch for a reason that does not apply to it.
            if cloud == "azure":
                try:
                    rendered = cloud_credentials.render_azure_grant_template(
                        app_client_id=os.environ.get(
                            cloud_credentials.AZURE_GRANT_APP_CLIENT_ID_ENV, ""
                        ),
                        tenant_id=row["azure_tenant_id"],
                        feature_scopes=_split_scopes(row["feature_scopes"]),
                        subscription_id=row["azure_subscription_id"],
                        resource_group=row["azure_resource_group"],
                    )
                except cloud_credentials.CloudCredentialError as exc:
                    raise HTTPException(status_code=503, detail=str(exc)) from exc
                return {
                    "cloud": "azure",
                    "format": "consent+az",
                    "filename": "vyomgrid-cloud-grant.sh",
                    "consent_url": rendered["consent_url"],
                    "app_client_id": rendered["app_client_id"],
                    "roles": rendered["roles"],
                    "assignments": rendered["assignments"],
                    "commands": "\n".join(rendered["commands"]),
                    "instructions": rendered["instructions"],
                }

            issuer = issuer_mod.issuer_url()
            if not issuer:
                raise HTTPException(
                    status_code=503,
                    detail=(
                        "This deployment has no cloud-issuer URL configured "
                        f"({issuer_mod.ISSUER_URL_ENV_VAR}); a template cannot be rendered "
                        "without the issuer the customer's cloud will trust."
                    ),
                )
            subject = issuer_mod.subject_for_org(org_id)
            scopes = _split_scopes(row["feature_scopes"])
            if cloud == "gcp":
                try:
                    rendered = cloud_credentials.render_gcp_grant_template(
                        issuer_url=issuer,
                        audience=row["audience"],
                        subject=subject,
                        feature_scopes=scopes,
                        # The project the admin already told us about, if they have. Only a
                        # default for one shell variable — nothing here reaches their cloud.
                        project_id=(db.get_org_runtime_config(conn, org_id) or {}).get(
                            "secret_manager_project"
                        ),
                    )
                except cloud_credentials.CloudCredentialError as exc:
                    raise HTTPException(status_code=400, detail=str(exc)) from exc
                return {
                    "cloud": "gcp",
                    "format": "gcloud+terraform",
                    "filename": "vyomgrid-cloud-grant.sh",
                    "roles": rendered["roles"],
                    "apis": rendered["apis"],
                    "attribute_condition": rendered["attribute_condition"],
                    "gcloud": "\n".join(rendered["gcloud"]),
                    "terraform": rendered["terraform"],
                    "instructions": [
                        "Open Cloud Shell (or a local gcloud) signed in to the GCP project "
                        "you want to connect, as a user who can manage IAM.",
                        "Edit PROJECT_ID at the top of the script if it is not already "
                        "your project, then run the whole sequence.",
                        "Terraform is offered as an equivalent — run one or the other, "
                        "not both.",
                        "Copy the two values the script prints — the Workload Identity "
                        "provider resource name and the service-account email — and paste "
                        "them back here to finish connecting.",
                    ],
                }
            try:
                template = cloud_credentials.render_aws_cloudformation_template(
                    issuer_url=issuer,
                    audience=row["audience"],
                    subject=subject,
                    feature_scopes=scopes,
                    # Per-grant role + stack names (ADR 0084 §1). Derived from the grant's
                    # opaque external id; never read back as a key.
                    external_id=row["external_id"] or "",
                )
            except cloud_credentials.CloudCredentialError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            # The CloudFormation quick-create link (ADR 0084 §3). The template is served at
            # a short-lived signed URL — unguessable, tamper-evident, single-purpose, and
            # carrying no audience — that AWS's own console fetches anonymously. Minted
            # fresh on every fetch, so re-opening the panel (or the panel's "new link"
            # control) re-issues it without touching the grant. Download-and-upload stays
            # the primary, always-visible path for a reviewer who wants to read the
            # template first (ADR 0082 §4).
            #
            # unit R16 (ADR 0087 §2, VD2): the console link needs *a* region to open in —
            # the deployed IAM resources are global, so which one is cosmetic — but there
            # is no other region to substitute when none is configured. No
            # `AGENT_AWS_REGION`/`"us-east-1"` fallback; a `400` names the fix, matching
            # this route's existing `CloudCredentialError` -> `400` pattern above.
            regions = cloud_credentials.parse_aws_regions(row.get("aws_regions"))
            if not regions:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        "No AWS region is configured for this grant yet. Configure at "
                        "least one region in Settings -> Connect cloud before generating "
                        "a quick-create link."
                    ),
                )
            region = regions[0]
            token = auth.create_cloud_template_token(
                request.app.state.auth_config, org_id, "aws"
            )
            template_url = f"{issuer.rstrip('/')}/api/cloud-grant-templates/aws?token={token}"
            stack_name = cloud_credentials.aws_grant_stack_name(row["external_id"] or "")
            quick_create_url = (
                f"https://{region}.console.aws.amazon.com/cloudformation/home"
                f"?region={region}#/stacks/create/review"
                f"?templateURL={urllib.parse.quote(template_url, safe='')}"
                f"&stackName={stack_name}"
            )
            return {
                "cloud": "aws",
                "format": "cloudformation",
                "filename": "vyomgrid-cloud-grant.json",
                "template": template,
                "quick_create": {
                    "console_url": quick_create_url,
                    "template_url": template_url,
                    "stack_name": stack_name,
                    "expires_in_seconds": auth.CLOUD_TEMPLATE_TOKEN_TTL_SECONDS,
                },
                "instructions": [
                    "Sign in to the AWS account you want to connect, as a user who can "
                    "create IAM roles.",
                    "Use the quick-create link to open CloudFormation with this template "
                    "pre-loaded — or, to read it first, download it and CloudFormation -> "
                    "Create stack -> With new resources -> Upload a template file.",
                    "Acknowledge that it creates IAM resources, then create the stack.",
                    "Copy the stack's RoleArn output and paste it back here to finish "
                    "connecting.",
                ],
            }
        finally:
            conn.close()

    @app.get("/api/cloud-grant-templates/aws")
    def api_public_aws_grant_template(request: Request, token: str = ""):
        """One AWS grant's CloudFormation template, at a short-lived signed URL (ADR 0084
        §3, spec phase-b/31 `tasks/03`).

        **Public and unauthenticated by construction** — the third such route in this unit,
        after the two `/.well-known/` documents. AWS CloudFormation's own backend fetches a
        `templateURL` anonymously when a customer opens a quick-create stack, exactly as
        AWS/GCP STS fetch `/.well-known/jwks.json`; behind the session cookie or the PAT
        check this would fail in production while passing every test.

        The bearer is the signed `token` query parameter. It carries only
        `{purpose, org_id, cloud, iat, exp}` — **never the grant's audience**, which lives
        in the body where it must (it is the trust-policy pin). A bad signature, a tampered
        payload, an expired `exp` or a token minted for another purpose are all one `403`
        with no body. The token is not a session and confers nothing else.

        Rendering text is not execution ([ADR 0015](../docs/decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md)
        is not in tension): nothing here reaches a customer's cloud.
        """
        claims = auth.decode_cloud_template_token(request.app.state.auth_config, token or "")
        if not claims or claims.get("cloud") != "aws" or not claims.get("org_id"):
            raise HTTPException(
                status_code=403,
                detail=(
                    "This template link is invalid or has expired. Re-issue it from "
                    "Settings -> Connect cloud."
                ),
            )
        org_id = claims["org_id"]
        conn = db.get_connection(app.state.db_path)
        try:
            row = db.get_org_cloud_grant(conn, org_id, "aws")
            if not row:
                raise HTTPException(status_code=404, detail="No aws grant for this org")
            from agent_core import cloud_credentials, cloud_issuer as issuer_mod

            issuer = issuer_mod.issuer_url()
            if not issuer:
                raise HTTPException(
                    status_code=503,
                    detail=(
                        "This deployment has no cloud-issuer URL configured "
                        f"({issuer_mod.ISSUER_URL_ENV_VAR}); a template cannot be rendered."
                    ),
                )
            try:
                return cloud_credentials.render_aws_cloudformation_template(
                    issuer_url=issuer,
                    audience=row["audience"],
                    subject=issuer_mod.subject_for_org(org_id),
                    feature_scopes=_split_scopes(row["feature_scopes"]),
                    external_id=row["external_id"] or "",
                )
            except cloud_credentials.CloudCredentialError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        finally:
            conn.close()

    @app.post("/api/orgs/{org_id}/cloud-grants/{cloud}/validate")
    def api_validate_cloud_grant(org_id: str, cloud: str, request: Request):
        """One live exchange and one live read per granted scope — the only path to
        `active` (VD4).

        Reachable under a **delegation capability** for this one grant (unit R14, ADR 0082
        §3): running validate is the last of the four operations the link may reach, and a
        delegate needs it to finish. The evidence row records the capability as the actor,
        never the admin who issued the link (Evaluation Criterion 8).

        Admin-or-capability, and **on demand only**. There is deliberately no scheduled
        re-validation: a periodic sweep across every connected org is the poller
        [ADR 0068](../docs/decisions/0068-observability-is-a-connector-family-push-triggered-and-pull-enriched.md)
        forbids (Review Note 8).

        Over-privilege is reported as a warning and the grant **still activates** (VD5(d)) —
        the customer's own IAM is the authority on what they choose to grant.

        **`check_failed`, not `invalid`, for a failure on our side** (unit R13, ADR 0081
        §2). `validate_*_grant` already turns every exchange/read the customer's cloud
        actually answered into a normal outcome dict — that path is unchanged and still
        persists `active` / `invalid` / `pending` with its evidence. What is new is the
        `except` below: it only ever catches an exception the validators deliberately let
        through (currently `ImportError` for a missing optional SDK — see
        `cloud_credentials.py`'s `except ImportError: raise` guards), i.e. one raised
        structurally inside our own process before the customer's cloud was ever asked
        anything. That write passes `checks=None`, which is what tells the store to leave
        yesterday's evidence exactly where it was (VD3) rather than overwrite it with
        nothing.
        """
        conn = db.get_connection(app.state.db_path)
        try:
            cloud = (cloud or "").strip().lower()
            access = _authorize_cloud_grant_action(
                request, conn, org_id, cloud, mutating=True
            )
            row = db.get_org_cloud_grant(conn, org_id, cloud)
            if not row:
                raise HTTPException(status_code=404, detail=f"No {cloud} grant for this org")
            from agent_core import cloud_credentials

            try:
                if cloud == "azure":
                    # Every scope the Azure reads need is on the grant itself (migration
                    # 0032), so unlike AWS's region and GCP's project there is nothing to
                    # pull from `org_runtime_config` — that row carries THIS deployment's
                    # subscription, which belongs to a different party and must not be
                    # conflated with the customer's.
                    outcome = cloud_credentials.validate_azure_grant(dict(row), org_id)
                elif cloud == "gcp":
                    outcome = cloud_credentials.validate_gcp_grant(
                        dict(row),
                        org_id,
                        # The project the reads run against. `None` lets the validator
                        # derive it from the grant's own service-account email / provider
                        # name.
                        project=(db.get_org_runtime_config(conn, org_id) or {}).get(
                            "secret_manager_project"
                        ),
                    )
                else:
                    # unit R16 (ADR 0087 §2, VD2): the grant's own configured region
                    # list — never `AGENT_AWS_REGION`/`"us-east-1"`. An empty list is not
                    # special-cased here; `validate_aws_grant` itself reports the blocked
                    # `region_configured` check and returns a normal `invalid` outcome.
                    outcome = cloud_credentials.validate_aws_grant(
                        dict(row),
                        org_id,
                        regions=list(cloud_credentials.parse_aws_regions(row.get("aws_regions"))),
                    )
            except Exception as exc:  # noqa: BLE001 — this IS the check_failed boundary
                platform_message = (
                    f"We could not complete this check: {exc}. This is a problem on our "
                    "side, not your configuration — retrying in a moment usually clears it."
                )
                db.set_org_cloud_grant_validation(
                    conn,
                    org_id,
                    cloud,
                    "check_failed",
                    platform_message,
                    raw_error=str(exc),
                    actor=access.actor,
                )
                fresh = db.get_org_cloud_grant(conn, org_id, cloud)
                return {
                    "cloud": cloud,
                    "status": "check_failed",
                    "checks": fresh.get("validation_checks") or [],
                    "warnings": fresh.get("validation_warnings") or [],
                    "write_capable_roles": fresh.get("write_capable_roles") or [],
                    # A platform-side failure is not typed into the connector taxonomy —
                    # the `check_failed` status already carries "this was ours" (ADR 0081
                    # §2, migration 0033). The stored class from prior real evidence is
                    # left untouched.
                    "failure_class": fresh.get("validation_failure_class"),
                    "last_error": platform_message,
                    # A `check_failed` is our problem, not the customer's configuration —
                    # the connector remediation pass (unit R15) is for classified failures
                    # the customer's cloud actually answered, so it does not run here.
                    "remediation": None,
                    "grant": _cloud_grant_body(fresh),
                }

            db.set_org_cloud_grant_validation(
                conn,
                org_id,
                cloud,
                outcome["status"],
                outcome.get("last_error"),
                checks=outcome["checks"],
                warnings=outcome["warnings"],
                write_capable_roles=outcome.get("write_capable_roles") or [],
                # The deterministic connector failure class (unit R13, spec phase-b/31
                # tasks/02, ADR 0081 §3) — `None` on a clean `active` grant.
                failure_class=outcome.get("failure_class"),
                raw_error=outcome.get("last_error"),
                actor=access.actor,
            )
            fresh = db.get_org_cloud_grant(conn, org_id, cloud)
            # T1 Guide (unit R15, ADR 0083): explain a classified failure in the customer's
            # terms and give the exact fix. Only for a failure the customer's cloud actually
            # answered — an `active` grant (including an over-privileged one, which R14's
            # banner already surfaces) has nothing to guide. Fail-open: `None` on any
            # trouble, and the validate response is unchanged.
            remediation = (
                _attach_connector_remediation(conn, org_id, cloud, fresh, outcome)
                if outcome["status"] not in ("active", "check_failed")
                else None
            )
            # T2 re-render + T3 escalation (unit R15 `tasks/03`, ADR 0083 §1/§3/§5) — same
            # gate as T1: only for a failure the customer's cloud actually answered. T2 may
            # demote the grant back to `pending`, so `fresh` is re-read after it runs.
            escalation = (
                _attach_connector_t2_t3(
                    conn,
                    app.state.db_path,
                    org_id,
                    cloud,
                    fresh,
                    outcome,
                    _render_grant_artifact_text(conn, org_id, cloud, fresh),
                    app.state.connector_escalation_publisher,
                )
                if outcome["status"] not in ("active", "check_failed")
                else {"t2": None, "t3": None}
            )
            if escalation.get("t2"):
                fresh = db.get_org_cloud_grant(conn, org_id, cloud)
            return {
                **outcome,
                "remediation": remediation,
                "t2": escalation.get("t2"),
                "t3": escalation.get("t3"),
                "grant": _cloud_grant_body(fresh),
            }
        finally:
            conn.close()

    @app.delete("/api/orgs/{org_id}/cloud-grants/{cloud}")
    def api_delete_cloud_grant(
        org_id: str, cloud: str, identity: Identity = Depends(require_csrf_header)
    ):
        """Forget our record of the grant.

        **This revokes nothing in the customer's account.** Only they can do that, so the
        response says which action is still theirs, in plain language (VD7). Reporting
        "disconnected" without saying so would leave a live trust relationship the admin
        believes they have removed."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            cloud = (cloud or "").strip().lower()
            if not db.delete_org_cloud_grant(conn, org_id, cloud):
                raise HTTPException(status_code=404, detail=f"No {cloud} grant for this org")
            return {
                "ok": True,
                "cloud": cloud,
                "revocation_required": True,
                "message": (
                    f"Removed this platform's record of the {cloud} grant. Access is NOT "
                    f"revoked until you {CLOUD_GRANT_REVOCATION_STEP.get(cloud, 'remove the trust relationship in your cloud console')} "
                    "— only you can do that, and it takes effect immediately."
                ),
            }
        finally:
            conn.close()

    # --- The delegated cloud step: issue / revoke the capability (unit R14, ADR 0082 §3) ---

    @app.post("/api/orgs/{org_id}/cloud-grants/{cloud}/delegation", status_code=201)
    def api_issue_cloud_grant_delegation(
        org_id: str,
        cloud: str,
        body: CloudGrantDelegationRequest,
        request: Request,
        identity: Identity = Depends(require_csrf_header),
    ):
        """Mint a signed, single-purpose, expiring link that lets whoever holds cloud
        access finish **this** grant for **this** org with no account (ADR 0082 §3).
        Admin-only — issuing a capability is a configuration act (ADR 0045).

        The link is not mailed (the hosted deployment holds no mailer, and an emailed
        capability is a worse artifact to leak than a copied one): the admin copies it.
        `recipient` is what they say they sent it to, shown back in the wait state.

        Re-issuing overwrites the previous link with a fresh `jti` and **never** re-mints
        the grant's `audience` or `external_id` (ADR 0082 §1, spec VD2) — those columns
        are in none of `set_org_cloud_grant_delegation`'s statements."""
        recipient = (body.recipient or "").strip()
        if not recipient:
            raise HTTPException(
                status_code=422,
                detail="recipient is required — the name or email of whoever will finish the connection",
            )
        if len(recipient) > 200:
            raise HTTPException(status_code=422, detail="recipient must be 200 characters or fewer")
        conn = db.get_connection(app.state.db_path)
        try:
            cloud = (cloud or "").strip().lower()
            _require_org_admin(conn, identity, org_id)
            row = db.get_org_cloud_grant(conn, org_id, cloud)
            if not row:
                raise HTTPException(status_code=404, detail=f"No {cloud} grant for this org")
            if row["status"] == "active":
                raise HTTPException(
                    status_code=409,
                    detail="This grant is already connected — there is nothing left to delegate.",
                )
            jti = auth.new_delegation_jti()
            now = _now_iso()
            expires_at = (
                datetime.now(timezone.utc)
                + timedelta(seconds=auth.CLOUD_DELEGATION_TOKEN_TTL_SECONDS)
            ).isoformat()
            db.set_org_cloud_grant_delegation(
                conn,
                org_id,
                cloud,
                jti=jti,
                recipient=recipient,
                issued_by=identity.user_id,
                issued_at=now,
                expires_at=expires_at,
            )
            token = auth.create_cloud_delegation_token(
                request.app.state.auth_config, org_id, cloud, jti
            )
            base = str(request.base_url).rstrip("/")
            link = (
                f"{base}/app/?delegation_token={urllib.parse.quote(token, safe='')}"
                f"&org={urllib.parse.quote(org_id, safe='')}&cloud={cloud}"
            )
            fresh = db.get_org_cloud_grant(conn, org_id, cloud)
            return {
                "cloud": cloud,
                "link": link,
                "expires_in_seconds": auth.CLOUD_DELEGATION_TOKEN_TTL_SECONDS,
                "delegation": _delegation_state(fresh),
            }
        finally:
            conn.close()

    @app.delete("/api/orgs/{org_id}/cloud-grants/{cloud}/delegation")
    def api_revoke_cloud_grant_delegation(
        org_id: str, cloud: str, identity: Identity = Depends(require_csrf_header)
    ):
        """Revoke the delegation link now. Immediate: `revoke_org_cloud_grant_delegation`
        clears `delegation_jti`, so the next request under the old link fails the `jti`
        match within the same request cycle — there is no cached allow (Evaluation
        Criterion 4). Admin-only. `audience` / `external_id` are untouched."""
        conn = db.get_connection(app.state.db_path)
        try:
            cloud = (cloud or "").strip().lower()
            _require_org_admin(conn, identity, org_id)
            row = db.get_org_cloud_grant(conn, org_id, cloud)
            if not row:
                raise HTTPException(status_code=404, detail=f"No {cloud} grant for this org")
            revoked = db.revoke_org_cloud_grant_delegation(conn, org_id, cloud)
            return {
                "cloud": cloud,
                "revoked": revoked,
                "delegation": _delegation_state(db.get_org_cloud_grant(conn, org_id, cloud)),
            }
        finally:
            conn.close()

    @app.get("/api/runtime/tenant-config")
    def api_runtime_tenant_config(
        tenant_id: Optional[str] = None,
        repo: Optional[str] = None,
        installation_id: Optional[int] = None,
        ado_project: Optional[str] = None,
        identity: Identity = Depends(get_identity),
    ):
        """The hosted source behind `TenantRegistry` (unit P7, ADR 0065 §3) — the
        execution runtime reads routing config here over a scoped PAT (ADR 0044) and
        never touches the hosted DB (ADR 0060). No selector ⇒ the caller's own org; a
        `tenant_id` / `repo` full-name / GitHub App `installation_id` / `ado_project`
        selector resolves another key to an org, which must still be the caller's own
        (else `403`/`404`). `tenant_id` is not an authorization decision (ADR 0065 §6) —
        this check only stops one org reading another's config over a shared PAT. The
        body carries binding **references** only, never a resolved secret."""
        given = [s for s in (tenant_id, repo, installation_id, ado_project) if s is not None]
        if len(given) > 1:
            raise HTTPException(
                status_code=422,
                detail="pass at most one of tenant_id / repo / installation_id / ado_project",
            )
        conn = db.get_connection(app.state.db_path)
        try:
            if tenant_id is not None:
                target = tenant_id
            elif repo is not None:
                target = db.find_org_id_by_repo_full_name(conn, repo)
            elif installation_id is not None:
                target = db.find_org_id_by_installation_id(conn, installation_id)
            elif ado_project is not None:
                target = db.find_org_id_by_ado_project(conn, ado_project)
            else:
                target = identity.org_id

            if target is None:
                raise HTTPException(status_code=404, detail="No tenant matches that selector")
            if target != identity.org_id:
                raise HTTPException(status_code=403, detail="That tenant belongs to another org")
            if db.get_org(conn, identity.org_id) is None:
                raise HTTPException(status_code=404, detail="Org not found")
            return _build_tenant_config_dict(conn, identity.org_id)
        finally:
            conn.close()

    @app.get("/api/tenants")
    def api_list_tenants(identity: Identity = Depends(get_identity)):
        """Credential-free tenant list — spec phase-1/08 § API Contract (unit P7).
        Resolves through `TenantRegistry`, so it serves the `config/tenants.json`
        entries on the local-dev / self-hosted path; on the hosted path
        `list_tenants()` is empty and the caller falls back to free text. The payload
        carries **no** secret-store binding or credential (`key_vault_uri`,
        `secrets_manager_arn`, `secret_manager_project`) — this data is display-only
        and, per ADR 0065 §6, `tenant_id` is never an authorization decision."""
        from agent_core.tenant_registry import TenantRegistry, TenantRegistryError

        try:
            tenants = TenantRegistry().list_tenants()
        except TenantRegistryError:
            logger.exception("tenant registry is unreadable; serving empty tenant list")
            return []
        return [
            {
                "tenant_id": t.tenant_id,
                "deployment_model": t.deployment_model,
                "repos": list(t.repos),
                "cloud_provider": t.environment.cloud_provider if t.environment else None,
            }
            for t in tenants
        ]

    @app.get("/api/orgs/{org_id}/repos")
    def api_list_repos(org_id: str, identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            return db.list_repo_connections(conn, org_id)
        finally:
            conn.close()

    @app.post("/api/orgs/{org_id}/repos")
    def api_create_repo(org_id: str, body: RepoConnectionCreateRequest, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            _validate_remote_url(body.remote_url)
            _validate_execution_mode(body.execution_mode)
            connection_id = str(uuid.uuid4())
            db.create_repo_connection(
                conn,
                connection_id,
                org_id,
                provider=body.provider,
                remote_url=body.remote_url,
                default_branch=body.default_branch,
                cache_mode=body.cache_mode,
                cache_config=body.cache_config_ref,
                execution_mode=body.execution_mode,
            )
            return db.get_repo_connection(conn, org_id, connection_id)
        finally:
            conn.close()

    @app.delete("/api/orgs/{org_id}/repos/{repo_id}")
    def api_delete_repo(org_id: str, repo_id: str, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            if not db.delete_repo_connection(conn, org_id, repo_id):
                raise HTTPException(status_code=404, detail="Repo connection not found")
            return {"ok": True}
        finally:
            conn.close()

    # --- Onboarding (Phase D spec 06, D1/D2/D3/D6; local-first unit X3) ---------

    @app.post("/api/orgs/{org_id}/repos/{repo_id}/onboard")
    def api_onboard_repo(org_id: str, repo_id: str, identity: Identity = Depends(require_csrf_header)):
        """For a `hosted` connection, enqueues `agent-cli onboard-repo` as a job
        (Orchestrator v1) — indexing a real repo exceeds any sane HTTP timeout. For a
        `local` connection (the default — ADR 0070 §4) it enqueues nothing and returns the
        command the admin runs on their own runtime."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            repo = db.get_repo_connection(conn, org_id, repo_id)
            if not repo:
                raise HTTPException(status_code=404, detail="Repo connection not found")
            job_id = enqueue_reindex_job(conn, org_id, repo, identity.email or "unknown")
            if job_id is None:
                return {
                    "execution_mode": "local",
                    "command": local_onboard_command(org_id, repo),
                }
            return db.get_job(conn, org_id, job_id)
        finally:
            conn.close()

    @app.post("/api/orgs/{org_id}/repos/{repo_id}/reindex")
    def api_reindex_repo(org_id: str, repo_id: str, identity: Identity = Depends(require_csrf_header)):
        """Manual re-index trigger (Step 8) for an already-onboarded repo — same job as
        `/onboard`, exposed under its own name so the UI's "reindex now" action doesn't
        read like re-running first-run onboarding. Doesn't touch `last_push_seen_at`:
        that column tracks webhook push delivery specifically."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, org_id)
            repo = db.get_repo_connection(conn, org_id, repo_id)
            if not repo:
                raise HTTPException(status_code=404, detail="Repo connection not found")
            job_id = enqueue_reindex_job(conn, org_id, repo, identity.email or "unknown")
            if job_id is None:
                return {"execution_mode": "local", "command": local_onboard_command(org_id, repo)}
            return db.get_job(conn, org_id, job_id)
        finally:
            conn.close()

    def _onboarding_prerequisites(conn, org_id: str, repo: dict, steps: dict, execution_mode: str) -> list:
        """The hard prerequisites for an onboard + interview to succeed, each with a live
        state (unit D6, phase-d/13 tasks/03 Step 3). Plain language — a non-technical
        admin (ADR 0045) must be able to act on every `action` string without knowing a
        field key. `status` is one of `ok` / `missing` / `warn` / `unknown`."""
        rc = db.get_org_runtime_config(conn, org_id) or {}
        out = []

        repo_step = steps.get("repo_reachable") or steps.get("clone") or {}
        if repo_step.get("status") == "done":
            out.append({"key": "repo_reachable", "label": "Repository reachable",
                        "status": "ok", "detail": "last onboard reached the repository", "action": None})
        elif repo_step.get("status") == "error":
            out.append({"key": "repo_reachable", "label": "Repository reachable", "status": "missing",
                        "detail": repo_step.get("error") or "the last onboard could not reach the repository",
                        "action": "Check the repo URL and that the runtime has access to it."})
        else:
            out.append({"key": "repo_reachable", "label": "Repository reachable", "status": "unknown",
                        "detail": "not checked yet — run an onboard", "action": None})

        provider = rc.get("cloud_provider")
        binding_field = CLOUD_BINDING_FIELD.get(provider or "")
        if not rc:
            out.append({"key": "runtime_config", "label": "Runtime configuration", "status": "warn",
                        "detail": "not configured — the runtime will use defaults (deployment model B, no cloud)",
                        "action": "An admin can set the deployment model and cloud provider under Runtime configuration."})
        else:
            out.append({"key": "runtime_config", "label": "Runtime configuration", "status": "ok",
                        "detail": f"deployment model {rc.get('deployment_model', 'B')}"
                                  + (f", cloud {provider}" if provider else ", no cloud provider"),
                        "action": None})

        if not provider:
            out.append({"key": "secret_store_binding", "label": "Secret store", "status": "ok",
                        "detail": "no cloud provider selected — no secret store binding needed", "action": None})
        elif binding_field and rc.get(binding_field):
            out.append({"key": "secret_store_binding", "label": "Secret store", "status": "ok",
                        "detail": f"{provider} binding is set", "action": None})
        else:
            label = {"azure": "Key Vault URI", "aws": "Secrets Manager ARN",
                     "gcp": "Secret Manager project id"}.get(provider, "secret store binding")
            out.append({"key": "secret_store_binding", "label": "Secret store", "status": "missing",
                        "detail": f"{provider} is selected but its {label} is not set",
                        "action": f"An admin must enter the {label} under Runtime configuration."})

        interview = steps.get("interview") or {}
        if interview.get("skipped") and "credential" in str(interview.get("reason", "")).lower():
            out.append({"key": "llm_credentials", "label": "AI model credentials", "status": "missing",
                        "detail": "the last onboard skipped the interview — no AI model credentials were configured",
                        "action": "A developer must configure an Anthropic (or configured provider) API key on the runtime, then re-onboard."})
        elif interview and not interview.get("skipped"):
            out.append({"key": "llm_credentials", "label": "AI model credentials", "status": "ok",
                        "detail": "the last onboard ran the interview", "action": None})
        else:
            out.append({"key": "llm_credentials", "label": "AI model credentials", "status": "unknown",
                        "detail": "verified on the runtime, not from here — run `agent-cli doctor` on the machine that runs onboarding",
                        "action": None})

        if execution_mode == "local":
            out.append({"key": "execution_location", "label": "Where onboarding runs", "status": "ok",
                        "detail": "this connection runs onboarding on your own runtime (local-first, ADR 0070)",
                        "action": "Run the command shown below on that machine."})
        else:
            out.append({"key": "execution_location", "label": "Where onboarding runs", "status": "ok",
                        "detail": "hosted — a worker runs onboarding for you; nothing to run yourself", "action": None})
        return out

    @app.get("/api/orgs/{org_id}/repos/{repo_id}/onboarding")
    def api_get_onboarding(org_id: str, repo_id: str, identity: Identity = Depends(get_identity)):
        from agent_core import git_redaction

        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            repo = db.get_repo_connection(conn, org_id, repo_id)
            if not repo:
                raise HTTPException(status_code=404, detail="Repo connection not found")
            state = json.loads(repo["onboarding_state"]) if repo.get("onboarding_state") else {"status": "not_started", "steps": {}}
            last_push_seen_at = repo.get("last_push_seen_at")
            last_reindexed_at = repo.get("last_reindexed_at")
            # Step 9's "simple threshold" staleness signal: a push arrived that no
            # completed reindex has caught up to yet (e.g. webhook-triggered job still
            # running, or delivery never resulted in a queued job at all).
            stale = bool(last_push_seen_at) and (
                not last_reindexed_at or last_push_seen_at > last_reindexed_at
            )
            steps = state.get("steps", {})
            execution_mode = repo.get("execution_mode") or "local"
            prerequisites = _onboarding_prerequisites(conn, org_id, repo, steps, execution_mode)
            return {
                "repo_id": repo_id,
                "status": state.get("status", "not_started"),
                "steps": state.get("steps", {}),
                "error": state.get("error"),
                "has_product_rules_override": bool(repo.get("product_rules_override")),
                "last_push_seen_at": last_push_seen_at,
                "last_reindexed_at": last_reindexed_at,
                "stale": stale,
                # unit X3 / ADR 0070 §5: a row stored before write-time validation may
                # still carry an embedded PAT. Surface it as an admin action (rotate the
                # token, re-enter the URL) — the stored value is never rewritten here.
                "credential_in_url": git_redaction.url_has_embedded_credentials(repo.get("remote_url")),
                # unit X3 / ADR 0070 §4: `local` connections onboard from the customer's
                # own runtime; `awaiting_runtime` is set when an onboard/reindex is due but
                # there is no hosted worker to run it (the checklist renders the command).
                "execution_mode": repo.get("execution_mode") or "local",
                "awaiting_runtime": bool(state.get("awaiting_runtime")),
                "local_onboard_command": (
                    local_onboard_command(org_id, repo)
                    if execution_mode == "local"
                    else None
                ),
                # unit D6 (phase-d/13 tasks/03 Step 3): the hard prerequisites for a
                # successful onboard + interview and their live state, so the admin
                # learns what is missing here rather than from a git error.
                "prerequisites": prerequisites,
            }
        finally:
            conn.close()

    @app.post("/api/orgs/{org_id}/repos/{repo_id}/onboarding-state", status_code=200)
    def api_ingest_onboarding_state(
        org_id: str,
        repo_id: str,
        body: OnboardingStateIngestRequest,
        identity: Identity = Depends(get_identity),
    ):
        """The customer runtime reports onboarding progress here (unit X3 / ADR 0070 §4,
        `tasks/03` Step 5) — PAT-authenticated, same `get_identity` dependency as
        `POST /api/runs`. The runtime holds no DB access; this is how a `local` onboard's
        per-step `onboarding_state` reaches the hosted checklist. The org is the PAT's own
        org; `org_id` in the path must match it. Clears `awaiting_runtime` on the first
        report."""
        if identity.org_id != org_id:
            raise HTTPException(status_code=404, detail="Repo connection not found")
        conn = db.get_connection(app.state.db_path)
        try:
            repo = db.get_repo_connection(conn, org_id, repo_id)
            if not repo:
                raise HTTPException(status_code=404, detail="Repo connection not found")
            state = dict(body.onboarding_state)
            state.pop("awaiting_runtime", None)  # a report means the runtime picked it up
            db.update_repo_connection_onboarding_state(conn, org_id, repo_id, json.dumps(state))
            if state.get("status") == "succeeded":
                db.record_repo_connection_reindexed(conn, org_id, repo_id)
            return {"ok": True}
        finally:
            conn.close()

    @app.post("/api/orgs/{org_id}/repos/{repo_id}/product-rules")
    def api_repo_product_rules_action(
        org_id: str, repo_id: str, body: ProductRulesActionRequest, identity: Identity = Depends(require_csrf_header)
    ):
        if body.action not in ("template", "skip"):
            raise HTTPException(status_code=422, detail="action must be 'template' or 'skip'")
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            if not db.get_repo_connection(conn, org_id, repo_id):
                raise HTTPException(status_code=404, detail="Repo connection not found")
            content = STARTER_PRODUCT_RULES_TEMPLATE if body.action == "template" else None
            db.set_repo_connection_product_rules_override(conn, org_id, repo_id, content)
            return {"repo_id": repo_id, "action": body.action}
        finally:
            conn.close()

    # --- Bearer PATs (D9, ADR 0020) ---------------------------------------

    @app.get("/api/tokens")
    def api_list_tokens(identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            tokens = db.list_api_tokens(conn, identity.user_id)
        finally:
            conn.close()
        # Never the secret — prefix + created/last-used only (API Contract).
        return [
            {
                "id": t["id"],
                "name": t["name"],
                "prefix": t["prefix"],
                "created_at": t["created_at"],
                "last_used_at": t["last_used_at"],
                "expires_at": t["expires_at"],
                "revoked_at": t["revoked_at"],
            }
            for t in tokens
        ]

    @app.post("/api/tokens")
    def api_create_token(body: ApiTokenCreateRequest, identity: Identity = Depends(require_csrf_header)):
        plaintext, prefix, token_hash = auth.generate_api_token()
        expires_at = None
        if body.expires_in_days:
            from datetime import datetime, timedelta, timezone

            expires_at = (datetime.now(timezone.utc) + timedelta(days=body.expires_in_days)).isoformat()

        conn = db.get_connection(app.state.db_path)
        try:
            token_id = str(uuid.uuid4())
            db.create_api_token(
                conn, token_id, identity.user_id, identity.org_id, body.name, token_hash, prefix, expires_at
            )
        finally:
            conn.close()
        # The plaintext appears exactly once, here, and is never recoverable afterward.
        return {"id": token_id, "name": body.name, "prefix": prefix, "token": plaintext, "expires_at": expires_at}

    @app.delete("/api/tokens/{token_id}")
    def api_revoke_token(token_id: str, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            if not db.revoke_api_token(conn, identity.user_id, token_id):
                raise HTTPException(status_code=404, detail="Token not found")
            return {"ok": True}
        finally:
            conn.close()

    # --- Notification preferences (Phase D spec 08, task 02, D4/D5) -------
    # Thin wrappers over task 01's db_sqlite.py/db_postgres.py functions — no new
    # approval logic per the spec's API Contract section. An empty list from GET is
    # valid: it means "all defaults" (D4: immediate for approvals, digest otherwise).

    @app.get("/api/me/notification-preferences")
    def api_list_notification_preferences(identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            return db.list_notification_preferences(conn, identity.user_id, identity.org_id)
        finally:
            conn.close()

    @app.put("/api/me/notification-preferences")
    def api_update_notification_preference(
        body: NotificationPreferenceUpdateRequest, identity: Identity = Depends(require_csrf_header)
    ):
        conn = db.get_connection(app.state.db_path)
        try:
            db.upsert_notification_preference(
                conn, identity.user_id, identity.org_id, body.event_type, body.channel, body.frequency
            )
            return db.list_notification_preferences(conn, identity.user_id, identity.org_id)
        finally:
            conn.close()

    # --- JSON API -----------------------------------------------------

    @app.post("/api/runs", status_code=201)
    def api_ingest_run(body: RunIngestRequest, identity: Identity = Depends(get_identity)):
        """Ingest an already-completed native-skill run (phase-b/13, ADR 0044).

        `initiated_by` and `tenant_id` are stamped from the authenticated Identity — never
        read from the body (Review Note 1). Only terminal `status` values are accepted;
        there is no companion "start"/"running" call (VD3).
        """
        if body.status not in _TERMINAL_RUN_STATES:
            raise HTTPException(
                status_code=422,
                detail=f"status must be one of {sorted(_TERMINAL_RUN_STATES)}, not {body.status!r}",
            )

        from agent_monitoring.history import AgentHistoryEngine, AgentRunRecord

        record = AgentRunRecord(
            run_id=str(uuid.uuid4()),
            tenant_id=identity.org_id,
            repo=body.repo,
            pr_number=body.pr_number,
            action=body.action,
            deployment_model="native",
            status=body.status,
            started_at=body.started_at,
            completed_at=body.completed_at,
            error=body.error,
            report_chars=len(body.report) if body.report else None,
            initiated_by=identity.email or identity.user_id,
            cost_usd=body.cost_usd,
            input_tokens=body.input_tokens,
            output_tokens=body.output_tokens,
        )

        engine = AgentHistoryEngine(sqlite_path=app.state.db_path)
        engine.record_terminal_run(record)

        if body.context_snapshot is not None:
            conn = db.get_connection(app.state.db_path)
            try:
                db.save_context_snapshot(conn, record.run_id, json.dumps(body.context_snapshot))
            finally:
                conn.close()

        return {"run_id": record.run_id}

    @app.post("/api/cloud-proposals", status_code=201)
    def api_ingest_cloud_proposal(
        body: CloudProposalRequest, identity: Identity = Depends(get_identity)
    ):
        """Ingest a Track C `ChangeProposal` from the execution runtime (unit R7,
        ADR 0063 §5 / spec phase-b/22 VD5–VD6). Creates one `pending_approval` run + one
        `cloud_change` approval assigned to the org's SRE/Ops slot (or the earliest admin
        as substitute). The hosted app stores and displays — it never runs a `commands[]`
        entry (ADR 0057). `tenant_id` / `initiated_by` come from the Identity, never the body."""
        from agent_monitoring.history import AgentHistoryEngine, AgentRunRecord

        now = _now_iso()
        record = AgentRunRecord(
            run_id=str(uuid.uuid4()),
            tenant_id=identity.org_id,
            repo=body.repo,
            pr_number=0,
            action=body.action,
            deployment_model="native",
            status="pending_approval",
            started_at=now,
            completed_at=now,
            initiated_by=identity.email or identity.user_id,
        )
        AgentHistoryEngine(sqlite_path=app.state.db_path).record_terminal_run(record)

        conn = db.get_connection(app.state.db_path)
        try:
            assignee, is_substitute = _resolve_org_persona_assignee(conn, identity.org_id, "sre_ops")
            approval_id = db.create_approval(
                conn,
                record.run_id,
                CLOUD_CHANGE_GATE_TYPE,
                body.pr_url or "",
                persona="sre_ops",
                assigned_to=assignee,
            )
            db.update_approval_patch_data(
                conn,
                approval_id,
                json.dumps(
                    {
                        "summary": body.summary,
                        "proposal": body.proposal,
                        "pr_url": body.pr_url,
                        "assignee_is_substitute": is_substitute,
                    }
                ),
            )
            return {
                "proposal_id": approval_id,
                "run_id": record.run_id,
                "assigned_to": assignee,
                "assignee_is_substitute": is_substitute,
                "status": "pending",
            }
        finally:
            conn.close()

    @app.post("/api/cloud-proposals/{proposal_id}/verification")
    def api_post_cloud_verification(
        proposal_id: str, body: dict, identity: Identity = Depends(get_identity)
    ):
        """Record a read-only `expected_check` result onto a `cloud_change` gate (unit R7
        tasks/02). Merged into the approval's `patch_data` under `verification` — it never
        moves the gate off `pending` (approval is a human act). 404 if not a cloud_change
        approval in this org."""
        conn = db.get_connection(app.state.db_path)
        try:
            approval = db.get_approval(conn, identity.org_id, proposal_id)
            if not approval or approval["type"] != CLOUD_CHANGE_GATE_TYPE:
                raise HTTPException(status_code=404, detail="No such cloud-change proposal")
            payload = json.loads(approval["patch_data"] or "{}")
            payload["verification"] = body
            db.update_approval_patch_data(conn, proposal_id, json.dumps(payload))
            return {"proposal_id": proposal_id, "recorded": True, "ok": bool(body.get("ok"))}
        finally:
            conn.close()

    @app.post("/api/baseline/sections", status_code=201)
    def api_ingest_baseline_section(
        body: BaselineSectionIngestRequest, identity: Identity = Depends(get_identity)
    ):
        """Ingest one derived arc42 baseline section (unit D1, ADR 0047), or a
        hand-authored vision section (unit D5, ADR 0076 §1).

        Idempotent on content hash: the same text twice yields one row with an unchanged
        `version`; changed text bumps `version` and stays `observed`. `tenant_id` comes
        from the authenticated Identity, never the body.

        A cookie-authenticated call is always a human authoring a section through the
        web app — the server stamps `produced_by="authored:<email>"` itself and ignores
        any `input_digest`/`correspondence` the body carries, since no deterministic
        input document exists for hand-typed text (ADR 0076 §1). A PAT/bearer call (the
        runtime reporting a real derivation) is unchanged.
        """
        produced_by = body.produced_by
        input_digest = body.input_digest
        correspondence = body.correspondence
        if identity.auth_source == "cookie":
            produced_by = f"authored:{identity.email or 'unknown'}"
            input_digest = None
            correspondence = None
        conn = db.get_connection(app.state.db_path)
        try:
            connection = db.get_repo_connection(conn, identity.org_id, body.repo_connection_id)
            if not connection:
                raise HTTPException(
                    status_code=404,
                    detail=f"repo connection {body.repo_connection_id!r} not found",
                )
            edges = correspondence or []
            for e in edges:
                if e.get("source") not in ("structural", "llm"):
                    raise HTTPException(
                        status_code=422,
                        detail=f"correspondence source {e.get('source')!r} must be 'structural' or 'llm'",
                    )
            before = db.get_baseline_section(
                conn, identity.org_id, body.repo_connection_id, body.arc42_section
            )
            row = db.upsert_baseline_section(
                conn,
                identity.org_id,
                id=str(uuid.uuid4()),
                repo_connection_id=body.repo_connection_id,
                arc42_section=body.arc42_section,
                text=body.text,
                produced_by=produced_by,
                input_digest=input_digest,
            )
            # Write edges only when the section row itself was (re)written — an
            # input-digest no-op means identical input ⇒ identical edges, and a needless
            # rewrite is churn (and a false change signal for D3). (spec phase-d/11 Trap 3)
            changed = (
                before is None
                or before["version"] != row["version"]
                or before["updated_at"] != row["updated_at"]
            )
            if changed and correspondence is not None:
                db.replace_section_correspondence_edges(
                    conn,
                    identity.org_id,
                    repo_connection_id=body.repo_connection_id,
                    arc42_section=body.arc42_section,
                    edges=[(e["artifact_path"], e["source"]) for e in edges],
                )
            # Staleness propagation (unit D3): only on a real version bump — a no-op
            # ingest or a first insert must not fire. Best-effort — a recompute failure
            # must not 500 the ingest (the section still stored; it recomputes next time).
            prior_version = before["version"] if before else 0
            if changed and row["version"] > prior_version:
                try:
                    recompute_section_staleness(
                        conn,
                        identity.org_id,
                        repo_connection_id=body.repo_connection_id,
                        arc42_section=body.arc42_section,
                        current_version=row["version"],
                    )
                except Exception:  # noqa: BLE001 - surfaced-not-enforced, never fatal
                    logger.exception(
                        "staleness recompute failed for %s/%s",
                        body.repo_connection_id,
                        body.arc42_section,
                    )
        finally:
            conn.close()
        return {
            "arc42_section": row["arc42_section"],
            "version": row["version"],
            "status": row["status"],
        }

    @app.post("/api/docs-mirror/files", status_code=201)
    def api_ingest_docs_mirror(
        body: DocMirrorIngestRequest, identity: Identity = Depends(get_identity)
    ):
        """Ingest the current documentation file set for one repo connection (unit D7,
        ADR 0075). `tenant_id` comes from the authenticated Identity, never the body.

        Reconciles the connection's full mirror row set to `body.files` — upserts every
        listed path by content hash, deletes any existing row for a path not listed (the
        customer removed that file since the last report). No ratification, no
        `arc42_section`, no version history — see ADR 0075 Decision 2/3.
        """
        conn = db.get_connection(app.state.db_path)
        try:
            connection = db.get_repo_connection(conn, identity.org_id, body.repo_connection_id)
            if not connection:
                raise HTTPException(
                    status_code=404,
                    detail=f"repo connection {body.repo_connection_id!r} not found",
                )
            rows = db.replace_doc_mirror_files(
                conn,
                identity.org_id,
                repo_connection_id=body.repo_connection_id,
                files=[{"path": f.path, "text": f.text} for f in body.files],
                produced_by="onboarding",
            )
        finally:
            conn.close()
        return {
            "repo_connection_id": body.repo_connection_id,
            "files": [{"file_path": r["file_path"], "version": r["version"]} for r in rows],
        }

    @app.get("/api/baseline/sections/digest")
    def api_get_baseline_section_digest(
        repo_connection_id: str,
        arc42_section: str,
        identity: Identity = Depends(get_identity),
    ):
        """The runtime's pre-draft input-gate (ADR 0048 §2): return the stored
        `input_digest` for one section so `agent-cli report-baseline` can skip the LLM
        pass when its locally-computed digest matches. `404` when the section has no row
        yet (or the connection is not the caller's — same shape as the ingest handler)."""
        conn = db.get_connection(app.state.db_path)
        try:
            connection = db.get_repo_connection(conn, identity.org_id, repo_connection_id)
            if not connection:
                raise HTTPException(
                    status_code=404,
                    detail=f"repo connection {repo_connection_id!r} not found",
                )
            row = db.get_baseline_section(conn, identity.org_id, repo_connection_id, arc42_section)
        finally:
            conn.close()
        if not row:
            raise HTTPException(status_code=404, detail="baseline section not derived yet")
        return {"input_digest": row["input_digest"], "version": row["version"]}

    @app.post("/api/baseline/sections/{section_id}/ratification", status_code=201)
    def api_open_section_ratification(
        section_id: str,
        body: SectionRatificationOpenRequest,
        identity: Identity = Depends(require_csrf_header),
    ):
        """Open a `section_ratification` approval for one baseline section (unit D1,
        ADR 0047 §5). The section's *current* version is recorded as the ratification
        target; resolving the gate through `POST /api/approvals/{id}/approve` denormalizes
        the outcome onto the row and refuses if the version has since moved.

        Unit D4 (ADR 0074): a `persona="sre_ops"` open resolves `assigned_to` server-side
        via `_resolve_org_persona_assignee`, same as `cloud_change`. Unit D4 (ADR 0073):
        opening a gate on section 11 attaches the latest repo-scoped `kind="reliability"`
        digest (id + narrative) into `patch_data` — evidence for the signer, never a write
        to the section's own `text`/`version`/`content_hash`."""
        conn = db.get_connection(app.state.db_path)
        try:
            section = db.get_baseline_section_by_id(conn, identity.org_id, section_id)
            if not section:
                raise HTTPException(status_code=404, detail="baseline section not found")

            assigned_to = None
            if body.persona == "sre_ops":
                assigned_to, _is_substitute = _resolve_org_persona_assignee(
                    conn, identity.org_id, "sre_ops"
                )

            extra_patch_data = None
            if section["arc42_section"] == "11":
                report = db.get_latest_audit_report(
                    conn,
                    kind="reliability",
                    tenant_id=identity.org_id,
                    repo_connection_id=section["repo_connection_id"],
                )
                if report:
                    extra_patch_data = {
                        "audit_report_id": report["report_id"],
                        "audit_report_narrative": report.get("narrative"),
                    }

            approval_id = db.create_section_ratification_approval(
                conn,
                identity.org_id,
                baseline_section_id=section_id,
                arc42_section=section["arc42_section"],
                target_version=section["version"],
                persona=body.persona,
                assigned_to=assigned_to,
                extra_patch_data=extra_patch_data,
            )
            return db.get_approval(conn, identity.org_id, approval_id)
        finally:
            conn.close()

    def _baseline_row_public(row: dict) -> dict:
        return {
            "id": row["id"],
            "arc42_section": row["arc42_section"],
            "version": row["version"],
            "status": row["status"],
            "produced_by": row["produced_by"],
            "ratified_against_version": row["ratified_against_version"],
            "updated_at": row["updated_at"],
        }

    @app.get("/api/orgs/{org_id}/repos/{repo_id}/baseline")
    def api_get_repo_baseline(
        org_id: str, repo_id: str, identity: Identity = Depends(get_identity)
    ):
        """The Product Architecture Baseline for one repo connection (unit D1, ADR 0047):
        one row per arc42 section a built agent has derived, each with its version and
        `observed`/`ratified` status. Org-scoped — another org's token gets a 404."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            if not db.get_repo_connection(conn, org_id, repo_id):
                raise HTTPException(status_code=404, detail="Repo connection not found")
            rows = db.get_baseline_sections(conn, org_id, repo_id)
            out = []
            for r in rows:
                has_stale = any(
                    a.get("stale")
                    for a in db.list_resolved_section_ratifications(conn, org_id, r["id"])
                )
                out.append({**_baseline_row_public(r), "has_stale_ratification": has_stale})
        finally:
            conn.close()
        return out

    @app.get("/api/orgs/{org_id}/repos/{repo_id}/baseline/{arc42_section}")
    def api_get_repo_baseline_section(
        org_id: str, repo_id: str, arc42_section: str, identity: Identity = Depends(get_identity)
    ):
        """One baseline section including its current derived `text` (unit D1)."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            if not db.get_repo_connection(conn, org_id, repo_id):
                raise HTTPException(status_code=404, detail="Repo connection not found")
            row = db.get_baseline_section(conn, org_id, repo_id, arc42_section)
        finally:
            conn.close()
        if not row:
            raise HTTPException(status_code=404, detail="baseline section not derived yet")
        return {**_baseline_row_public(row), "text": row["text"]}

    @app.get("/api/orgs/{org_id}/repos/{repo_id}/baseline/{arc42_section}/artifacts")
    def api_get_section_artifacts(
        org_id: str, repo_id: str, arc42_section: str, identity: Identity = Depends(get_identity)
    ):
        """Forward correspondence query (unit D2, spec phase-d/11): the code artifacts
        realizing one baseline section, each tagged `structural` or `llm`, from the
        stored `section_correspondence_edges` — no `codebase-map.json` read. `404` when
        the section has no `baseline_sections` row. Cookie auth + org membership."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            if not db.get_repo_connection(conn, org_id, repo_id):
                raise HTTPException(status_code=404, detail="Repo connection not found")
            if not db.get_baseline_section(conn, org_id, repo_id, arc42_section):
                raise HTTPException(status_code=404, detail="baseline section not derived yet")
            return db.get_section_artifacts(conn, org_id, repo_id, arc42_section)
        finally:
            conn.close()

    @app.get("/api/orgs/{org_id}/repos/{repo_id}/docs-mirror")
    def api_get_docs_mirror(
        org_id: str, repo_id: str, identity: Identity = Depends(get_identity)
    ):
        """The documentation mirror for one repo connection (unit D7, ADR 0075): one row
        per verbatim documentation file discovered during onboarding, each with its
        content-hash `version`. List view — no `text` (use the per-file route). Org-scoped;
        another org's token gets a 404."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            if not db.get_repo_connection(conn, org_id, repo_id):
                raise HTTPException(status_code=404, detail="Repo connection not found")
            rows = db.get_doc_mirror_files(conn, org_id, repo_id)
        finally:
            conn.close()
        return [
            {
                "file_path": r["file_path"],
                "version": r["version"],
                "content_hash": r["content_hash"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]

    @app.get("/api/orgs/{org_id}/repos/{repo_id}/docs-mirror/{file_path:path}")
    def api_get_docs_mirror_file(
        org_id: str, repo_id: str, file_path: str, identity: Identity = Depends(get_identity)
    ):
        """One mirrored documentation file including its current verbatim `text` (unit D7,
        ADR 0075). `404` when the path is not in the mirror."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            if not db.get_repo_connection(conn, org_id, repo_id):
                raise HTTPException(status_code=404, detail="Repo connection not found")
            row = db.get_doc_mirror_file(conn, org_id, repo_id, file_path)
        finally:
            conn.close()
        if not row:
            raise HTTPException(status_code=404, detail="file not in the documentation mirror")
        return {
            "file_path": row["file_path"],
            "version": row["version"],
            "content_hash": row["content_hash"],
            "updated_at": row["updated_at"],
            "text": row["text"],
        }

    @app.get("/api/ontology")
    def api_get_ontology(org_id: str, version: Optional[int] = None, identity: Identity = Depends(get_identity)):
        """The authored product ontology (unit D6, ADR 0071 §1/§7) — categories, fields,
        plain-language questions, `required`/`consumed_by`. Any org member may read
        (ADR 0037); `org_id` is required only to gate the read behind membership, the
        artifact itself is not org-scoped."""
        from agent_core.ontology import load_ontology

        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            ontology = load_ontology(version=version)
        finally:
            conn.close()
        return ontology.to_dict()

    @app.get("/api/orgs/{org_id}/products/{product_id}/profile")
    def api_get_product_profile(
        org_id: str, product_id: str, identity: Identity = Depends(get_identity)
    ):
        """The product profile and its answers (unit D6, ADR 0071 §4/§5). `404` when no
        such product profile exists in this org."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            profile = db.get_product_profile(conn, org_id, product_id)
            if not profile:
                raise HTTPException(status_code=404, detail="product profile not found")
            answers = db.get_profile_answers(conn, org_id, product_id)
        finally:
            conn.close()
        return {"profile": profile, "answers": answers}

    @app.get("/api/orgs/{org_id}/products/{product_id}/profile/completeness")
    def api_get_product_profile_completeness(
        org_id: str, product_id: str, identity: Identity = Depends(get_identity)
    ):
        """Completeness computed from the schema and the stored answers (unit D6, ADR
        0071 §7) — `{overall, by_category, missing_required}`, never stored (`A8`)."""
        from agent_core.ontology import compute_completeness, load_ontology

        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            profile = db.get_product_profile(conn, org_id, product_id)
            if not profile:
                raise HTTPException(status_code=404, detail="product profile not found")
            answers = db.get_profile_answers(conn, org_id, product_id)
            ontology = load_ontology(version=profile["ontology_version"])
        finally:
            conn.close()
        return compute_completeness(ontology, answers)

    @app.post("/api/orgs/{org_id}/product-profile", status_code=200)
    def api_ensure_org_product_profile(
        org_id: str, identity: Identity = Depends(get_identity)
    ):
        """Get-or-create the org's single product profile (unit D6, ADR 0077 — one
        profile per org; org ≡ tenant, ADR 0067). Idempotent. Any org member or the
        org's scoped PAT (a live `cmd_onboard_repo` run resolves the
        `product_profile_id` for the interview here). The profile is named after the
        org; `ontology_version` is pinned to the current authored artifact."""
        from agent_core.ontology import load_ontology

        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            org = db.get_org(conn, org_id)
            profile = db.get_or_create_org_product_profile(
                conn,
                org_id,
                name=(org or {}).get("name") or "Product",
                ontology_version=load_ontology().version,
            )
        finally:
            conn.close()
        return profile

    def _write_through_org_runtime_config(conn, org_id: str, field_key: str, value, updated_by: Optional[str]) -> None:
        """Write one profile answer through to `org_runtime_config` (unit D6, ADR 0071
        §4, tasks/02 Step 4) via the **same** validated path `PUT
        /api/orgs/{id}/runtime-config` uses — `_validate_binding_reference` still runs,
        and the full-replace upsert reads the existing row first so an unrelated field
        already set there is preserved (Review Note 1: never a second authoritative
        copy)."""
        existing = db.get_org_runtime_config(conn, org_id) or {}
        kwargs = {
            "deployment_model": existing.get("deployment_model", "B"),
            "cloud_provider": existing.get("cloud_provider"),
            "key_vault_uri": existing.get("key_vault_uri"),
            "secrets_manager_arn": existing.get("secrets_manager_arn"),
            "secret_manager_project": existing.get("secret_manager_project"),
            "github_installation_id": existing.get("github_installation_id"),
            "ado_organization": existing.get("ado_organization"),
            "ado_project": existing.get("ado_project"),
            "updated_by": updated_by,
        }
        if field_key == "deployment_model":
            if value not in ALLOWED_DEPLOYMENT_MODELS:
                raise HTTPException(
                    status_code=422,
                    detail=f"deployment_model must be one of {list(ALLOWED_DEPLOYMENT_MODELS)}",
                )
            kwargs["deployment_model"] = value
        elif field_key == "cloud_provider":
            if value != "none" and value not in CLOUD_BINDING_FIELD:
                raise HTTPException(
                    status_code=422,
                    detail=f"cloud_provider must be one of {list(CLOUD_BINDING_FIELD)} or 'none'",
                )
            kwargs["cloud_provider"] = None if value == "none" else value
        elif field_key == "cloud_secret_binding":
            provider = kwargs["cloud_provider"]
            if not provider or provider not in CLOUD_BINDING_FIELD:
                raise HTTPException(
                    status_code=422,
                    detail="cloud_secret_binding requires cloud_provider to be answered first",
                )
            binding_field = CLOUD_BINDING_FIELD[provider]
            _validate_binding_reference(binding_field, value)
            kwargs[binding_field] = value
        elif field_key in ("github_installation_id", "ado_organization", "ado_project"):
            kwargs[field_key] = value
        else:
            return
        db.upsert_org_runtime_config(conn, org_id, **kwargs)

    def _maybe_open_profile_ratification_gates(conn, org_id: str, profile: dict, ontology) -> None:
        """A `profile_ratification` gate opens per category once that category's
        required fields are all answered (unit D6, tasks/02 Step 5) — checked after
        every answer, idempotent via `find_open_profile_ratification`. Best-effort: a
        failure here must not fail the answer ingest that triggered it."""
        from agent_core.ontology import compute_completeness

        answers = db.get_profile_answers(conn, org_id, profile["id"])
        answers_by_key = {a["field_key"]: a for a in answers}
        completeness = compute_completeness(ontology, answers)
        for cat in ontology.categories:
            cat_required = [f for f in cat.fields if f.required]
            if not cat_required:
                continue
            stats = completeness["by_category"][cat.key]
            if stats["answered"] != stats["total"]:
                continue
            if db.find_open_profile_ratification(conn, org_id, profile["id"], cat.key):
                continue
            target_versions = {
                f.key: answers_by_key[f.key]["version"]
                for f in cat_required
                if f.key in answers_by_key
            }
            if target_versions:
                db.create_profile_ratification_approval(
                    conn, org_id,
                    product_profile_id=profile["id"], category=cat.key,
                    target_versions=target_versions,
                )

    @app.post("/api/profile/answers", status_code=201)
    def api_ingest_profile_answer(
        body: ProfileAnswerIngestRequest, identity: Identity = Depends(get_identity)
    ):
        """Ingest one onboarding-interview answer (unit D6, ADR 0071 §2/§4, tasks/02) —
        the `POST /api/baseline/sections` sibling. An unknown `field_key` is rejected,
        never stored (VD1, Review Note 2). A field declaring `writes_through_to` is
        written through to its authoritative surface with that surface's own validation
        (Step 4) — the profile row only records that it was asked and answered."""
        from agent_core.ontology import UNKNOWN_ANSWER, load_ontology

        conn = db.get_connection(app.state.db_path)
        try:
            profile = db.get_product_profile(conn, identity.org_id, body.product_profile_id)
            if not profile:
                raise HTTPException(status_code=404, detail="product profile not found")
            ontology = load_ontology(version=profile["ontology_version"])
            try:
                field = ontology.field(body.field_key)
            except KeyError:
                raise HTTPException(
                    status_code=422, detail=f"unknown ontology field_key: {body.field_key!r}"
                )

            value = UNKNOWN_ANSWER if body.unknown else body.value
            row = db.upsert_profile_answer(
                conn, identity.org_id,
                id=str(uuid.uuid4()),
                product_profile_id=profile["id"],
                field_key=body.field_key,
                value=value,
                produced_by=body.produced_by,
            )

            # Write-through (Step 4): only a confirmed answer, never a bare 'auto'
            # proposal (Review Note 4 — an auto value is proposed, not silently
            # accepted), and never an "I don't know".
            if field.writes_through_to == "org_runtime_config" and body.produced_by != "auto" and not body.unknown:
                _write_through_org_runtime_config(
                    conn, identity.org_id, body.field_key, value, identity.user_id
                )

            try:
                _maybe_open_profile_ratification_gates(conn, identity.org_id, profile, ontology)
            except Exception:  # noqa: BLE001 - gate-opening is best-effort, never fatal
                logger.exception(
                    "profile_ratification gate check failed for profile %s", profile["id"]
                )
        finally:
            conn.close()
        return {"field_key": row["field_key"], "version": row["version"], "status": row["status"]}

    @app.get("/api/orgs/{org_id}/repos/{repo_id}/correspondence")
    def api_get_artifact_sections(
        org_id: str,
        repo_id: str,
        artifact_path: str,
        identity: Identity = Depends(get_identity),
    ):
        """Reverse correspondence query — the doc→code direction phase-c/02 never built
        (unit D2, spec phase-d/11): the baseline sections a file touches, each tagged
        `structural` or `llm`, from the stored edge. `[]` + `200` when the path matches
        nothing; `422` when `artifact_path` is missing. Cookie auth + org membership."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            if not db.get_repo_connection(conn, org_id, repo_id):
                raise HTTPException(status_code=404, detail="Repo connection not found")
            return db.get_artifact_sections(conn, org_id, repo_id, artifact_path)
        finally:
            conn.close()

    @app.get("/api/runs")
    def api_list_runs(
        status: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
        actor: Optional[str] = None,
        identity: Identity = Depends(get_identity),
    ):
        conn = db.get_connection(app.state.db_path)
        try:
            return db.list_runs(conn, identity.org_id, status=status, limit=limit, offset=offset, actor=actor)
        finally:
            conn.close()

    @app.get("/api/runs/{run_id}")
    def api_get_run(run_id: str, identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            run = db.get_run(conn, identity.org_id, run_id)
        finally:
            conn.close()
        if not run:
            raise HTTPException(status_code=404, detail="Run not found")
        return run

    @app.get("/api/runs/{run_id}/context")
    def api_get_run_context(run_id: str, identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            run = db.get_run(conn, identity.org_id, run_id)
            snapshot = db.get_context_snapshot(conn, run_id) if run else None
        finally:
            conn.close()
        if not run:
            raise HTTPException(status_code=404, detail="Run not found")
        if not snapshot:
            return JSONResponse({"context": None, "pipeline_stages": []})
        context = json.loads(snapshot)
        stages = derive_pipeline_stages(run.get("action", ""), context, run.get("status", ""))
        return {"context": context, "pipeline_stages": stages}

    @app.get("/api/stats")
    def api_stats(identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            return db.get_stats(conn, identity.org_id)
        finally:
            conn.close()

    # --- Sessions & digests (Phase D spec 09, task 02) --------------------

    class SessionDigestUpdateRequest(BaseModel):
        digest_markdown: str

    @app.get("/api/sessions")
    def api_list_sessions(
        repo: Optional[str] = None,
        file: Optional[str] = None,
        actor: Optional[str] = None,
        identity: Identity = Depends(get_identity),
    ):
        conn = db.get_connection(app.state.db_path)
        try:
            sessions = db.list_sessions(conn, identity.org_id, repo=repo, actor=actor)
        finally:
            conn.close()

        if file:
            from agent_core.context import docs_bridge

            repo_root = _require_session_repo_root(app)
            relevant = docs_bridge.docs_relevant_to_files(repo_root, {file}) or set()
            sessions = [
                s for s in sessions
                if f"{docs_bridge.SESSION_DIGESTS_ROOT}/{s['id']}.md" in relevant
            ]

        return sessions

    @app.get("/api/sessions/{session_id}")
    def api_get_session(session_id: str, identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            session = db.get_session(conn, identity.org_id, session_id)
            runs = db.list_session_runs(conn, session_id) if session else []
        finally:
            conn.close()
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        # Participants (spec-plan.md step 3): the opener plus every linked run's
        # attributed initiator (03-actor-chain-and-attribution's `initiated_by`).
        participants = sorted({
            p for p in ([session.get("opened_by")] + [r.get("initiated_by") for r in runs]) if p
        })
        return {**session, "runs": runs, "participants": participants}

    @app.post("/api/sessions/{session_id}/close")
    def api_close_session(session_id: str, identity: Identity = Depends(require_csrf_header)):
        repo_root = _require_session_repo_root(app)
        conn = db.get_connection(app.state.db_path)
        try:
            existing = db.get_session(conn, identity.org_id, session_id)
            if not existing:
                raise HTTPException(status_code=404, detail="Session not found")
            closed_at = _now_iso()
            db.close_session(conn, session_id, identity.org_id, closed_at)
            # Stage 1 — the exact deterministic sequence the dossier-close hook runs
            # (spec 09 task 03, step 5: one helper, not a copy-paste).
            session, sessions_with_digests = _write_session_digest_stage1(
                conn, identity.org_id, session_id, closed_at
            )
        finally:
            conn.close()

        # Re-materialize+re-index every session in the org, not just this one — matches
        # materialize_session_digests's own idempotent-replace contract and picks up any
        # newly-expired sessions (D6) in the same pass.
        _materialize_and_index_session_digests(repo_root, sessions_with_digests)
        return session

    @app.patch("/api/sessions/{session_id}/digest")
    def api_update_session_digest(
        session_id: str,
        body: SessionDigestUpdateRequest,
        identity: Identity = Depends(require_csrf_header),
    ):
        repo_root = _require_session_repo_root(app)
        conn = db.get_connection(app.state.db_path)
        try:
            existing = db.get_session(conn, identity.org_id, session_id)
            if not existing:
                raise HTTPException(status_code=404, detail="Session not found")
            session = db.review_session_digest(
                conn, session_id, identity.org_id, body.digest_markdown,
                reviewed_by=identity.email or "unknown", reviewed_at=_now_iso(),
            )
            sessions_with_digests = db.list_org_sessions_with_digests(conn, identity.org_id)
        finally:
            conn.close()

        # Re-materializing here (not just updating the DB row) is what D3's "correction"
        # actually means: the next run's retrieval must see the edited text, and
        # retrieval only ever reads the projected file (spec-plan.md Contracts — one
        # retrieval path).
        _materialize_and_index_session_digests(repo_root, sessions_with_digests)
        return session

    @app.get("/api/files/context")
    def api_file_context(path: str, identity: Identity = Depends(get_identity)):
        from agent_core.context import docs_bridge

        repo_root = _require_session_repo_root(app)
        relevant = docs_bridge.docs_relevant_to_files(repo_root, {path})
        if relevant is None:
            return {"digests": [], "docs": []}

        digest_prefix = f"{docs_bridge.SESSION_DIGESTS_ROOT}/"
        digest_doc_paths = sorted(p for p in relevant if p.startswith(digest_prefix))
        doc_paths = sorted(p for p in relevant if not p.startswith(digest_prefix))

        conn = db.get_connection(app.state.db_path)
        try:
            sessions_by_id = {
                s["id"]: s for s in db.list_org_sessions_with_digests(conn, identity.org_id)
            }
        finally:
            conn.close()

        digests = []
        for doc_path in digest_doc_paths:
            session_id = Path(doc_path).stem
            session = sessions_by_id.get(session_id)
            if not session:
                continue
            digests.append({
                "session_id": session_id,
                "title": session["title"],
                "digest_markdown": session["digest_markdown"],
                "reviewed": bool(session.get("reviewed_by")),
            })

        return {"digests": digests, "docs": doc_paths}

    # --- Agent registry (Phase D spec 02) --------------------------------

    @app.get("/api/agents")
    def api_list_agents(identity: Identity = Depends(get_identity)):
        from agent_core.agents.registry import get_agent_registry

        conn = db.get_connection(app.state.db_path)
        try:
            settings_by_name = {
                s["agent_name"]: s for s in db.list_org_agent_settings(conn, identity.org_id)
            }
            return [
                _agent_card(entry, identity.org_id, settings_by_name.get(entry["name"]))
                for entry in get_agent_registry()
            ]
        finally:
            conn.close()

    @app.get("/api/agents/{name}")
    def api_get_agent(name: str, identity: Identity = Depends(get_identity)):
        from agent_core.agents.registry import get_agent_registry

        entry = next((e for e in get_agent_registry() if e["name"] == name), None)
        if not entry:
            raise HTTPException(status_code=404, detail="Agent not found")
        conn = db.get_connection(app.state.db_path)
        try:
            setting = db.get_org_agent_setting(conn, identity.org_id, name)
            recent_runs = [
                r for r in db.list_runs(conn, identity.org_id, limit=200) if r.get("action") == name
            ][:10]
        finally:
            conn.close()
        card = _agent_card(entry, identity.org_id, setting)
        card["recent_runs"] = recent_runs
        return card

    @app.patch("/api/orgs/{org_id}/agents/{name}")
    def api_update_agent_setting(
        org_id: str,
        name: str,
        body: AgentSettingUpdateRequest,
        identity: Identity = Depends(require_csrf_header),
    ):
        from agent_core.agents.registry import get_agent_registry

        if not any(e["name"] == name for e in get_agent_registry()):
            raise HTTPException(status_code=404, detail="Agent not found")
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            return db.set_org_agent_setting(conn, org_id, name, body.enabled, identity.user_id)
        finally:
            conn.close()

    # --- Job queue (Orchestrator v1) ------------------------------------

    @app.post("/api/jobs")
    def api_create_job(job: JobCreateRequest, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            setting = db.get_org_agent_setting(conn, identity.org_id, job.action)
            if setting and not setting["enabled"]:
                raise HTTPException(status_code=403, detail=f"Agent '{job.action}' is disabled for this org")
            job_id = db.create_job(
                conn,
                identity.org_id,
                action=job.action,
                args_json=json.dumps({"argv": job.argv}),
                priority=job.priority,
                timeout_seconds=job.timeout_seconds,
                initiated_by=identity.email or "unknown",
            )
            return db.get_job(conn, identity.org_id, job_id)
        finally:
            conn.close()

    @app.get("/api/activity")
    def api_list_activity(
        repo: Optional[str] = None,
        agent: Optional[str] = None,
        actor: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
        identity: Identity = Depends(get_identity),
    ):
        """Phase D spec 05: one merged, org-scoped feed of jobs + runs with a unified
        status vocabulary — see db.list_activity's docstring for the merge/filter rules."""
        conn = db.get_connection(app.state.db_path)
        try:
            return db.list_activity(
                conn, identity.org_id, repo=repo, agent=agent, actor=actor, status=status,
                limit=limit, offset=offset,
            )
        finally:
            conn.close()

    ACTIVITY_STREAM_POLL_SECONDS = 2.5

    def _read_activity(org_id: str):
        conn = db.get_connection(app.state.db_path)
        try:
            return db.list_activity(conn, org_id, limit=200)
        finally:
            conn.close()

    @app.get("/api/activity/stream")
    async def api_activity_stream(request: Request, identity: Identity = Depends(get_identity)):
        """Phase D spec 05, task 02 step 4: SSE per D2 — one-way, org-scoped push of
        `/api/activity` row changes. No pub/sub exists anywhere in this codebase, so this
        is a poll-and-diff loop over the same `db.list_activity` query the plain GET
        route uses, not a new mechanism — matches D2's "smallest real answer." Emits only
        rows whose `unified_status` changed since the last tick (plus every row on the
        first tick), keyed by `(kind, id)` since a job and the run it produces are never
        the same row (`_ACTIVITY_CTE` already drops a job's row once it has a `run_id`).
        A dropped/blocked connection has no effect on correctness — the frontend falls
        back to polling the plain GET route, which reads the same source of truth."""

        async def event_stream():
            last_status: dict = {}
            first_tick = True
            while True:
                if await request.is_disconnected():
                    break
                # `db.get_connection` + `list_activity` are blocking (a SQLite file on
                # App Service's Azure Files mount, plus Alembic on the first call). This
                # generator runs *on the event loop*, so calling them directly froze the
                # whole server for the duration of every tick, on every open tab — the
                # dashboard's "page stuck" stalls. `to_thread` keeps the loop free.
                rows = await asyncio.to_thread(_read_activity, identity.org_id)
                changed = []
                seen_keys = set()
                for row in rows:
                    key = (row.get("kind"), row.get("id"))
                    seen_keys.add(key)
                    if first_tick or last_status.get(key) != row.get("unified_status"):
                        changed.append(row)
                    last_status[key] = row.get("unified_status")
                last_status = {k: v for k, v in last_status.items() if k in seen_keys}
                first_tick = False
                if changed:
                    yield f"data: {json.dumps(changed)}\n\n"
                else:
                    yield ": keep-alive\n\n"
                await asyncio.sleep(ACTIVITY_STREAM_POLL_SECONDS)

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    @app.get("/api/jobs")
    def api_list_jobs(status: Optional[str] = None, identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            return db.list_jobs(conn, identity.org_id, status=status)
        finally:
            conn.close()

    @app.get("/api/jobs/{job_id}")
    def api_get_job(job_id: str, identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            job = db.get_job(conn, identity.org_id, job_id)
        finally:
            conn.close()
        if not job:
            raise HTTPException(status_code=404, detail="Job not found")
        return job

    @app.post("/api/jobs/{job_id}/pause")
    def api_pause_job(job_id: str, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            if not db.pause_job(conn, identity.org_id, job_id):
                raise HTTPException(status_code=409, detail="Job is not queued (already running/paused/finished)")
            return db.get_job(conn, identity.org_id, job_id)
        finally:
            conn.close()

    @app.post("/api/jobs/{job_id}/resume")
    def api_resume_job(job_id: str, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            if not db.resume_job(conn, identity.org_id, job_id):
                raise HTTPException(status_code=409, detail="Job is not paused")
            return db.get_job(conn, identity.org_id, job_id)
        finally:
            conn.close()

    @app.post("/api/jobs/{job_id}/cancel")
    def api_cancel_job(job_id: str, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            result = db.cancel_job(conn, identity.org_id, job_id)
            if result is None:
                raise HTTPException(status_code=404, detail="Job not found")
            return db.get_job(conn, identity.org_id, job_id)
        finally:
            conn.close()

    # --- Schedules (Phase 4 spec 03: Scheduled Audit Runner) -------------

    def _enrich_schedule(conn, schedule: dict) -> dict:
        """Attach the same `next_fire_at` value `SchedulerLoop` itself acts on (Task 04:
        "next-fire time shown in the UI matches what the loop actually does" — computed
        via the same `next_fire_after_last`, not a client-side re-derivation that could
        drift), plus `last_job_status`/`last_run_id` so the SPA can link a scheduled run
        through to the existing run-detail view exactly like a manual one."""
        from agent_core.scheduler import next_fire_after_last

        view = dict(schedule)
        view["next_fire_at"] = next_fire_after_last(schedule).isoformat()
        view["last_job_status"] = None
        view["last_run_id"] = None
        if schedule["last_job_id"]:
            last_job = db.get_job(conn, schedule["tenant_id"], schedule["last_job_id"])
            if last_job:
                view["last_job_status"] = last_job["status"]
                view["last_run_id"] = last_job["run_id"]
        return view

    def _org_schedule_or_404(conn, identity: Identity, schedule_id: str) -> dict:
        """Same 404-not-403 scoping as api_get_job: `get_schedule`/`update_schedule`/
        `delete_schedule` (Task 01) aren't tenant-scoped at the query layer the way
        `get_job` is, so the route layer enforces it here rather than leaking another
        org's schedule by id."""
        schedule = db.get_schedule(conn, schedule_id)
        if not schedule or schedule["tenant_id"] != identity.org_id:
            raise HTTPException(status_code=404, detail="Schedule not found")
        return schedule

    @app.post("/api/schedules", status_code=201)
    def api_create_schedule(schedule: ScheduleCreateRequest, identity: Identity = Depends(require_csrf_header)):
        if not croniter.is_valid(schedule.cron):
            raise HTTPException(status_code=400, detail=f"Invalid cron expression: {schedule.cron!r}")
        conn = db.get_connection(app.state.db_path)
        try:
            schedule_id = db.create_schedule(
                conn,
                schedule.name,
                schedule.cron,
                schedule.action,
                json.dumps({"argv": schedule.argv}),
                tenant_id=identity.org_id,
                overlap_policy=schedule.overlap_policy,
                timeout_seconds=schedule.timeout_seconds,
            )
            if not schedule.enabled:
                db.update_schedule(conn, schedule_id, enabled=False)
            return _enrich_schedule(conn, db.get_schedule(conn, schedule_id))
        finally:
            conn.close()

    @app.get("/api/schedules")
    def api_list_schedules(enabled: Optional[bool] = None, identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            return [_enrich_schedule(conn, s) for s in db.list_schedules(conn, tenant_id=identity.org_id, enabled=enabled)]
        finally:
            conn.close()

    @app.get("/api/schedules/{schedule_id}")
    def api_get_schedule(schedule_id: str, identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            return _enrich_schedule(conn, _org_schedule_or_404(conn, identity, schedule_id))
        finally:
            conn.close()

    @app.patch("/api/schedules/{schedule_id}")
    def api_update_schedule(
        schedule_id: str, body: ScheduleUpdateRequest, identity: Identity = Depends(require_csrf_header)
    ):
        conn = db.get_connection(app.state.db_path)
        try:
            _org_schedule_or_404(conn, identity, schedule_id)
            fields = body.model_dump(exclude_unset=True)
            if "cron" in fields and not croniter.is_valid(fields["cron"]):
                raise HTTPException(status_code=400, detail=f"Invalid cron expression: {fields['cron']!r}")
            if "argv" in fields:
                fields["args_json"] = json.dumps({"argv": fields.pop("argv")})
            if fields:
                db.update_schedule(conn, schedule_id, **fields)
            return _enrich_schedule(conn, db.get_schedule(conn, schedule_id))
        finally:
            conn.close()

    @app.delete("/api/schedules/{schedule_id}", status_code=204)
    def api_delete_schedule(schedule_id: str, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            _org_schedule_or_404(conn, identity, schedule_id)
            db.delete_schedule(conn, schedule_id)
        finally:
            conn.close()
        return None

    @app.post("/api/schedules/{schedule_id}/run-now", status_code=202)
    def api_run_schedule_now(schedule_id: str, identity: Identity = Depends(require_csrf_header)):
        from agent_core.orchestrator import enqueue_job

        conn = db.get_connection(app.state.db_path)
        try:
            schedule = _org_schedule_or_404(conn, identity, schedule_id)
            args = json.loads(schedule["args_json"])
            job_id = enqueue_job(
                schedule["action"],
                args.get("argv", []),
                identity.org_id,
                timeout_seconds=schedule["timeout_seconds"],
                db_path=app.state.db_path,
            )
            return {"job_id": job_id}
        finally:
            conn.close()

    @app.get("/api/approvals")
    def api_list_approvals(
        status: Optional[str] = None,
        assigned_to: Optional[str] = None,
        stale: Optional[bool] = None,
        identity: Identity = Depends(get_identity),
    ):
        # phase-b/14 / VD3: only the literal "me" is honored, resolved against the
        # caller's own id. Any other value is ignored (falls back to unfiltered),
        # matching this route's existing permissive query-param style — no 422 branch.
        # `stale=true` (unit D3, VD5) surfaces the flagged resolved ratifications — the
        # persona's record that a section moved under a sign-off they gave.
        me = identity.user_id if assigned_to == "me" else None
        conn = db.get_connection(app.state.db_path)
        try:
            return [
                {**row, "age_days": _age_days(row["created_at"])}
                for row in db.list_approvals(
                    conn, identity.org_id, status=status, assigned_to=me, stale=stale
                )
            ]
        finally:
            conn.close()

    @app.get("/api/approvals/{approval_id}")
    def api_get_approval(approval_id: str, identity: Identity = Depends(get_identity)):
        """One approval, org-scoped. Used by `agent-cli infra-verify` to pull a
        `cloud_change` proposal's payload (unit R7 tasks/02)."""
        conn = db.get_connection(app.state.db_path)
        try:
            row = db.get_approval(conn, identity.org_id, approval_id)
            if not row:
                raise HTTPException(status_code=404, detail="Approval not found")
            return {**row, "age_days": _age_days(row["created_at"])}
        finally:
            conn.close()

    @app.get("/api/approvals/{approval_id}/delta")
    def api_approval_delta(approval_id: str, identity: Identity = Depends(get_identity)):
        """The staleness delta for a `section_ratification` approval (unit D3, VD2): a
        prose diff of the signed snapshot against the section's current text, plus the
        section's current correspondence artifacts (unit D2). Works for a stale resolved
        row (its own snapshot) or a superseding pending gate (its superseded row's
        snapshot). `404` for any other approval type or when no snapshot can be resolved.
        A **delta**, not a dump — never returns the full current text (product-vision §6.1)."""
        conn = db.get_connection(app.state.db_path)
        try:
            approval = db.get_approval(conn, identity.org_id, approval_id)
            if not approval or approval["type"] != SECTION_RATIFICATION_GATE:
                raise HTTPException(status_code=404, detail="no delta for this approval")
            payload = json.loads(approval["patch_data"] or "{}")
            section = db.get_baseline_section_by_id(
                conn, identity.org_id, payload.get("baseline_section_id")
            )
            if not section:
                raise HTTPException(status_code=404, detail="baseline section not found")

            snap_text = approval.get("section_text_snapshot")
            snap_version = approval.get("section_snapshot_version")
            if snap_text is None and payload.get("supersedes"):
                superseded = db.get_approval(conn, identity.org_id, payload["supersedes"])
                if superseded:
                    snap_text = superseded.get("section_text_snapshot")
                    snap_version = superseded.get("section_snapshot_version")
            if snap_text is None:
                raise HTTPException(status_code=404, detail="no signed snapshot for this ratification")

            current_text = section["text"]
            current_version = section["version"]
            prose_diff = "".join(
                difflib.unified_diff(
                    snap_text.splitlines(keepends=True),
                    current_text.splitlines(keepends=True),
                    fromfile=f"signed v{snap_version}",
                    tofile=f"current v{current_version}",
                )
            )
            current_artifacts = db.get_section_artifacts(
                conn,
                identity.org_id,
                section["repo_connection_id"],
                section["arc42_section"],
            )
            return {
                "signed_version": snap_version,
                "current_version": current_version,
                "prose_diff": prose_diff,
                "current_artifacts": current_artifacts,
            }
        finally:
            conn.close()

    @app.post("/api/approvals/{approval_id}/approve")
    def api_approve(approval_id: str, identity: Identity = Depends(require_csrf_header)):
        conn = db.get_connection(app.state.db_path)
        try:
            try:
                result = approve_approval(
                    conn, identity.org_id, approval_id, identity.email or "unknown", identity
                )
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except DossierGateForbidden as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            except ValueError as exc:
                raise HTTPException(status_code=409, detail=str(exc))
            except RuntimeError as exc:
                raise HTTPException(status_code=502, detail=str(exc))
            # Spec 09 task 03 (D7 / ADR 0049): if this approval was the closing go/no-go
            # that closed a dossier, close its bound session and write the Stage-1 digest.
            # A side effect of the gate — never allowed to fail the approval.
            dossier = (
                db.get_dossier_by_run_id(conn, identity.org_id, result["run_id"])
                if result.get("run_id") else None
            )
            if dossier and dossier["status"] == "closed":
                _close_bound_session_for_dossier(
                    conn, app, identity.org_id, dossier, identity.email or "unknown"
                )
            return result
        finally:
            conn.close()

    @app.post("/api/approvals/{approval_id}/reject")
    def api_reject(
        approval_id: str,
        reason: str = Form(...),
        identity: Identity = Depends(get_identity),
        csrf_token: Optional[str] = Form(None),
    ):
        _check_csrf(identity, csrf_token)
        conn = db.get_connection(app.state.db_path)
        try:
            try:
                return reject_approval(
                    conn, identity.org_id, approval_id, reason, identity.email or "unknown", identity
                )
            except LookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc))
            except DossierGateForbidden as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc))
            except RuntimeError as exc:
                raise HTTPException(status_code=502, detail=str(exc))
        finally:
            conn.close()

    # --- Recommendations (unit S4, ADR 0037 / ADR 0062) ------------------
    # Advice on a pending decision, from anyone in the org. A recommendation is input,
    # never a signature: it lives in its own `recommendations` table, and no
    # gate-resolution path reads it — attaching one can never move a decision off
    # `pending`.

    @app.get("/api/approvals/{approval_id}/recommendations")
    def api_list_recommendations(approval_id: str, identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            approval = db.get_approval(conn, identity.org_id, approval_id)
            if not approval:
                raise HTTPException(status_code=404, detail="Approval not found")
            return db.list_recommendations(conn, approval_id)
        finally:
            conn.close()

    @app.post("/api/approvals/{approval_id}/recommendations")
    def api_create_recommendation(
        approval_id: str,
        body: RecommendationCreateRequest,
        identity: Identity = Depends(require_csrf_header),
    ):
        """Any org member attaches a recommendation to a *pending* decision (ADR 0037:
        "anyone may recommend; one person decides"). `409` if the decision is already
        resolved — advice on a closed call has no effect and only confuses the record."""
        text = body.body.strip()
        if not text:
            raise HTTPException(status_code=422, detail="A recommendation body is required")
        conn = db.get_connection(app.state.db_path)
        try:
            approval = db.get_approval(conn, identity.org_id, approval_id)
            if not approval:
                raise HTTPException(status_code=404, detail="Approval not found")
            if approval["status"] != "pending":
                raise HTTPException(
                    status_code=409,
                    detail=f"Approval {approval_id} is not pending (status={approval['status']})",
                )
            rec_id = db.create_recommendation(
                conn,
                approval_id,
                identity.org_id,
                identity.user_id or "unknown",
                identity.email,
                text,
            )
            return {
                "id": rec_id,
                "approval_id": approval_id,
                "author_user_id": identity.user_id or "unknown",
                "author_email": identity.email,
                "body": text,
            }
        finally:
            conn.close()

    # --- Queue urgency (unit S5, ADR 0035 amendment) ---------------------
    # A stakeholder other than the item's assignee marks a pending decision urgent, with a
    # written reason. Not a self-declared priority field: the assignee raising their own
    # item is 403; a missing reason is 400. Deterministic, no LLM (ADR 0006).

    @app.post("/api/approvals/{approval_id}/urgency")
    def api_raise_urgency(
        approval_id: str,
        body: UrgencyRaiseRequest,
        identity: Identity = Depends(require_csrf_header),
    ):
        reason = body.reason.strip()
        if not reason:
            raise HTTPException(status_code=400, detail="A reason is required to raise urgency")
        conn = db.get_connection(app.state.db_path)
        try:
            approval = db.get_approval(conn, identity.org_id, approval_id)
            if not approval:
                raise HTTPException(status_code=404, detail="Approval not found")
            if approval["status"] != "pending":
                raise HTTPException(
                    status_code=409,
                    detail=f"Approval {approval_id} is not pending (status={approval['status']})",
                )
            if identity.user_id and identity.user_id == approval.get("assigned_to"):
                raise HTTPException(
                    status_code=403,
                    detail="Urgency is raised by another stakeholder, not the item's assignee",
                )
            db.set_approval_urgency(conn, approval_id, identity.user_id or "unknown", reason)
            return {
                "approval_id": approval_id,
                "urgency_raised_by": identity.user_id or "unknown",
                "urgency_reason": reason,
            }
        finally:
            conn.close()

    # --- Feature Dossiers (Phase D spec 06 task 02, D5/ADR 0022) ----------

    @app.post("/api/orgs/{org_id}/repos/{repo_id}/dossiers")
    def api_open_dossier(
        org_id: str, repo_id: str, body: DossierOpenRequest, identity: Identity = Depends(require_csrf_header)
    ):
        """Opens a dossier and enqueues the Product Understanding / Change Impact /
        Incident Learning sequencing job (`agent-cli open-dossier`) against an ephemeral
        clone — the same no-durable-copy model task 01's onboarding job uses (D1/D2).
        Feature Build's own entry point is never re-invoked here (Before-you-start #6):
        section 10's evidence is looked up from an existing `runs` row for the same PR."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_membership(conn, identity, org_id)
            repo = db.get_repo_connection(conn, org_id, repo_id)
            if not repo:
                raise HTTPException(status_code=404, detail="Repo connection not found")
            dossier_id = str(uuid.uuid4())
            db.create_dossier(conn, dossier_id, org_id, repo_id, body.pr_url)
            # A session binds 1:1 to this dossier (spec 09 task 03, D7 / ADR 0049):
            # opened here, closed on the dossier's go/no-go gate. No standalone "start
            # session" surface exists (the rejected alternative in ADR 0049).
            db.open_session(
                conn,
                session_id=str(uuid.uuid4()),
                org_id=org_id,
                repo=repo["remote_url"] or repo_id,
                title=body.pr_url or f"Dossier {dossier_id[:8]}",
                opened_by=identity.email or identity.user_id,
                opened_at=_now_iso(),
                dossier_id=dossier_id,
            )
            argv = [
                "--repo-url", repo["remote_url"],
                "--scan-root", "src",
                "--org-id", org_id,
                "--dossier-id", dossier_id,
            ]
            if body.pr_url:
                argv += ["--pr-url", body.pr_url]
            job_id = db.create_job(
                conn, org_id, action="open-dossier", args_json=json.dumps({"argv": argv}),
                initiated_by=identity.email or "unknown",
            )
            dossier = db.get_dossier(conn, org_id, dossier_id)
            dossier["job_id"] = job_id
            return dossier
        finally:
            conn.close()

    @app.get("/api/dossiers/{dossier_id}")
    def api_get_dossier(dossier_id: str, identity: Identity = Depends(get_identity)):
        conn = db.get_connection(app.state.db_path)
        try:
            dossier = db.get_dossier(conn, identity.org_id, dossier_id)
            if not dossier:
                raise HTTPException(status_code=404, detail="Dossier not found")
            gate_approvals = []
            if dossier["primary_run_id"]:
                gate_approvals = [
                    a for a in db.list_approvals(conn, identity.org_id) if a["run_id"] == dossier["primary_run_id"]
                ]
            return {
                **dossier,
                "sections": json.loads(dossier["sections_json"]),
                "claims": json.loads(dossier["claims_json"]),
                "approvals": gate_approvals,
                # unit S4 (ADR 0037 / ADR 0062): recommendations attached to each gate,
                # keyed by approval id. Advice, never a signature — rendered distinctly
                # from a sign-off and ignored by every gate-resolution path.
                "recommendations": {
                    a["id"]: db.list_recommendations(conn, a["id"]) for a in gate_approvals
                },
                # unit S6 (ADR 0053 §2): the standing auto delegations for this dossier.
                # Member-open, same as `claims` (Review Note 10) — a non-admin sees the
                # state read-only; only an admin can mutate it via the routes below.
                "auto_delegations": {
                    d["persona"]: {
                        "enabled_by": d["enabled_by"],
                        "enabled_at": d["enabled_at"],
                        "model_ref": d["model_ref"],
                    }
                    for d in db.list_persona_delegations(conn, dossier_id)
                },
            }
        finally:
            conn.close()

    @app.post("/api/dossiers/{dossier_id}/assignments")
    def api_assign_dossier_persona(
        dossier_id: str, body: AssignPersonaRequest, identity: Identity = Depends(require_csrf_header)
    ):
        """phase-b/15 unit S3 / ADR 0037 / ADR 0050 §1: an org admin assigns a persona
        slot on a dossier to one of the org's members — per feature, from the roster, not
        a standing role. Replaces ADR 0022's self-service claim. Reassigning an
        already-assigned persona is a legitimate admin act, not a conflict — it overwrites
        and re-backfills the persona's pending approvals (Review Notes 4–5). Resolved
        approvals keep their historical assignee (`set_pending_approvals_assignee` filters
        `status = 'pending'`)."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, identity.org_id)
            if body.persona not in DOSSIER_PERSONAS:
                raise HTTPException(status_code=422, detail=f"Unknown persona '{body.persona}'")
            dossier = db.get_dossier(conn, identity.org_id, dossier_id)
            if not dossier:
                raise HTTPException(status_code=404, detail="Dossier not found")
            members = {m["user_id"] for m in db.list_org_members(conn, identity.org_id)}
            if body.user_id not in members:
                raise HTTPException(status_code=422, detail="user_id is not a member of this org")
            claims = json.loads(dossier["claims_json"] or "{}")
            claims[body.persona] = body.user_id
            db.update_dossier_claims(conn, identity.org_id, dossier_id, claims)
            if dossier["primary_run_id"]:
                db.set_pending_approvals_assignee(
                    conn, identity.org_id, dossier["primary_run_id"], body.persona, body.user_id
                )
            return {"dossier_id": dossier_id, "persona": body.persona, "assigned_to": body.user_id}
        finally:
            conn.close()

    @app.post("/api/dossiers/{dossier_id}/auto-delegations")
    def api_enable_auto_delegation(
        dossier_id: str, body: AutoDelegationRequest, identity: Identity = Depends(require_csrf_header)
    ):
        """unit S6 / ADR 0038 tier 3 / ADR 0053 §2: an org admin turns a persona slot to
        *auto* for this feature — a standing delegation, recorded, revocable, attributed
        to the admin. No precondition (ADR 0053 §6). Covers the three approvals-backed
        gates only; `tech_lead` / `domain_expert` are 422 (ADR 0053 §3). Re-enabling an
        already-auto persona overwrites `enabled_by` / `enabled_at` / `model_ref` (200).

        On enable, any covered gate for that persona that is already pending is picked up
        now — one `auto-persona-decision` job each (trigger 1)."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, identity.org_id)
            if body.persona not in COVERED_AUTO_PERSONAS:
                raise HTTPException(
                    status_code=422,
                    detail=f"Auto is not available for persona '{body.persona}' in this unit",
                )
            dossier = db.get_dossier(conn, identity.org_id, dossier_id)
            if not dossier:
                raise HTTPException(status_code=404, detail="Dossier not found")
            now = _now_iso()
            db.set_persona_delegation(
                conn, dossier_id, body.persona,
                enabled_by=identity.user_id, enabled_at=now, model_ref=body.model_ref,
            )
            if dossier["primary_run_id"]:
                for a in db.list_approvals(conn, identity.org_id):
                    if (
                        a["run_id"] == dossier["primary_run_id"]
                        and a["type"] in DOSSIER_GATE_TYPES
                        and a["persona"] == body.persona
                        and a["status"] == "pending"
                    ):
                        _enqueue_auto_persona_decision(
                            conn, identity.org_id, dossier_id, body.persona, a["id"],
                            initiated_by=identity.email or "auto-delegation",
                        )
            return {
                "dossier_id": dossier_id, "persona": body.persona,
                "enabled_by": identity.user_id, "enabled_at": now, "model_ref": body.model_ref,
            }
        finally:
            conn.close()

    @app.delete("/api/dossiers/{dossier_id}/auto-delegations/{persona}")
    def api_disable_auto_delegation(
        dossier_id: str, persona: str, identity: Identity = Depends(require_csrf_header)
    ):
        """Remove the standing auto delegation (unit S6, ADR 0053 §5–6). Admin-only. Does
        **not** touch any already-resolved approval — a past auto decision keeps its
        `patch_data` payload and stands."""
        conn = db.get_connection(app.state.db_path)
        try:
            _require_org_admin(conn, identity, identity.org_id)
            dossier = db.get_dossier(conn, identity.org_id, dossier_id)
            if not dossier:
                raise HTTPException(status_code=404, detail="Dossier not found")
            if not db.delete_persona_delegation(conn, dossier_id, persona):
                raise HTTPException(status_code=404, detail="No auto delegation for that persona")
            return {"dossier_id": dossier_id, "persona": persona, "disabled": True}
        finally:
            conn.close()

    @app.post("/api/dossiers/{dossier_id}/sections/{section}/ratify")
    def api_ratify_dossier_section(dossier_id: str, section: str, identity: Identity = Depends(require_csrf_header)):
        """Sections 11 (Tech Lead) and 12 (Domain Expert) are ratified as a plain status
        flip, not a blocking `approvals` row (D5's ratification-without-a-gate for
        lower-stakes sections) — still persona-claim-gated (ADR 0022), same as the three
        `approvals`-backed gates."""
        if section not in DOSSIER_RATIFIABLE_SECTIONS:
            raise HTTPException(status_code=422, detail=f"Section '{section}' has no direct ratify action")
        conn = db.get_connection(app.state.db_path)
        try:
            dossier = db.get_dossier(conn, identity.org_id, dossier_id)
            if not dossier:
                raise HTTPException(status_code=404, detail="Dossier not found")
            try:
                _require_assigned_or_substitute(conn, dossier, DOSSIER_SECTION_PERSONA[section], identity)
            except DossierGateForbidden as exc:
                raise HTTPException(status_code=403, detail=str(exc))
            sections = json.loads(dossier["sections_json"])
            sections[section] = "ratified"
            db.update_dossier_sections(conn, identity.org_id, dossier_id, sections)
            _maybe_open_closing_gate(conn, identity.org_id, dossier_id)
            return db.get_dossier(conn, identity.org_id, dossier_id)
        finally:
            conn.close()

    # --- Web UI ----------------------------------------------------------
    # The server-rendered Jinja2 pages (phase-b/06) are retired (phase-d/04 D1,
    # ADR 0021) — the SPA mounted below is the only web UI. `/` redirects there.

    @app.get("/")
    def root_redirect():
        return RedirectResponse(url="/app")

    @app.get("/healthz")
    def healthz():
        # No auth/DB dependency — this is the deploy platform's health probe target;
        # "/" 302s and 404s if the SPA isn't built, which a probe can't use.
        return {"status": "ok"}

    # --- React/Vite SPA (Phase B v1.5) ----------------------------------
    # Mounted at /app, not at "/" — see the `basename="/app"` BrowserRouter contract in
    # frontend/src/App.tsx and vite.config.ts's `base` option (phase-d/04 D1 kept the
    # mount point unchanged when it retired the Jinja2 UI, to avoid also moving the
    # asset-path contract in the same pass). Serves the built static bundle only if
    # `npm run build` has been run (agent_monitoring/frontend/dist exists) — absent in a
    # fresh checkout, so this mount is skipped rather than erroring. See
    # agent_monitoring/frontend/README.md for the dev-mode (Vite dev server + this API's
    # CORS) vs. build-and-mount workflow.
    if SPA_DIST_DIR.is_dir():
        from fastapi.responses import HTMLResponse
        from fastapi.staticfiles import StaticFiles

        # Hashed assets (JS/CSS) get their own mount, served as real static files.
        # Vite content-hashes every filename here (index-BivPMQIn.js), so a given URL's
        # bytes can never change — the file is replaced, not edited. Without an explicit
        # Cache-Control the browser only got an ETag, so every reload still paid a
        # revalidation round trip for each asset. `immutable` removes even that.
        class _ImmutableAssets(StaticFiles):
            def file_response(self, *args, **kwargs):
                resp = super().file_response(*args, **kwargs)
                resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
                return resp

        assets_dir = SPA_DIST_DIR / "assets"
        if assets_dir.is_dir():
            app.mount("/app/assets", _ImmutableAssets(directory=str(assets_dir)), name="spa-assets")

        # Everything else under /app/* (including deep client-side routes like
        # /app/runs/<id> on a hard refresh) serves the same index.html and lets
        # react-router-dom's client-side routing take over — StaticFiles(html=True)'s
        # index-serving only covers the mount root, not arbitrary sub-paths, so a plain
        # mount alone would 404 on refresh of any route but "/app/".
        index_html = (SPA_DIST_DIR / "index.html").read_text(encoding="utf-8")

        @app.get("/app")
        @app.get("/app/{full_path:path}")
        def spa_fallback(full_path: str = ""):
            # The one file that must NOT be cached: it names the current hashed bundle,
            # so a cached copy would pin the browser to a bundle a deploy has deleted.
            return HTMLResponse(index_html, headers={"Cache-Control": "no-cache"})

    return app


def _now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()
