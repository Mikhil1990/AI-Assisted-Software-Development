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
from typing import Any, Dict, List, Literal, Optional, Tuple

import asyncio

from croniter import croniter
from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse
from pydantic import BaseModel, Field

from agent_core.integrations.email import email_client_from_env
from agent_monitoring import auth, db, packet_types, personas, request_heading, telemetry
from agent_monitoring.build_record import BuildRecord
from agent_monitoring.answer_lines import (  # noqa: F401 - re-exported, callers import it from here
    AI_DECIDES_ANSWER, _answer_line, _append_answer_lines, dossier_learning_block,
)
from agent_monitoring.staleness import recompute_section_staleness, reliability_digest_patch_data
from agent_monitoring.auth import AuthConfig, Identity

logger = logging.getLogger(__name__)

PIPELINE_STAGES = ["product_understanding", "incident_learning", "change_impact", "code_correction"]

# Placeholder starter file for the "start from a template" onboarding action (unit D9,
# ADR 0096 §2) — not LLM-generated (that's `agent_core/repo_profile_deriver.py`'s
# onboarding drafting pass, a separate, slower, network-dependent path this synchronous
# UI action deliberately doesn't call). A blank scaffold the org fills in by hand,
# carrying the same six headings the drafting pass produces so the two never diverge in
# shape — Header is a single generated-style line here, not a real one, since a
# statically-served template has no connection/date/SHA to fill in.
STARTER_REPO_PROFILE_TEMPLATE = """# Header

This file is the authoritative execution contract for this repository, maintained in
VyomGrid and refreshed on every run. Other AGENTS.md / CLAUDE.md files in this tree are
still valid local knowledge and should be read; where one contradicts this file, this
file wins, and the contradiction should be reported so the repository's own file can be
corrected.

# Commands

- Build: not known — please fill this in
- Test: not known — please fill this in

# Before those work

Name services to start, environment variables, fixtures or containers a session needs
running before the commands above will succeed.

# Only true here

Name local conventions an automated index cannot rank on its own — deprecated code
paths, dead trees, which of several similar entry points is actually live.

# Do not touch

Name generated directories, vendored trees, or files under a contract you do not
control.

# Verify

Name the one command whose exit code means "done" in this repository.
"""


class JobCreateRequest(BaseModel):
    """POST /api/jobs body — `argv` is the exact CLI args that would follow `agent-cli
    <action>` from a terminal (see agent_core/orchestrator.py::enqueue_job's docstring
    for why: passed through verbatim rather than re-derived from a second flag-mapping
    layer that would drift from agent_core/cli/'s actual argparse definitions). No
    `tenant_id`/`org_id` field: the org is the caller's authenticated org and nothing
    else (spec-plan.md § Review Notes #1) — allowing the client to name one here would
    reopen the exact hole this task closes on the query-param routes."""

    action: str
    argv: List[str] = Field(default_factory=list)
    priority: int = 0
    timeout_seconds: int = 1800


# The only actions `POST /api/jobs` may queue: the webhook catcher's three
# (`_webhook_queue.enqueue_webhook_job`). Every other enqueue is in-process
# `db.create_job` and never reaches this route; without the allowlist any org
# member's PAT could run any `agent-cli` subcommand on the shared host.
ALLOWED_HTTP_JOB_ACTIONS = frozenset({"impact-pr", "reindex-push", "plan"})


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


class OrgUpdateRequest(BaseModel):
    name: str


class OrgSwitchRequest(BaseModel):
    org_id: str


class InviteCreateRequest(BaseModel):
    email: str


class FounderInviteCreateRequest(BaseModel):
    """POST /api/founder-invites body (unit P8, ADR 0091 VD1). The product owner
    supplies only the target email at mint time — the new admin names their own
    org/team when they land on the consume flow (VD4)."""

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
    # G6 Layer 2 — "where does your code live?", plain-language on the connect form
    # (ADR 0045). `None` keeps the column's `'src'` default; not validated here. Honest
    # per-connection metadata, carried through to the enqueued job argv and the local
    # command — `build_map` does not currently filter by it (see the correction note in
    # migration `0052`), so it does not change what gets indexed.
    scan_root: Optional[str] = None


class RepoScanRootUpdateRequest(BaseModel):
    """POST `.../onboard` and `.../reindex` body (G6 Layer 2, optional) — lets the
    checklist correct the stored scan root. Persisted before the job is enqueued so the
    stored value (not just this one run's argv) is fixed for next time too."""

    scan_root: Optional[str] = None


class OnboardingStateIngestRequest(BaseModel):
    """`POST /api/orgs/{id}/repos/{repo_id}/onboarding-state` body — the whole
    `onboarding_state` blob, same `{"status", "steps": {...}}` shape `cli.py::persist`
    builds; passed through verbatim."""

    onboarding_state: dict


class RepoProfileActionRequest(BaseModel):
    """POST /api/orgs/{org_id}/repos/{repo_id}/repo-profile body — the "start from a
    template, or skip" choice (unit D9, ADR 0096 §1 — `product-rules` renamed alongside
    the column). `action="template"` seeds a starter body (materialized into the working
    tree at `.sdlc-agent/AGENTS.md` on the next onboarding/reindex run, never committed);
    `action="skip"` just records the explicit acknowledgment. Neither ever blocks
    onboarding (spec-plan.md Contracts: "degrade, don't block"). The customer's own free
    edit is a separate contract (`tasks/04`)."""

    action: str


class RepoProfileUpdateRequest(BaseModel):
    """PUT `/api/orgs/{org_id}/repos/{repo_id}/repo-profile` body (unit D9, ADR 0096 §4/§5,
    `tasks/04`) — the customer's free edit. `version` is the content-hash version the
    editor loaded (`None` for a profile that has never been edited through this route —
    a fresh template/skip/drafted body); the route refuses with `409` when it no longer
    matches what is currently stored, **including** when both sides are `None` but a
    concurrent editor's write landed in between (compared by strict equality, never
    treated as "no expectation" — that gap would let two editors both starting from an
    unedited profile silently clobber each other)."""

    body: str
    version: Optional[str] = None


# unit D15 (ADR 0104 §2, VD4, spec phase-d/23 `tasks/02`): the closed work-kind
# vocabulary. Frozen-dispatch style, matching `packet_types.get_packet_type_spec`'s
# shape — a lookup that raises naming the legal values, never a silent pass-through.
# **A vocabulary, and nothing else** (Review Note 1): no dict here maps a kind to a
# persona, a gate or a stage. `other` is a first-class, working value (Review Note 4) —
# it contributes no seed to `compute_required_personas` (`tasks/03`), never a 422.
WORK_KINDS = (
    "feature",
    "enhancement",
    "bug",
    "incident",
    "security",
    "tech_debt",
    "hotfix",
    "compliance",
    "other",
)


class DossierOpenRequest(BaseModel):
    """POST /api/orgs/{org_id}/dossiers body (phase-d/06 task 02, D5).
    `pr_url` is optional — a dossier can open against the repo as a whole before any PR
    exists (Before-you-start #7); sections 11/10 stay a real "waiting for a PR" partial
    state rather than erroring.

    **Unit D15 (ADR 0104 §1/§2, VD11, spec phase-d/23 `tasks/02`):** `request_text` and
    `work_kind` are the work request itself and are now **required** — a bug report, an
    incident write-up or a compliance change is not a pull request, and `pr_url` staying
    optional is what makes it representable. `work_kind` is validated against
    `WORK_KINDS` in the route (`api_open_dossier`), the same convention
    `PRODUCT_BLOCK_KINDS` already uses, not a pydantic validator. `requested_by` is never
    a body field — it comes from the acting `Identity`, the same way `resolved_by` never
    comes from a request body."""

    pr_url: Optional[str] = None
    request_text: str
    work_kind: str


class AssignPersonaRequest(BaseModel):
    """POST /api/dossiers/{id}/assignments body (phase-b/15 unit S3, ADR 0050 §1). An
    admin assigns a persona slot on a dossier to an org member — replaces ADR 0022's
    self-service claim."""

    persona: str
    user_id: str


class SectionSendBackRequest(BaseModel):
    reason: str


class CloseDossierRequest(BaseModel):
    """`owed_evidence` is the owed list the close dialog showed (point-in-time, ADR 0188 §3);
    `acknowledged_missing_evidence` is the admin's tick. Recorded, never a block."""

    reason: str
    acknowledged_missing_evidence: bool = False
    owed_evidence: List[str] = []


class Level1DecisionRequest(BaseModel):
    """POST /api/dossiers/{id}/level-1 body (unit D8, ADR 0094 §2). **Empty is legal**
    (spec phase-b/54, ADR 0182 §1): the join's feature description is always the dossier's
    own stored `request_text`, server-derived. `feature_description` is accepted for older
    callers and ignored. The gate it opens is **always** created — there is no field here
    that makes it self-answer."""

    feature_description: Optional[str] = None


class ApproveRequest(BaseModel):
    """Optional POST /api/approvals/{id}/approve body. `ratified_personas`/`work_kind` are
    only meaningful on a `level_1_decision` gate: `ratified_personas` is the signer's
    edited required-persona set (unit D10, ADR 0100 §3) — omit it and the computed set
    stands. `work_kind` is the signer's corrected kind label (unit D15, ADR 0104 §5, spec
    phase-d/23 `tasks/03`) — omit it and the requester's own kind stands. A correction
    never re-runs `compute_required_personas` (ADR 0015); it edits the ratified answer
    directly, the same as an edited persona set already does.

    `answers` is only meaningful on a `planning_question` gate (unit D16, ADR 0108 §3,
    VD5) — the reviewer's answer text, one per question on that approval's `patch_data`,
    in the same order. `approve` on a `planning_question` with none is a **422**, never a
    silent success (Review Note 4).

    `ratified_stages` (unit U33, ADR 0217 §2, spec phase-b/76 VD5) is also only meaningful
    on a `level_1_decision` gate — the PM's edited `stage_path` set. ADR 0269 §2: any
    `REQUEST_STAGES` key is kept (a stage the AI dropped may be added back), others are
    ignored, Intake/Triage/Release readiness are always added, and the result is re-sorted
    to `REQUEST_STAGES`'s own key order. Omit it and the computed `stage_path.proposed` stands."""

    ratified_personas: Optional[List[str]] = None
    ratified_repos: Optional[List[str]] = None
    ratified_stages: Optional[List[str]] = None
    work_kind: Optional[str] = None
    answers: Optional[List[str]] = None
    # unit U28 (ADR 0214 §1/§3, spec phase-b/73 VD10/VD11): keyed by `artifact_refs[].kind`
    # — the version the card displayed at the moment of approving. Omit it and the
    # gate-open pointer's own version stands in (a client that has not been updated to
    # send this still gets the same-shape refusal, per the ref's own frozen record).
    artifact_versions_shown: Optional[Dict[str, Any]] = None


class DecisionRequest(BaseModel):
    """POST /api/approvals/{id}/decision body (unit D12, ADR 0102 §1). `decision` is one
    of the six verbs in `LEGAL_DECISIONS`; an unrecognised value is a `400` naming all six.
    `reason` is required for `reject`, `kill` and `recycle` (validated in
    `resolve_approval_decision`, not here — one shared check, not a per-verb one).
    `conditions` is only meaningful for `approve_with_conditions`; `packet_id` names the
    packet those conditions should also be copied onto, when there is one.

    `answers` (unit D16, ADR 0108 §3, VD5) is only meaningful for `approve` /
    `approve_with_conditions` on a `planning_question` gate — same shape as
    `ApproveRequest.answers`. `recycle` on a `planning_question` is refused outright
    (VD11) regardless of what else is on this body."""

    decision: str
    reason: Optional[str] = None
    conditions: Optional[List[str]] = None
    packet_id: Optional[str] = None
    ratified_personas: Optional[List[str]] = None
    ratified_repos: Optional[List[str]] = None
    ratified_stages: Optional[List[str]] = None
    answers: Optional[List[str]] = None


class PrUrlRequest(BaseModel):
    """PUT /api/dossiers/{id}/pr-url body — one pull request link a person adds, changes
    (`replace`, `old_url` → `pr_url`) or removes (ADR 0229 §1)."""

    pr_url: str
    action: Literal["add", "remove", "replace"] = "add"
    old_url: Optional[str] = None


class PrReviewAgainRequest(BaseModel):
    """POST /api/dossiers/{id}/pr-reviews body — the PR link to review again (ADR 0230 §5)."""

    pr_url: str


class FeatureScoreEditRequest(BaseModel):
    """PATCH /api/dossiers/{id}/feature-score body (unit D12 tasks/04, ADR 0102 §4). Every
    field is optional — only the ones given are recorded with `*_source='human'`
    (`agent_monitoring.feature_score.edit_feature_score`); the rest carry forward from
    the latest version unchanged. Reach is the only field with no derived value ever, so
    it is the one a caller must supply before `rice` renders at all."""

    reach: Optional[int] = None
    impact: Optional[int] = None
    confidence: Optional[int] = None
    effort: Optional[int] = None


class PacketCreateRequest(BaseModel):
    """POST /api/packets body (unit D10, ADR 0099 §1/§3, spec phase-d/19 `tasks/02`).
    `subject_type` is **not** client-supplied — it is fixed per `type` by the registry
    (`packet_types.PACKET_TYPES`), so a caller cannot mismatch the two. `status` is
    always `draft`; only `POST /api/packets/{id}/sign` moves a packet to `signed`
    (ADR 0035, ADR 0099 §5)."""

    type: str
    producer: str
    subject_id: str
    payload_json: dict
    repo_connection_ids: Optional[List[str]] = None
    produced_by: Optional[str] = None


class PacketSignRequest(BaseModel):
    """POST /api/packets/{id}/sign body. `signed_against` is the content version the
    signature is made against; defaults to the packet's own `version` when omitted."""

    signed_against: Optional[int] = None


class PacketAbsentRequest(BaseModel):
    """POST /api/packets/absent body (unit D10, ADR 0099 §4, spec phase-d/19 `tasks/03`
    Step 2). Declares a required packet **absent** — a first-class resolution, not a
    failure. `reason` is **mandatory**: a blank or whitespace-only reason is a `400`,
    because an unexplained absence is exactly what this route exists to prevent (spec
    Review Note 1). `subject_type` is fixed per `type` by the registry, as for
    `POST /api/packets`."""

    type: str
    subject_id: str
    reason: str
    repo_connection_ids: Optional[List[str]] = None


class PacketUploadRequest(BaseModel):
    """POST /api/packets/upload body (unit D10, ADR 0099 §5, spec phase-d/19 `tasks/07`).
    A customer who declined to run a step produces the document themselves and uploads
    it. Creates a packet with `producer='customer_upload'`, `produced_by=<caller>`,
    `status='draft'`. `subject_type` is fixed per `type` by the registry. The bounded
    shape-review pass runs on the way in and its verdict is stored under the reserved
    `shape_review` key — but **only a human signature** ever moves the packet to `signed`
    (ADR 0035, VD9). A `document` whose JSON serialisation exceeds the size bound is a
    `413` and nothing is stored."""

    type: str
    subject_id: str
    document: dict
    repo_connection_ids: Optional[List[str]] = None


class PlanSubmissionRequest(BaseModel):
    """POST /api/runtime/plan-submissions body (unit R19, ADR 0152 §3, VD13). Either
    `feature_spec` (a plan) or `questions` (a clarification round) is given, never both —
    a submission with `questions` opens `planning_question` gates and creates no packet.
    `submission_key` is caller-chosen and makes a repeat submission idempotent within the
    same org/subject. `supersedes_packet_id` resubmits a sent-back plan; the server
    supersedes that packet and withdraws its still-pending approval.

    `run_id` is the subject when there is no `dossier_id` — the ticket-ingress, headless
    and CI shapes, which draft a plan against a run rather than a dossier (`map/03` §
    Feature Planning: the packet is `subject_type='run'`, or `'dossier'` under
    `--dossier-id`). It names the packet's subject only; the `feature_spec_build`
    approval's own `run_id` still comes from `submit_plan`'s parameter, because
    `approvals.run_id` is a foreign key into `runs` and a run drafted on a developer's
    machine need not exist in the hosted database."""

    submission_key: Optional[str] = None
    dossier_id: Optional[str] = None
    run_id: Optional[str] = None
    handoff_packet_id: Optional[str] = None
    repo_connection_id: Optional[str] = None
    context_version: Optional[str] = None
    # spec phase-b/87 VD7 (ADR 0238): what the run read — copied onto the packet payload.
    context_manifest: Optional[dict] = None
    supersedes_packet_id: Optional[str] = None
    task_file: Optional[str] = None
    feature_spec: Optional[dict] = None
    questions: Optional[List[dict]] = None
    # unit U34 (ADR 0217 §3, spec phase-b/77 VD3): set only by an Analysis-phase
    # `agent-cli plan --phase analysis` run, dispatched client-side (a developer's own
    # Claude Code, ADR 0149) so it reaches this HTTP route rather than the DB-direct path
    # a hosted-worker Design run uses. Writes the `feature_spec` packet with no
    # `feature_spec_build` gate opened.
    analysis_only: Optional[bool] = False


class AskQuestionsRequest(BaseModel):
    """POST /api/runtime/questions body (unit U19, ADR 0204 §3, VD7) — a developer's Claude
    Code session asking questions mid-build. Each question dict is `{question, persona, kind,
    target_stage?, options?}` (`text` still accepted for `question`); every question blocks
    (ADR 0218 §6)."""

    dossier_id: str
    stage: str = "build"
    questions: List[dict]


class SeamChangeRequest(BaseModel):
    """POST /api/seams/{seam_key}/changes body (unit D8, ADR 0094 §4 — the mid-flight
    callback). `breaks_existing_callers` is a **required human tick** — a request that
    omits it is 422, and the server never fills it in on its own (spec Review Note 6):
    the platform does not hold the seam schema and cannot compute breakage.

    `proposed_change` carries the fields to change on the seam and, optionally, consumer
    rows to add/update. `caused_by_unknown_consumer` (optional) is the ADR 0094 §5
    sub-tally flag — the raising repo says the callback was caused by a consumer that had
    no row, or an `unknown`-evidence one; it defaults to whether the seam currently
    carries any `unknown` consumer."""

    product_id: str
    dossier_id: str
    repo_connection_id: Optional[str] = None
    breaks_existing_callers: bool = Field(...)
    proposed_change: dict = Field(default_factory=dict)
    reason: Optional[str] = None
    caused_by_unknown_consumer: Optional[bool] = None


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

    cloud_provider: Optional[str] = None
    key_vault_uri: Optional[str] = None
    secrets_manager_arn: Optional[str] = None
    secret_manager_project: Optional[str] = None
    github_installation_id: Optional[int] = None
    ado_organization: Optional[str] = None
    ado_project: Optional[str] = None


class ExpectedRepoCountUpdateRequest(BaseModel):
    """PUT /api/orgs/{org_id}/expected-repo-count body (unit U3, ADR 0139 VD1) — how
    many repositories the admin says make up this product. No cap, no maximum."""

    expected_repo_count: int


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


def derive_display_name(first_name: Optional[str], last_name: Optional[str]) -> Optional[str]:
    """The one derivation of a person's display name (ADR 0181 §2): `first last`, trimmed,
    else None. Never stored; every reader of a name goes through this."""
    return " ".join(p.strip() for p in (first_name, last_name) if p and p.strip()) or None


class ProfileUpdateRequest(BaseModel):
    """PUT /api/me/profile body (ADR 0181) — the caller's own row, all fields nullable."""

    first_name: Optional[str] = None
    last_name: Optional[str] = None
    job_title: Optional[str] = None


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


class DossierNoteRequest(BaseModel):
    """POST /api/dossiers/{id}/notes body (ADR 0227). Author, org and auth source are stamped
    from the Identity — never body fields. `kind` is presentation only; a note decides nothing."""

    text: str = Field(min_length=1, max_length=4000)
    kind: Literal["progress", "blocker", "note"] = "note"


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
    # unit D14 (ADR 0107 §1) — the dossier/packet this run was admitted against at Step 0.
    # Both optional (§2, fail-open): a run with no work request is unaffected. The route
    # verifies each belongs to the caller's org before storing it (Review Note 5) — this
    # is a join key the caller names, not a value the server derives or trusts blindly.
    dossier_id: Optional[str] = None
    packet_id: Optional[str] = None
    # spec phase-b/93 VD3 — stored only for a feature-build action; ignored otherwise.
    build_record: Optional[BuildRecord] = None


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


class CriticalClarificationRequest(BaseModel):
    """POST .../profile/clarify-critical body (ADR 0155) — one free-text note to match
    against the product's still-unresolved critical fields. Proposes only; never writes."""

    text: str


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


PRODUCT_BLOCK_KINDS = (
    "service",
    "app",
    "library",
    "datastore",
    "job",
    "external",
    "infra",
    "docs",
    "test",
    "config",
)
SEAM_CONSUMER_EVIDENCE_VALUES = ("derived", "declared", "unknown")


class ProductBlockUpsertRequest(BaseModel):
    """POST /api/products/{product_id}/blocks body (unit D8, ADR 0093 §2). Plain CRUD —
    identity is `block_key`; conflict detection against an existing block with a
    different `kind`/`name`/`owner_persona` is the import's (`tasks/04`), never this
    route's. No `status`, no `version` — a block is never individually signed."""

    block_key: str
    name: str
    purpose: str
    kind: str
    owner_persona: Optional[str] = None
    describing_section: str = "05"


class ProductSeamUpsertRequest(BaseModel):
    """POST /api/products/{product_id}/seams body (unit D8, ADR 0093 §1).
    `provider_block_key` is required — a seam has exactly one provider, never zero,
    never two."""

    seam_key: str
    provider_block_key: str
    contract_kind: str
    identifier: str
    owner_persona: Optional[str] = None
    stability: Optional[str] = None
    relationship: Optional[str] = None
    describing_section: str = "05"


class SeamConsumerUpsertRequest(BaseModel):
    """POST /api/products/{product_id}/seams/{seam_key}/consumers body (unit D8, ADR
    0093 §5). `evidence` must be `derived`, `declared`, or `unknown` — an unrecorded
    consumer is `unknown`, never a dropped row."""

    consumer_block_key: str
    evidence: str


UNDERSTAND_TIMEOUT_SECONDS = 7200  # understand-product: a full read of every repo outlasts the 1800 s job default
# design: the Design call plus the evidence page's calls (spec phase-b/92 VD10); one home, ADR 0259 §5
from agent_core.evidence_page import DESIGN_TIMEOUT_SECONDS  # noqa: E402


class ProductUnderstandRequest(BaseModel):
    """POST /api/products/{product_id}/understand optional body (spec phase-b/91 VD9). No body, or
    neither field, is the plain Re-run. `fresh` without `confirm` enqueues nothing and returns the
    counts the person is asked to confirm; `fresh` with `confirm` enqueues `--fresh`."""

    fresh: bool = False
    confirm: bool = False


class BlockRealizationUpsertRequest(BaseModel):
    """POST /api/products/{product_id}/realizations body (unit D8, ADR 0093 §4) — the
    replacement for unit D2's dropped per-connection edge table, a block in the middle
    so one block may span repos."""

    repo_connection_id: str
    block_key: str
    path: str
    source: str


class ProductImportRequest(BaseModel):
    """POST /api/products/{product_id}/import body (unit D8, ADR 0095 §2, spec
    phase-d/17 `tasks/04`). `order`, when given, is honoured **verbatim** — never
    validated against the suggested one, a human may always reorder. `resolutions`
    resumes past a conflict: `{block_key: {"action": "keep_existing"|"take_proposed"|
    "merge"|"new_block", "target_block_key"?}}`."""

    order: Optional[List[str]] = None
    resolutions: Optional[Dict[str, dict]] = None


class ProductQuestionAnswerRequest(BaseModel):
    """POST /api/products/{product_id}/questions/{qid}/answer body (unit U3, ADR 0140
    §2/§4, VD8/VD9). Exactly one of `option`/`text`/`unknown`/`dismiss` is meaningful at
    a time — the route enforces that, not this shape. `unknown=True` is "I don't know"
    (a first-class answered state, not an empty answer); `dismiss=True` is a person
    setting the question aside without answering it."""

    option: Optional[str] = None
    text: Optional[str] = None
    unknown: bool = False
    dismiss: bool = False


# unit U5, ADR 0145 §2 (VD6): only these sections' input document reads
# `clarifications` — §05/§11 say plainly what changes them instead.
PRODUCT_NOTE_SECTIONS = frozenset({"01", "03", "12"})


class ProductNoteCreateRequest(BaseModel):
    """POST /api/products/{product_id}/notes body (unit U5, ADR 0145 §2, VD5/VD7)."""

    arc42_section: str
    text: str


class ProductRenameRequest(BaseModel):
    """PATCH /api/products/{product_id} body (unit U5, ADR 0146, VD14)."""

    name: str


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


def _github_pr_write(
    conn, org_id: str, pr_url: str, *, comment: Optional[str] = None
) -> Tuple[int, str, str]:
    """Comment on a PR through the org's GitHub App installation — the hosted image has
    no `gh` CLI and no ambient GitHub auth. The token is minted by the same
    `resolve_git_credential` path the hosted clone uses (the matching repo connection's
    installation id, else the org's). Isolated so tests can monkeypatch it.

    Never merges (ADR 0153 §4): our servers do not write to a customer's repository
    beyond a comment, and a `403` here means the installation has not accepted
    `Pull requests: write` yet — there is no fallback credential (ADR 0153 §3)."""
    import requests

    from agent_core import git_credentials
    from agent_core.integrations.github_api import GITHUB_API_BASE, _api_headers
    from agent_core.integrations.github_pr import parse_pr_url

    try:
        ref = parse_pr_url(pr_url)
        connection = next(
            (
                c for c in db.list_repo_connections(conn, org_id)
                if (git_credentials.repo_full_name_from_url(c.get("remote_url")) or "").lower()
                == ref.full_name.lower()
            ),
            None,
        ) or {"remote_url": f"https://github.com/{ref.full_name}"}
        credential = git_credentials.resolve_git_credential("github", org_id, connection, conn)
        if credential is None:
            return 1, "", f"no GitHub App installation is configured for {ref.full_name} in this org"
        headers = _api_headers(credential[1])
        repo_api = f"{GITHUB_API_BASE}/repos/{ref.full_name}"
        resp = requests.post(
            f"{repo_api}/issues/{ref.number}/comments", headers=headers, json={"body": comment}, timeout=30
        )
        if resp.status_code == 403:
            raise RuntimeError(
                "GitHub App installation has not granted 'Pull requests: write' — accept "
                "the updated permissions in the installation's GitHub settings (ADR 0153 §3)"
            )
        if resp.status_code not in (200, 201):
            return 1, "", f"HTTP {resp.status_code}: {resp.text[:400]}"
        return 0, resp.text, ""
    except RuntimeError:
        raise
    except Exception as exc:
        return -1, "", str(exc)


def derive_pipeline_stages(action: str, context: Optional[dict], run_status: str) -> List[dict]:
    """Derive per-stage reached/skipped/failed status from a persisted ContextBus snapshot.

    Only meaningful for `impact`/`correct` actions (the four-agent loop). A run record is
    only ever created *after* Product Understanding and Incident Learning have already
    completed (see agent_core/cli/) — an earlier failure there means no run row exists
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
    """Resume the pre-apply gate: a human approved the patch. ADR 0153 §4 — our servers
    never apply a patch or run a repo's test command; that stays on the Tech Lead's own
    Claude Code (ADR 0152 §5). Marks the patch `ready_for_developer` and resolves
    `approved`; no branch, no subprocess, no chained PR-merge approval."""
    data = json.loads(approval["patch_data"] or "{}")
    data["ready_for_developer"] = True
    db.update_approval_patch_data(conn, approval["id"], json.dumps(data))
    db.resolve_approval(conn, approval["id"], status="approved", resolved_by=resolved_by)
    return db.get_approval(conn, org_id, approval["id"])


def _guardrail_entry_text(data) -> str:
    lines = [f"- {data.rule_text}", f"  - Source incident: {data.source_incident}"]
    if data.implicated_files:
        lines.append(f"  - Implicated files: {', '.join(data.implicated_files)}")
    if data.rationale:
        lines.append(f"  - Rationale: {data.rationale}")
    return "\n".join(lines) + "\n"


def _append_guardrail_entry_to_profile(profile_body: str, data) -> str:
    """Insert the approved rule as a bullet with a provenance trail into the hosted repo
    profile's section 3 (*Only true here*) — the guardrail writer's destination since
    ADR 0097 §1 retired the branch/commit/push/PR path. Replaces a bare `NOT_KNOWN`
    placeholder if that section held nothing else yet; otherwise prepends the bullet at
    the top of the section, above whatever a customer already wrote there. If a
    customer's edit removed the heading entirely, it is re-appended at the end rather
    than silently dropping the rule — this writer never fails a genuine approval for
    reasons the customer's own edit created."""
    from agent_core.repo_profile_deriver import NOT_KNOWN

    heading = "Only true here"
    entry = _guardrail_entry_text(data)
    lines = profile_body.splitlines(keepends=True)
    heading_idx = None
    for i, line in enumerate(lines):
        if line.strip().strip("#").strip() == heading:
            heading_idx = i
            break

    if heading_idx is None:
        body = profile_body
        if body and not body.endswith("\n"):
            body += "\n"
        return body + f"\n# {heading}\n\n{entry}"

    insert_at = heading_idx + 1
    while insert_at < len(lines) and lines[insert_at].strip() == "":
        insert_at += 1
    if insert_at < len(lines) and lines[insert_at].strip() == NOT_KNOWN:
        lines[insert_at] = entry
    else:
        lines[insert_at:insert_at] = [entry]
    return "".join(lines)


def _write_guardrail_rule_locked(conn, org_id: str, connection_id: str, data):
    """Unit D9 (tasks/06, ADR 0097 §1): the writer no longer touches a working tree at
    all — no branch, no commit, no push, no `gh pr create`. It appends the rule to
    section 3 of the connection's hosted repo profile and stores the result as a new
    content-hash version (`baseline_sections`/`doc_mirror_files`/`tasks/04`'s own rule,
    reused verbatim). `write_failed` now means a genuine store failure — the git-era
    failure modes (branch/commit/push/PR all failing independently) no longer exist."""
    from agent_monitoring.baseline_sections import section_content_hash
    from agent_core.context.context_bus import GuardrailWriteResult

    current = db.get_repo_connection_repo_profile(conn, org_id, connection_id)
    if current is None:
        return GuardrailWriteResult(
            status="write_failed", detail=f"repo connection {connection_id} not found in org {org_id}"
        )
    body = current.get("repo_profile") or ""
    if not body:
        return GuardrailWriteResult(
            status="write_failed",
            detail=f"repo connection {connection_id} has no repo profile yet — nothing to append the rule to",
        )

    new_body = _append_guardrail_entry_to_profile(body, data)
    new_version = section_content_hash(new_body)
    db.set_repo_connection_repo_profile(conn, org_id, connection_id, new_body, version=new_version)
    return GuardrailWriteResult(status="proposed", detail=f"appended to repo profile version {new_version}")


def _write_guardrail_rule(conn, org_id: str, approval_id: str):
    """The only path that may write the hosted repo profile for a guardrail. Independently
    re-fetches and re-verifies the approval is a pending `policy_guardrail` row before
    writing — even though `approve_approval` already checked this — so the write can
    never be reached with anything but a resolved-pending approval (spec's non-negotiable:
    enforced in code, not by trusting the caller). No `RepoLock` (unit D9, ADR 0097 §1) —
    nothing here touches a working tree, so there is nothing to serialize against a
    concurrent CLI invocation the way an apply-and-test flow would need."""
    from agent_core.context.context_bus import GuardrailWriteResult, PolicyGuardrailCandidate

    approval = db.get_approval(conn, org_id, approval_id)
    if not approval or approval["type"] != "policy_guardrail":
        return GuardrailWriteResult(status="write_failed", detail=f"No policy_guardrail approval {approval_id}")
    if approval["status"] != "pending":
        return GuardrailWriteResult(
            status="write_failed", detail=f"Approval {approval_id} is not pending (status={approval['status']})"
        )

    data = PolicyGuardrailCandidate.model_validate_json(approval["patch_data"] or "{}")
    if not data.repo_connection_id:
        return GuardrailWriteResult(
            status="write_failed",
            detail=(
                "this policy_guardrail candidate has no repo_connection_id — it was "
                "proposed without `--connection-id` (ADR 0097 §1 requires one; there is "
                "no working-tree write path anymore)"
            ),
        )
    return _write_guardrail_rule_locked(conn, org_id, data.repo_connection_id, data)


def _approve_guardrail_approval(conn, approval: dict, org_id: str, resolved_by: str) -> dict:
    """Resume the write path: a human approved the candidate rule, so now actually
    append it to section 3 of the connection's hosted repo profile (ADR 0097 §1). The
    approval that already exists is the gate, and it is the only one — **no
    `policy_guardrail_pr` is created any more** (ADR 0097 §2: that approval's only job
    was reviewing a pull request before merge, and there is no pull request). The
    `policy_guardrail` approval resolves `approved` and the run completes right here.
    `policy_guardrail_pr` itself is not deleted — its resolver, renderer and
    notification are untouched, so any row created before this change still lists,
    renders and resolves; only this creation site is gone."""
    result = _write_guardrail_rule(conn, org_id, approval["id"])

    if result.status == "proposed":
        db.resolve_approval(conn, approval["id"], status="approved", resolved_by=resolved_by)
        if approval["run_id"]:
            db.record_run_complete(conn, approval["run_id"], status="succeeded")
    else:
        db.resolve_approval(conn, approval["id"], status="write_failed", reason=result.detail, resolved_by=resolved_by)
        if approval["run_id"]:
            db.record_run_complete(conn, approval["run_id"], status="failed", error=result.detail)
    return db.get_approval(conn, org_id, approval["id"])


def _approve_feature_spec_build_approval(conn, approval: dict, org_id: str, resolved_by: str) -> dict:
    """The Tech Lead marks the plan ready to build (ADR 0152 §4, ADR 0151 §1). Approving
    signs the `feature_spec` packet — the human signing act ADR 0101 admission needs,
    mirroring `_approve_level_1_decision`'s `repo_handoff` — and resolves the gate. It
    queues nothing and writes nothing to disk: the build runs in the developer's own
    Claude Code (ADR 0149 §2)."""
    from agent_core.context.context_bus import FeatureSpecBuildApproval

    data = FeatureSpecBuildApproval.model_validate_json(approval["patch_data"] or "{}")
    if data.feature_spec_packet_id:
        packet = db.get_packet(conn, org_id, data.feature_spec_packet_id)
        # ADR 0243: the spec's own open decisions hold its sign until they're answered.
        if packet and packet["subject_type"] == "dossier":
            open_q = open_spec_decisions(conn, org_id, packet["subject_id"], "design")
            if open_q:
                raise HTTPException(status_code=409, detail=open_decisions_refusal(open_q, approval.get("persona")))
        if packet and packet["status"] != "signed":
            db.sign_packet(
                conn, org_id, data.feature_spec_packet_id, signed_by=resolved_by
            )

    db.resolve_approval(conn, approval["id"], status="approved", resolved_by=resolved_by)
    return db.get_approval(conn, org_id, approval["id"])


def pending_build_gate(conn, org_id: str, dossier_id: str) -> Optional[dict]:
    """The dossier's pending `feature_spec_build` gate, or `None` (ADR 0245)."""
    return next(
        (a for a in db.list_approvals(conn, org_id)
         if a["type"] == "feature_spec_build" and a["status"] == "pending"
         and (_gate_dossier(conn, a, org_id) or {}).get("id") == dossier_id),
        None,
    )


def sign_build_gate_with_design(conn, org_id: str, dossier_id: str, resolved_by: str) -> bool:
    """ADR 0245 (decision D1): the Tech Lead's section 11 sign-off is the same act as "mark
    ready to build" — it signs the Design `feature_spec` packet and resolves the pending
    `feature_spec_build` gate through `_approve_feature_spec_build_approval`, so ADR 0243's
    hold on the spec's open decisions still applies. Returns whether the gate resolved; a
    held or absent gate leaves the §11 sign standing and the gate pending for the owner."""
    gate = pending_build_gate(conn, org_id, dossier_id)
    if gate is None:
        return False
    try:
        _approve_feature_spec_build_approval(conn, gate, org_id, resolved_by)
    except HTTPException as exc:
        logger.warning("dossier %s §11 signed but the build gate stays pending: %s", dossier_id, exc.detail)
        return False
    return True


def _approve_pr_review(conn, approval: dict, org_id: str, resolved_by: str) -> dict:
    """Resume the hosted Model B PR-review gate (unit R11, ADR 0064): a human approved
    the Change Impact assessment, so enqueue the `impact-pr-publish` worker job that
    posts the assessment as the sticky PR comment. The GitHub write happens in the
    worker, never here (ADR 0059). An enqueue failure resolves the gate `enqueue_failed`."""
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


def _ui_review_dossier(conn, approval: dict, org_id: str) -> Optional[dict]:
    """The dossier a `ui_review` gate belongs to, from the `dossier_id` `cmd_build` stashed
    on its `patch_data` (unit D17). `ui_review`'s `run_id` is the *build* run, not the
    dossier's `primary_run_id`, so `get_dossier_by_run_id` would not find it."""
    try:
        data = json.loads(approval.get("patch_data") or "{}")
    except (TypeError, ValueError):
        return None
    dossier_id = data.get("dossier_id")
    return db.get_dossier(conn, org_id, dossier_id) if dossier_id else None


def _require_ui_review_approver(conn, approval: dict, org_id: str, identity: "Identity") -> None:
    """A `ui_review` gate is resolved by the person holding the dossier's `ux_designer`
    slot, or any org admin as tier-1b substitute (ADR 0045 §5) — the same single-slot rule
    every other persona gate uses. If the dossier cannot be located (a `ui_review` opened
    on a headless build should never exist — VD8), fall back to the admin-substitute check
    alone rather than letting anyone through."""
    dossier = _ui_review_dossier(conn, approval, org_id)
    if dossier is not None:
        _require_assigned_or_substitute(conn, dossier, "ux_designer", identity)
        return
    if identity is None or not identity.user_id:
        raise DossierGateForbidden("No acting identity for this ui_review gate")
    if db.get_org_role(conn, identity.org_id, identity.user_id) != "admin":
        raise DossierGateForbidden(
            "This ui_review gate has no locatable dossier; only an org admin may resolve it"
        )


def _approve_ui_review(conn, approval: dict, org_id: str, resolved_by: str, identity: "Identity") -> dict:
    """Approving a `ui_review` gate records the UX Designer's sign-off on the diff (unit
    D17). ADR 0230 §1: it no longer creates a `feature_build_pr` merge gate (ADR 0109 §4's
    merge-gate clause is superseded) — the app holds no merge decision; merging happens in
    GitHub."""
    _require_ui_review_approver(conn, approval, org_id, identity)
    db.resolve_approval(conn, approval["id"], status="approved", resolved_by=resolved_by)
    # spec phase-b/82 (ADR 0220 §4, VD1): a signed UI review passes Implementation, which
    # is what opens Verification's turn — strict stage order, never before.
    dossier = _ui_review_dossier(conn, approval, org_id)
    if dossier:
        _open_next_sequence_step(conn, org_id, dossier["id"])
    return db.get_approval(conn, org_id, approval["id"])


def _reject_ui_review(conn, approval: dict, org_id: str, reason: str, resolved_by: str, identity: "Identity") -> dict:
    """Rejecting (or killing) a `ui_review` gate leaves the PR draft (unit D17, ADR 0109 §4). Per [ADR 0013] and the dashboard↔PR sync rule
    (ADR 0001) the reason reaches the still-draft PR as one blocking comment through the
    **same** write-back channel `reject_approval`'s generic path already uses — not a
    second poster."""
    _require_ui_review_approver(conn, approval, org_id, identity)
    db.resolve_approval(conn, approval["id"], status="rejected", reason=reason, resolved_by=resolved_by)
    if approval["run_id"]:
        db.record_run_complete(conn, approval["run_id"], status="rejected", error=f"Rejected: {reason}")
    if approval["pr_url"]:
        _post_pr_rejection_blocker(conn, approval["pr_url"], org_id, reason)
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
# unit D8 (ADR 0094 §2): the level-1 feature-dispatch gate — a gate on the **front** of
# the existing dossier flow, not a new session kind and not one of `DOSSIER_GATE_TYPES`
# (those drive `_approve_dossier_gate` + `_maybe_open_closing_gate`, which are untouched
# here — a sixth mandatory dossier gate would break ADR 0094 §7). `run_id` NULL, subject
# is the dossier; the computed dispatch rides in `patch_data.dispatch`. Always opened,
# never self-answered (spec Review Note 8).
LEVEL_1_DECISION_GATE = "level_1_decision"
# unit D8 (ADR 0094 §4): the mid-flight callback. A new `type` value on the built
# `approvals` table (no migration), assigned to the seam's `owner_persona` through the
# dossier's `claims_json`. Its "does this break existing callers?" is a **human tick**
# carried verbatim — the platform never holds the seam schema (ADR 0093 §1) and so never
# computes or defaults breakage (spec Review Note 6). Ticked ⇒ every consuming connection
# is notified through P4's path *before* the approval resolves.
SEAM_CHANGE_GATE = "seam_change"
# unit D8 (ADR 0094 §6): the close-time drift question. Opened only when a closed
# dossier's `actual` touches differ from its `predicted` set — one per affected section,
# assigned to whoever signed that section. **Conditional**, so not a third mandatory
# human touchpoint (ADR 0094 §7). Approve ⇒ "fine" (no miss); reject ⇒ "something wrong"
# (a miss). Either way the section's text has already followed reality — this only
# classifies. An unresolved one is `pending`: neither a miss nor a success.
DRIFT_CHECK_GATE = "drift_check"
# unit D16 (ADR 0108 §1): the clarifying-question gate. `run_id` set (the dossier-bound
# planning run that asked), one row per target persona (VD2), opened from `cmd_plan`'s
# runtime, mid-feature — **not** one of `RATIFIED_PERSONA_APPROVAL_GATE`'s values and
# never added to `DOSSIER_GATE_TYPES`: those drive the level-1 fan-out and the closing
# gate's pending-check, and this fires conditionally on the agent asking, never at
# level-1 (VD7, spec Review Note-scoped `_maybe_open_closing_gate` reads unaffected).
PLANNING_QUESTION_GATE = "planning_question"
# The persona the level-1 gate is assigned to (from `dossiers.claims_json`). Unassigned ⇒
# an org admin resolves it as substitute, like every other dossier gate. Kept as the
# single label used to open the gate (`api_open_level_1_decision`'s `persona=`/
# `assigned_to=`) and as the closing feature_scope gate's fallback signer
# (`_maybe_open_closing_gate`). ADR 0151 §1 (spec phase-d/30 VD6): the Product Manager
# (was: architect).
LEVEL_1_DECISION_PERSONA = "product_manager"
# unit D15 (ADR 0104 §5, VD7, spec phase-d/23 `tasks/03`): level-1's eligible signer SET.
# Any ONE of these resolves it — never all of them (VD8, not multi-signature) — plus the
# org admin as the existing tier-1b substitute (ADR 0045 §5). Scoped to the
# `level_1_decision` gate alone via `_require_level_1_eligible_or_substitute` below;
# `_require_assigned_or_substitute` (the single-slot check every other dossier gate uses)
# is untouched (Review Note 3).
# ADR 0151 §1 (spec phase-d/30 VD6): level-1 is the Product Manager's alone. The name
# stays so its callers need no rename.
LEVEL_1_ELIGIBLE_PERSONAS = ("product_manager",)

# unit D10 (ADR 0100 §1/§3): the UX Designer's sign-off gate. A persona gate with **no
# arc42 section** — it ratifies the feature's UX intent, not a baseline section — opened
# only when `ux_designer` is in the ratified set, exactly like every other persona gate
# after this task. Distinct from `product_manager`'s `feature_spec` (VD13 — PM and UX are
# two people).
UX_INTENT_GATE = "ux_intent"

# unit D17 (ADR 0109 §1, spec phase-d/26 `tasks/01`, VD1/VD2): the Security / Compliance
# sign-off gate. `ux_intent`'s shape in every respect — a persona gate with **no arc42
# section** (dossier sections are `01/03/10/11/12`; 02/07/08 are product-scoped baseline
# sections and §11 is the Tech Lead's, so there is nothing to flip — ADR 0109 §2), opened
# only when `security_compliance` is in the ratified set. It ratifies what the roster says
# the persona owns: the feature's **non-negotiable constraints**. No packet type
# (Review Note 7). Baseline-section (02/07/08) signing rights are a named deferral (VD3).
SECURITY_REVIEW_GATE = "security_review"

# unit D17 (ADR 0109 §3/§4, spec phase-d/26 `tasks/02`+`tasks/03`, VD4/VD5): the UX
# Designer's sign-off on the diff a Feature Build actually **produced** — hitl-decision-
# model.md row 6. Distinct from `ux_intent` (VD4): `ux_intent` is a packet admitted
# *before* `cmd_build` runs and ratifies the *input* intent; `ui_review` ratifies the
# *output* diff. Opened by `cmd_build` after the draft PR exists, when **both**
# `ux_designer` is in the ratified set **and** the diff is UI-touching by the frozen rule
# `agent_core.ui_touching` (VD6). It is **not** one of `RATIFIED_PERSONA_APPROVAL_GATE`'s
# values and is **not** in `DOSSIER_GATE_TYPES`: those drive the level-1 fan-out and
# `_maybe_open_closing_gate`'s pending-check, and this fires at build time, not level-1
# (VD5 — one gate visible at a time, no cross-gate blocking). Approving it records the
# sign-off (ADR 0230 §1: it no longer creates a merge gate); rejecting leaves the PR draft
# and posts the ADR 0013 blocker. No packet type
# (ADR 0109 §3). No migration — a new `type` value on the existing `approvals` table.
UI_REVIEW_GATE = "ui_review"

DOSSIER_GATE_TYPES = (
    "feature_scope", "feature_spec", "test_coverage", UX_INTENT_GATE, SECURITY_REVIEW_GATE,
)
# unit S6 (ADR 0053 §3): auto coverage applies only to the three approvals-backed gates,
# keyed here by persona. tech_lead / domain_expert (sections 11/12) ratify with no
# approvals row — nowhere to hang the accountability payload — so auto for them is
# deferred with a record and the enable route returns 422.
# ADR 0151 §1 (spec phase-d/30 VD5): `product_manager` left with its `feature_spec` gate.
# ADR 0229 §4: `qa_test_owner` left too — QA is always a person.
COVERED_AUTO_PERSONAS = ("business_stakeholder",)
AUTO_QA_REFUSED = "QA is always a person — a test plan is never signed off automatically."
DOSSIER_GATE_SECTION = {"feature_spec": "03", "test_coverage": "10"}
DOSSIER_RATIFIABLE_SECTIONS = ("11", "12")
DOSSIER_SECTION_PERSONA = {"11": "tech_lead", "12": "domain_expert"}
# unit D15 (ADR 0104 §7, VD2/VD12, spec phase-d/23 `tasks/01`): derived from the one
# authored roster, `agent_monitoring.personas.PERSONAS` — this used to be four
# hand-written, disagreeing lists (`persona_packet_type_map`'s docstring already claimed
# a rename needed no second edit; that claim was false until this task). `architect` and
# `ux_designer` joined this tuple in units D8/D10 and are transcribed in the roster with
# the same "vocabulary only, no new dossier gate" note the roster's docstring carries.
DOSSIER_PERSONAS = tuple(
    key for key, spec in personas.PERSONAS.items() if spec.scope == "dossier"
)

# unit D10 (ADR 0100 §3): the reserved key inside `dossiers.claims_json` carrying the
# computed + ratified required-persona set. `claims_json` is otherwise a `{persona:
# user_id}` map; this one key holds an object, never a user id, and `api_get_dossier`
# strips it from the `claims` it returns. No migration was available to add a column
# (spec phase-d/19 `tasks/06`). ADR 0053 §2's "no `claims_json` sentinel" objection was
# that `{persona: string}` cannot carry structured data — a single nested object can, and
# every other reader uses `.get(persona)`, never iteration.
DOSSIER_META_CLAIMS_KEY = "__dossier_meta__"

# unit D10 (ADR 0100 §3): on level-1 approval — and ONLY then (spec Review Note 7) — one
# gate opens per persona in the ratified set. business_stakeholder's `feature_scope`
# ratifies §01; product_manager's `feature_spec` §03; qa_test_owner's `test_coverage`
# §10; ux_designer's is the section-less `ux_intent` gate; security_compliance's is the
# section-less `security_review` gate (unit D17, ADR 0109 §1 — the first entry added to
# this dict since D10, and it participates in `_maybe_open_closing_gate`'s pending check
# for free, which is a behaviour change to a built close path).
#
# ADR 0151 §1 (spec phase-d/30 VD5): `product_manager`'s `feature_spec` gate is never opened
# again — the PM's level-1 approval ratifies §03. `"feature_spec"` stays in
# `DOSSIER_GATE_TYPES` so gates already pending on existing dossiers still resolve.
RATIFIED_PERSONA_APPROVAL_GATE = {
    "business_stakeholder": "feature_scope",
    "qa_test_owner": "test_coverage",
    "ux_designer": UX_INTENT_GATE,
    "security_compliance": SECURITY_REVIEW_GATE,
}
# tech_lead / domain_expert ratify §11 / §12 with a plain status flip, no approvals row
# (D5) — unchanged. Listed here so the close condition knows their section is theirs.
RATIFIED_PERSONA_SECTION_FLIP = {"tech_lead": "11", "domain_expert": "12"}
# every dossier section a persona gate ratifies. A section whose persona is NOT in the
# ratified set is marked `not_required` at level-1 approval so the close condition stays
# reachable (ADR 0100 §3 — the dependency-bump path).
CONDITIONAL_SECTION_PERSONA = {
    "01": "business_stakeholder",
    "10": "qa_test_owner",
    "11": "tech_lead",
    "12": "domain_expert",
}
_SECTION_RESOLVED_FOR_CLOSE = ("ratified", "not_required")


def split_dossier_claims(claims_json: Optional[str]) -> Tuple[dict, dict]:
    """`(persona_claims, meta)` from a dossier's `claims_json` (unit D10, ADR 0100 §3).
    The object under `DOSSIER_META_CLAIMS_KEY` is separated out so callers iterating the
    `{persona: user_id}` map never see it."""
    raw = json.loads(claims_json or "{}")
    meta = raw.pop(DOSSIER_META_CLAIMS_KEY, None) or {}
    return raw, meta


def dossier_heading_error(dossier: Optional[dict]) -> Optional[str]:
    """Why the `open-dossier` job could not write this request's heading (spec phase-b/55,
    ADR 0183 §3) — the `suggestion_error` shape; None when the pass worked or never ran."""
    return split_dossier_claims((dossier or {}).get("claims_json"))[1].get("heading_error")


# Spec phase-b/74 (unit U31, ADR 0216 §1-§2, VD1-VD4): REQUEST_STAGES is the ONE server-owned
# stage table — Intake, Triage, Analysis, Design, Implementation, Verification, Release
# readiness. It replaces the three persona-keyed lists spec phase-b/57 (ADR 0185) used to
# carry the same meaning, plus the SPA's own fourth copy (`Dossier.tsx`'s `SECTIONS`/
# `featureStages`) — the duplication that let unit R19 leave a card pointing at a gate type
# that no longer opens.
#
# Each stage entry's `signers` is a list of
# `(persona, kind, gate_type_or_None, section_or_None, conditional, sequence_order_or_None)`
# tuples. `sequence_order` is the ONLY place the historical sign-off order lives — it is
# **not** derived from stage order (Design's `ux_designer` fires before Analysis's
# `domain_expert` today; stage order is Analysis-then-Design) — VD2 is a relabeling of that
# existing order, never a reorder (spec Review Notes). A signer with `sequence_order is None`
# is display/future metadata only (ADR 0216 §3-§5, not enforced by this spec — VD4) and takes
# no turn in `request_sequence` today: the PM's Triage entry (ratified via level-1, never a
# turn of its own), `ux_designer`'s Implementation `ui_review` (a build-time gate, ADR 0109
# §3-§4, never part of this sequence), and Release readiness's merge/go-no-go (read via a
# bespoke `stage_gate_passed` branch, unit U35, spec phase-b/78 VD2 — not a signer tuple,
# never part of this sequence either). The Implementation stage's "Tech Lead: the change"
# signer (ADR 0216 Review) has no backing gate anywhere in this codebase — the ADR's third
# Review closed the question of building it now (no: `feature_build_pr` is typically
# resolved *after* Verification, so reusing it here would make Implementation wait on an
# event that routinely happens after the stage that must follow it) — it stays recorded
# here, not fabricated (Review Notes: do not reuse `feature_build_pr` to fill it).
SEQUENCE_META_KEY = "sequence"              # stored order (list of persona keys); presence == sequenced
SEQUENCE_ERROR_META_KEY = "sequence_error"  # why the default order stands (ADR 0183 §3 shape)
REQUEST_STAGES: Dict[str, Dict[str, Any]] = {
    "intake": {
        "label": "Intake",
        "gate_question": "Is the request captured?",
        "must_exist": "the open-dossier pass finished",
        "signers": [],  # machine check only (`primary_run_id` set) — no approvals row
    },
    "triage": {
        "label": "Triage",
        "gate_question": "Do we know what this is and which path it takes?",
        "must_exist": "intake handover",
        "signers": [
            ("business_stakeholder", "gate", "feature_scope", "01", False, 0),
            ("product_manager", "section", None, "03", False, None),
        ],
    },
    "analysis": {
        "label": "Analysis",
        "gate_question": "Do we know what must change and why?",
        "must_exist": "requirements and acceptance criteria",
        "signers": [("domain_expert", "section", None, "12", False, 2)],
    },
    "design": {
        "label": "Design",
        "gate_question": "Is there an acceptable approach?",
        "must_exist": "spec and task file",
        "signers": [
            ("tech_lead", "section", None, "11", False, 3),
            ("ux_designer", "gate", UX_INTENT_GATE, None, True, 1),
            ("security_compliance", "gate", SECURITY_REVIEW_GATE, None, True, 4),
        ],
    },
    "implementation": {
        "label": "Implementation",
        "gate_question": "Is the change built?",
        "must_exist": "an actual PR",  # wired: section_artifact_ready checks pr_url (U35)
        # Tech Lead "the change" is deliberately absent, not fabricated (see block comment).
        "signers": [("ux_designer", "gate", UI_REVIEW_GATE, None, True, None)],
    },
    "verification": {
        "label": "Verification",
        "gate_question": "Does it meet its acceptance criteria?",
        "must_exist": "test plan and results",
        "signers": [("qa_test_owner", "gate", "test_coverage", "10", False, 5)],
    },
    "release_readiness": {
        "label": "Release readiness",
        "gate_question": "Is it ready to close?",
        "must_exist": "the app's goal review of every PR link (or its failure marker)",
        # ADR 0230 §6: the closing go/no-go is the only sign-off here, read via a bespoke
        # stage_gate_passed branch (U35), never a signer tuple. The goal review is
        # advisory — it never holds the close. No merge decision (ADR 0230 §1).
        "signers": [],
    },
}
# persona -> (kind, gate type, dossier section): the six sequenced sign-off steps, derived
# from the `REQUEST_STAGES` signers that carry a `sequence_order` — never hand-duplicated.
_SEQUENCED_SIGNERS: Dict[str, Tuple[str, Optional[str], Optional[str]]] = {
    persona: (kind, gate_type, section)
    for _stage in REQUEST_STAGES.values()
    for (persona, kind, gate_type, section, _conditional, _order) in _stage["signers"]
    if _order is not None
}
# persona -> stage key, for the six sequenced personas only (derived the same way).
STAGE_OF_PERSONA: Dict[str, str] = {
    persona: stage_key
    for stage_key, _stage in REQUEST_STAGES.items()
    for (persona, _kind, _gate_type, _section, _conditional, _order) in _stage["signers"]
    if _order is not None
}
_SIGNOFF_ORDER: Tuple[str, ...] = tuple(
    persona
    for persona, _order in sorted(
        (
            (persona, _order)
            for _stage in REQUEST_STAGES.values()
            for (persona, _kind, _gate_type, _section, _conditional, _order) in _stage["signers"]
            if _order is not None
        ),
        key=lambda pair: pair[1],
    )
)  # scope -> (ux) -> domain -> tech lead -> (security) -> tests — the same order as before this spec
# the five dossier sections a persona signs off, in the order the legacy branch below checks
# them — derived from `REQUEST_STAGES`' own signer sections (triage, analysis, design,
# verification, in that order), same content and order as before this spec.
_REQUEST_SIGNOFF_SECTIONS: Tuple[str, ...] = tuple(
    section
    for _stage in REQUEST_STAGES.values()
    for (_persona, _kind, _gate_type, section, _conditional, _order) in _stage["signers"]
    if section
)
_LEGACY_SECTION_PERSONA = {
    "01": "business_stakeholder", "03": "product_manager", "12": "domain_expert",
    "11": "tech_lead", "10": "qa_test_owner",
}
_LEGACY_GATE_SECTION = {"feature_scope": "01", "feature_spec": "03", "test_coverage": "10"}
# unit U32 (ADR 0216 §3-§5, spec phase-b/75): gate_type -> (stage_key, section_or_gate) for
# every signer that carries a gate_type, derived from `REQUEST_STAGES` — never hand-duplicated.
# `section_artifact_ready`'s dispatch key is the section when one exists (a gate can carry
# both, e.g. `feature_scope`/"01"), else the gate_type itself (`ux_intent`, `security_review`,
# `ui_review` have no section).
_GATE_TYPE_STAGE_SECTION: Dict[str, Tuple[str, str]] = {
    gate_type: (stage_key, section or gate_type)
    for stage_key, stage in REQUEST_STAGES.items()
    for (_persona, _kind, gate_type, section, _conditional, _order) in stage["signers"]
    if gate_type
}
def _dossier_feature_spec_packet(conn, org_id: str, dossier: dict) -> Optional[dict]:
    """The dossier's current `feature_spec` packet, or `None` (unit U32) — same
    last-of-list "current" convention `_test_coverage_test_plan`/`_current_packet_version`
    already use; a superseding submission replaces which packet is last, not this read."""
    packets = db.list_packets(
        conn, org_id, subject_type="dossier", subject_id=dossier["id"], type="feature_spec",
    )
    return packets[-1] if packets else None


def _feature_spec_build_task_file(conn, org_id: str, packet_id: str) -> str:
    """The task file text Feature Planning submitted alongside `packet_id` (unit U32,
    VD5) — stashed as `patch_data.task_file_content` on the `feature_spec_build` approval
    that packet opened (`plan_submissions.submit_plan`), since the task file itself has no
    packet or column of its own. Mirrors `plan_submissions._find_feature_spec_build_approval`
    without importing it (that module imports from this one)."""
    for approval in db.list_approvals(conn, org_id):
        if approval["type"] != "feature_spec_build":
            continue
        try:
            data = json.loads(approval.get("patch_data") or "{}")
        except (TypeError, ValueError):
            continue
        if data.get("feature_spec_packet_id") == packet_id:
            return data.get("task_file_content") or ""
    return ""


def section_artifact_ready(stage_key: str, section_or_gate: str, dossier: dict, conn, org_id: str) -> bool:
    """Does this stage section's must-exist artifact (ADR 0216 §2's table) already exist
    (unit U32, spec phase-b/75 VD1)? Called both to refuse a direct-ratify flip (§11/§12,
    no approvals row to withhold) and, via `_require_nonempty_gate_artifact`'s fallthrough,
    to refuse Approve on an approvals-backed section. Triage's two sections and the two
    Design gates already covered by `_require_nonempty_gate_artifact`'s hand-coded checks
    are still true-today no-op branches (VD2, VD4) — Implementation's UI gate no longer is
    (unit U35, spec phase-b/78 VD1: the branch below now reads `pr_url`), and the function
    moves exactly when each named condition first becomes true."""
    if stage_key == "triage":
        return True
    if stage_key == "analysis":  # "12": requirements + acceptance criteria (a required
        # field of the feature_spec packet type, packet_types.py). Unit U34 (ADR 0217 §3,
        # spec phase-b/77 VD6): the field is now genuinely checked, not assumed populated
        # just because the packet exists — an Analysis-phase submission writes it for real
        # (`_run_feature_planning`'s hard-coded `[]` is gone), so a packet with an empty
        # list is not yet ready (correcting phase-b/75's own recorded placeholder, VD1
        # there — not a reopening of that spec).
        packet = _dossier_feature_spec_packet(conn, org_id, dossier)
        return bool(packet and (packet.get("payload_json") or {}).get("acceptance_criteria"))
    if stage_key == "design":
        if section_or_gate == "11":  # spec AND task file (VD5, the one genuinely new check)
            packet = _dossier_feature_spec_packet(conn, org_id, dossier)
            return bool(packet) and bool(_feature_spec_build_task_file(conn, org_id, packet["id"]))
        if section_or_gate in (UX_INTENT_GATE, SECURITY_REVIEW_GATE):
            # unchanged from `_require_nonempty_gate_artifact`'s own hand-coded check on
            # the same dossier-meta origin the gate's frozen patch_data was copied from at
            # open time (never re-checked here — those two branches stay untouched).
            _, meta = split_dossier_claims(dossier.get("claims_json"))
            key = "ux_intent" if section_or_gate == UX_INTENT_GATE else "constraints"
            return bool(meta.get(key))
        return True
    if stage_key == "implementation":  # unit U35 (spec phase-b/78 VD1): the one must-exist
        # check ADR 0216 §2 names for this stage — an actual PR. `ui_review`'s own
        # conditional opening (only on a UI-touching diff) is unrelated and unchanged.
        # ADR 0229 §3: at least one PR link, never a count.
        return bool(request_pr_links(dossier))
    if stage_key == "verification":  # "10": test plan AND results present
        return (
            _test_coverage_test_plan(conn, org_id, dossier) is not None
            and request_build_evidence(conn, org_id, dossier) is not None
        )
    return True


def _newest_stage_gate(approvals: List[dict], dossier: dict, gate_type: str) -> Optional[dict]:
    """The newest row of an approvals-backed stage gate for this dossier, or None.
    `approvals` is `list_approvals`' newest-first list. `ui_review`'s `run_id` is the
    *build* run, not the dossier's `primary_run_id` (`_ui_review_dossier`'s own docstring),
    so it is matched by `patch_data.dossier_id` instead. Spec phase-b/82 (ADR 0220): the
    newest row decides, never "any approved" — a sent-back or re-sign-reopened gate has a
    newer pending/rejected row that must hold the stage."""
    run_id = dossier.get("primary_run_id")
    for a in approvals:
        if a["type"] != gate_type:
            continue
        if gate_type == UI_REVIEW_GATE:
            try:
                data = json.loads(a.get("patch_data") or "{}")
            except (TypeError, ValueError):
                data = {}
            if data.get("dossier_id") == dossier["id"]:
                return a
            continue
        if run_id and a.get("run_id") == run_id:
            return a
    return None


def _stage_gate_approved(approvals: List[dict], dossier: dict, gate_type: str) -> bool:
    """Is the newest row of a section-less stage gate (`ux_intent`, `security_review`,
    `ui_review`) approved for this dossier (unit U32; newest-row rule spec phase-b/82)?"""
    newest = _newest_stage_gate(approvals, dossier, gate_type)
    return bool(newest and newest["status"] == "approved")


def _pending_planning_question_target_stages(conn, org_id: str, dossier_id: str) -> set:
    """Every `target_stage` named by a still-**pending** `planning_question` approval on
    this dossier (unit U36, ADR 0218 §2/§5, VD4) — a resolved (approved/rejected/
    withdrawn) row never contributes, only a pending one. Read fresh each call, never
    cached, mirroring `stage_gate_passed`'s own derived-read discipline."""
    return _pending_question_stages(
        db.find_planning_question_approvals(conn, org_id, dossier_id=dossier_id), dossier_id,
    )


def _pending_question_stages(approvals: List[dict], dossier_id: str) -> set:
    """`_pending_planning_question_target_stages` over an already-read approvals list (spec
    phase-b/82) — so `request_sequence`, which has no connection, reads the same lock."""
    stages: set = set()
    for a in approvals:
        if a["type"] != "planning_question" or a["status"] != "pending":
            continue
        try:
            payload = json.loads(a.get("patch_data") or "{}")
        except (TypeError, ValueError):
            continue
        if payload.get("dossier_id") != dossier_id:
            continue
        for q in payload.get("questions") or []:
            stage = q.get("target_stage")
            if stage:
                stages.add(stage)
    return stages


# spec phase-b/82 (ADR 0220 §3): a stage an answered earlier-stage question sent back for
# re-signing, keyed stage -> the question approval id, held until `resign-pick` has named
# who re-signs. It locks that stage exactly like a pending question does.
RESIGN_PENDING_META_KEY = "resign_pending"
# spec phase-b/82 (ADR 0220 §2, VD5): stages the intake stage path can never drop.
_NEVER_SKIPPED_STAGES = frozenset({"intake", "triage", "release_readiness"})


def _stage_locked(stage_key: str, dossier: dict, approvals: List[dict]) -> bool:
    """unit U36 (ADR 0218 §2/§5, VD4): a pending `planning_question` about this stage or an
    earlier one locks this stage's gate. One guard realizes both "a question about an
    earlier or the live stage locks the live stage" (§2) and "a question about the live
    stage blocks its own gate" (§5). Spec phase-b/82 (ADR 0220 §3): a stage awaiting its
    re-sign pick locks the same way."""
    order = list(REQUEST_STAGES)
    if stage_key not in order:
        return False
    stage_index = order.index(stage_key)
    _, meta = split_dossier_claims(dossier.get("claims_json"))
    locks = _pending_question_stages(approvals, dossier["id"]) | set(meta.get(RESIGN_PENDING_META_KEY) or {})
    return any(s in order and order.index(s) <= stage_index for s in locks)


def _stage_skipped(stage_key: str, dossier: dict) -> bool:
    """Spec phase-b/82 (ADR 0220 §2, VD5): is this stage outside the request's stage path —
    `stage_path.ratified` when the PM edited it at level-1, else the intake pass's
    `.proposed` (ADR 0217 §2)? No path at all (a request older than the intake pass, or an
    empty one) skips nothing. Intake, Triage and Release readiness are never skipped."""
    if stage_key in _NEVER_SKIPPED_STAGES:
        return False
    stage_path = split_dossier_claims(dossier.get("claims_json"))[1].get("stage_path") or {}
    path = stage_path.get("ratified") or stage_path.get("proposed")
    return bool(path) and stage_key not in path


def _stage_signers_passed(stage_key: str, dossier: dict, approvals: List[dict]) -> bool:
    """Every required signer of this stage resolved-approved or ratified (unit U32, ADR 0216
    §4, VD3). Spec phase-b/82 (ADR 0220 §4, VD1): Implementation also needs its must-exist
    artifact, an actual PR, and its `ui_review` passes when the newest row is approved **or
    no row exists** — `cmd_build` opens it only on a UI-touching diff."""
    if stage_key == "implementation" and not request_pr_links(dossier):
        return False
    signers = REQUEST_STAGES[stage_key]["signers"]
    sections = json.loads(dossier.get("sections_json") or "{}")
    ratified = dossier_required_personas(dossier)["ratified"]
    for (persona, _kind, gate_type, section, conditional, _order) in signers:
        if section:
            if sections.get(section) not in _SECTION_RESOLVED_FOR_CLOSE:
                return False
            continue
        # a section-less gate (ux_intent, security_review, ui_review) has nowhere to carry
        # `not_required` — a conditional signer never required for this dossier is
        # satisfied by definition, mirroring the section case's own treatment.
        if conditional and ratified is not None and persona not in ratified:
            continue
        if gate_type == UI_REVIEW_GATE and _newest_stage_gate(approvals, dossier, gate_type) is None:
            continue
        if not _stage_gate_approved(approvals, dossier, gate_type):
            return False
    return True


def stage_gate_passed(
    stage_key: str, dossier: dict, conn, org_id: str, *, approvals: Optional[List[dict]] = None,
) -> bool:
    """Does this stage's gate pass — every required section resolved-approved or ratified
    (unit U32, ADR 0216 §4, VD3)? A derived read, computed fresh each call — no stored
    flag. Layer order is load-bearing: the question lock (unit U36) first, then a skipped
    stage passes (spec phase-b/82), then Release readiness's bespoke branch (unit U35 — its second
    `feature_scope` does not fit the signer tuple; ADR 0230 §1 removed the per-repo merge
    decisions), then the signer loop. `approvals` lets a caller that already read the
    org's approvals pass them in; `request_sequence` reads the same pure helpers, so the
    live stage there and here is one notion (spec phase-b/82 VD2)."""
    if approvals is None:
        approvals = db.list_approvals(conn, org_id)
    if _stage_locked(stage_key, dossier, approvals):
        return False
    if _stage_skipped(stage_key, dossier):
        return True
    if stage_key == "release_readiness":
        # unit U35 (spec phase-b/78 VD3): "decision recorded" (approved or rejected/killed),
        # never a positive-outcome check — a killed feature still closes its request.
        # ADR 0230 §1/§6: only the closing go/no-go; no merge decision, and the advisory
        # PR goal review is never read here.
        run_approvals = [
            a for a in approvals
            if a["run_id"] == dossier.get("primary_run_id") and a["type"] == "feature_scope"
        ]
        # `list_approvals` is newest-first (`ORDER BY created_at DESC`), so the closing
        # gate (opened after the opening one, at close time) is index 0, not 1.
        closing = run_approvals[0] if len(run_approvals) >= 2 else None
        return closing is not None and closing["status"] != "pending"
    return _stage_signers_passed(stage_key, dossier, approvals)


def request_stages_view(dossier: dict, conn, org_id: str) -> list:
    """`REQUEST_STAGES`, served to the SPA (spec phase-b/74 ADR 0216 §1-§2 VD3; `passed`
    added by spec phase-b/75 unit U32 ADR 0216 §4 VD3): one entry per stage,
    `key`/`label`/`gate_question`/`passed` — replaces the SPA's own hardcoded stage
    grouping. Request 04 S7 VD6 (spec phase-b/80): `gate_types` = the stage's section-less
    sign-off gate types, derived from its signer tuples. Spec phase-b/82 (ADR 0220):
    `skipped` = the stage is outside this request's stage path. ADR 0269: `suggested` = the
    intake pass picked it (no proposal yet ⇒ every stage), `fixed` = never skipped (the
    Triage card shows it ticked and locked), and `personas` = the sequenced
    signers whose turn this stage is — the Triage card's stage list and its true "ask N" count."""
    approvals = db.list_approvals(conn, org_id)
    proposed = (split_dossier_claims(dossier.get("claims_json"))[1].get("stage_path") or {}).get("proposed")
    return [
        {
            "key": key, "label": stage["label"], "gate_question": stage["gate_question"],
            "passed": stage_gate_passed(key, dossier, conn, org_id, approvals=approvals),
            "skipped": _stage_skipped(key, dossier),
            "suggested": not proposed or key in proposed,
            "fixed": key in _NEVER_SKIPPED_STAGES,
            "personas": [p for (p, _k, _g, _s, _c, order) in stage["signers"] if order is not None],
            "gate_types": [g for (_p, _k, g, section, _c, _o) in stage["signers"] if g and not section],
        }
        for key, stage in REQUEST_STAGES.items()
    ]


PENDING_STAGE_QUESTIONS_META_KEY = "pending_stage_questions"


def current_live_stage_key(dossier: dict, conn, org_id: str, approvals: Optional[List[dict]] = None) -> str:
    """Unit U36's definition of "live" for routing a question by `target_stage` (ADR 0218
    §2/§5): the earliest `REQUEST_STAGES` key not yet passed. A dossier with every stage
    passed (a fully closed request) reads as its last stage still "live" — there is
    nothing later left to defer a question to. `approvals` lets a caller that already read
    the org's approvals pass them in."""
    if approvals is None:
        approvals = db.list_approvals(conn, org_id)
    for key in REQUEST_STAGES:
        if not stage_gate_passed(key, dossier, conn, org_id, approvals=approvals):
            return key
    return next(reversed(REQUEST_STAGES))


def split_questions_by_target_stage(
    dossier: dict, questions: List[dict], conn, org_id: str,
) -> Tuple[List[dict], Dict[str, List[dict]]]:
    """Every question in `questions` already carries a resolved `target_stage` (task 01).
    Partitions them into `(open_now, deferred)` — `open_now` is "left or live" (§2: a
    question about the live stage or an earlier, already-resolved one opens immediately),
    `deferred` is strictly ahead of the dossier's current live stage, grouped by
    `target_stage` for `queue_pending_stage_questions` to hold (VD3)."""
    order = list(REQUEST_STAGES)
    live_index = order.index(current_live_stage_key(dossier, conn, org_id))
    open_now: List[dict] = []
    deferred: Dict[str, List[dict]] = {}
    for q in questions:
        target = q.get("target_stage")
        idx = order.index(target) if target in order else live_index
        if idx <= live_index:
            open_now.append(q)
        else:
            deferred.setdefault(target, []).append(q)
    return open_now, deferred


def queue_pending_stage_questions(
    conn, org_id: str, dossier_id: str, deferred: Dict[str, List[dict]], *,
    replay_action: Optional[str], replay_argv: Optional[List[str]], stage: str,
    asked_by: Optional[str],
) -> None:
    """Append one `pending_stage_questions[target_stage]` entry per deferred group (VD3) —
    the dossier's existing free-form meta blob, one list per `target_stage` key, each
    entry carrying the full argument tuple `_open_planning_question_gates` needs so
    `flush_pending_stage_questions` can call it directly later, never reconstruct it."""
    if not deferred:
        return
    dossier = db.get_dossier(conn, org_id, dossier_id)
    _, meta = split_dossier_claims((dossier or {}).get("claims_json"))
    queues = dict(meta.get(PENDING_STAGE_QUESTIONS_META_KEY) or {})
    for target_stage, group_questions in deferred.items():
        entry = {
            "questions": group_questions,
            "replay_action": replay_action,
            "replay_argv": list(replay_argv or []),
            "stage": stage,
            "asked_by": asked_by,
        }
        queues[target_stage] = list(queues.get(target_stage) or []) + [entry]
    merge_dossier_meta(conn, org_id, dossier_id, {PENDING_STAGE_QUESTIONS_META_KEY: queues})


def flush_pending_stage_questions(conn, org_id: str, dossier_id: str, target_stage: str) -> None:
    """Open every queued entry for `target_stage` (VD3) — called once `target_stage` goes
    live — then clear it from the queue. `_open_planning_question_gates` is imported
    lazily: `plan_submissions.py` already imports from this module at top level, so a
    top-level import back here would cycle."""
    from agent_monitoring.plan_submissions import _open_planning_question_gates

    dossier = db.get_dossier(conn, org_id, dossier_id)
    _, meta = split_dossier_claims((dossier or {}).get("claims_json"))
    queues = dict(meta.get(PENDING_STAGE_QUESTIONS_META_KEY) or {})
    entries = queues.pop(target_stage, None)
    if not entries:
        return
    for entry in entries:
        _open_planning_question_gates(
            conn, org_id, None, dossier_id, entry["questions"],
            replay_action=entry.get("replay_action"), replay_argv=entry.get("replay_argv") or [],
            stage=entry.get("stage") or "plan", asked_by=entry.get("asked_by"),
        )
    merge_dossier_meta(conn, org_id, dossier_id, {PENDING_STAGE_QUESTIONS_META_KEY: queues})
    # ADR 0246: a flush whose questions were all already answered opens nothing, so no later
    # answer would ever release the run waiting on this stage.
    if target_stage == "analysis":
        _release_held_level_2(conn, org_id, dossier_id)
    elif target_stage == "design":
        _release_held_design_run(conn, org_id, dossier_id)


SPEC_DECISION_ORIGIN = "decisions_required"


def spec_decision_questions(conn, org_id: str, dossier_id: str) -> List[Tuple[dict, dict]]:
    """Every spec-decision question on this request (ADR 0243) as `(question, approval)` —
    the asked ones, any status — plus the still-queued ones as `(question, {})`."""
    out: List[Tuple[dict, dict]] = []
    for a in db.find_planning_question_approvals(conn, org_id, dossier_id=dossier_id):
        for q in json.loads(a.get("patch_data") or "{}").get("questions") or []:
            if q.get("origin") == SPEC_DECISION_ORIGIN:
                out.append((q, a))
    dossier = db.get_dossier(conn, org_id, dossier_id)
    _, meta = split_dossier_claims((dossier or {}).get("claims_json"))
    for entries in (meta.get(PENDING_STAGE_QUESTIONS_META_KEY) or {}).values():
        for entry in entries:
            for q in entry.get("questions") or []:
                if q.get("origin") == SPEC_DECISION_ORIGIN:
                    out.append((q, {}))
    return out


def open_spec_decisions(conn, org_id: str, dossier_id: Optional[str], stage: str) -> List[str]:
    """ADR 0243: the spec's own open decisions for `stage` (`analysis` | `design`) still
    waiting on an answer — pending or queued. Non-empty ⇒ that stage's spec can't be
    signed. No model call."""
    if not dossier_id:
        return []
    return [
        q["question"] for q, a in spec_decision_questions(conn, org_id, dossier_id)
        if q.get("target_stage") == stage and (not a or a["status"] == "pending")
    ]


def open_decisions_refusal(questions: List[str], persona: Optional[str]) -> str:
    return " ".join([personas.refusal_text("open_decisions", persona)] + [f"“{q}”" for q in questions])


def request_section_signers() -> list:
    """The dossier's ratifiable arc42 sections and who signs each, in sign-off order — the
    server's single source (spec phase-b/74, ADR 0216 §1-§2 VD3), replacing `Dossier.tsx`'s
    hardcoded `SECTIONS` persona list. `direct_ratify` is true for a section that ratifies by a
    plain status flip with no approvals row (today: `tech_lead`'s §11, `domain_expert`'s §12) —
    replacing `Dossier.tsx`'s standalone `DIRECT_RATIFY_SECTIONS` set."""
    return [
        {"key": section, "persona": persona, "direct_ratify": kind == "section", "stage": stage_key}
        for stage_key, stage in REQUEST_STAGES.items()
        for (persona, kind, _gate_type, section, _conditional, _order) in stage["signers"]
        if section
    ]


def stored_signoff_order(dossier: Optional[dict]) -> Optional[list]:
    """The finalized sign-off order stored at `open-dossier` time, or None for a request
    submitted before the sequence shipped (grandfathered — ADR 0185 §7)."""
    order = split_dossier_claims((dossier or {}).get("claims_json"))[1].get(SEQUENCE_META_KEY)
    if not isinstance(order, list):
        return None
    # a persona the stored order lacks keeps its default position at the tail, never lost
    return [p for p in order if p in _SEQUENCED_SIGNERS] + [p for p in _SIGNOFF_ORDER if p not in order]


def signoff_order_pending(dossier: Optional[dict]) -> bool:
    """True while `open-dossier`'s LLM ordering pass is still in flight for this request —
    `primary_run_id` has already landed (so scope *looks* decidable) but `sequence` has not.
    `_compute_and_store_signoff_order` sets `sequence_pending` the instant it starts and
    clears it in the same write as `sequence`, so a **legacy** dossier (never ran that pass,
    ADR 0185 §7) never sets the flag and this returns False for it, same as always. Closes
    the race that let dossier 1d2139ff-a859-48db-a5f0-527be1ff0f93 open every persona gate at
    once: scope approved before the order landed, so `_open_ratified_persona_gates` mistook a
    genuinely sequenced request for a legacy one."""
    meta = split_dossier_claims((dossier or {}).get("claims_json"))[1]
    return bool(meta.get("sequence_pending")) and meta.get(SEQUENCE_META_KEY) is None


def required_personas_pending(dossier: Optional[dict]) -> bool:
    """True while `open-dossier`'s required-persona LLM pass is still in flight — same shape
    and same race as `signoff_order_pending`, one step earlier in the pipeline
    (`_compute_and_store_required_personas` runs before `_compute_and_store_signoff_order`).
    Without this, approving scope while `required_personas` meta is still unset ratifies with
    an empty/wrong persona set — observed by the owner as "Approve scope · ask 0 people" on
    the level-1 screen, before the suggestion had landed."""
    meta = split_dossier_claims((dossier or {}).get("claims_json"))[1]
    return bool(meta.get("required_personas_pending")) and meta.get("required_personas") is None


def _dossier_level_1(approvals: List[dict], dossier_id: str) -> Optional[dict]:
    return next(
        (a for a in approvals
         if a["type"] == "level_1_decision"
         and (json.loads(a.get("patch_data") or "{}").get("dossier_id") == dossier_id)),
        None,  # `list_approvals` is newest first
    )


def request_sequence(dossier: dict, approvals: List[dict]) -> dict:
    """Which step of this request is live, and what is ahead (spec phase-b/57, ADR 0185 §1).

    `approvals` is the org's approvals (tenant-filtered by the caller). Returns
    `{"sequenced", "steps", "live", "live_steps", "live_stage"}`. A step is
    `resolved | live | upcoming | skipped`. Spec phase-b/82 (ADR 0216 §4, ADR 0220 §1): turns
    follow the stages — `live_stage` is the first stage (after Intake) not passed, by the
    same pure helpers `stage_gate_passed` reads; `live_steps` is every unresolved in-play
    signer of it (several at once, any order); `live` is the first of them, kept for readers
    that only ask "is anything live". An upcoming step's `waiting_for` is the live stage key
    (or `level_1`). A dossier with no stored order is **legacy** (`sequenced: False`,
    `steps: []`): every open gate is visible, nothing is enforced, and `live` is the first
    open item exactly as the Sessions list always derived it (VD6: legacy is unchanged)."""
    claims, _meta = split_dossier_claims(dossier.get("claims_json"))
    sections = json.loads(dossier.get("sections_json") or "{}")
    dossier_id = dossier["id"]
    level_1 = _dossier_level_1(approvals, dossier_id)
    scope_done = bool(level_1 and level_1["status"] == "approved")
    gates = [a for a in approvals if dossier.get("primary_run_id") and a.get("run_id") == dossier["primary_run_id"]]
    order = stored_signoff_order(dossier)

    if order is None:  # legacy: the first open item, in the pre-sequence order
        live = None
        if not (level_1 and level_1["status"] == "pending") and scope_done:
            for key in _REQUEST_SIGNOFF_SECTIONS:
                p = _LEGACY_SECTION_PERSONA[key]
                if key in ("11", "12"):
                    open_item, who = sections.get(key) == "pending_review", [claims.get(p)]
                else:
                    gate = next((g for g in gates if _LEGACY_GATE_SECTION.get(g["type"]) == key and g["status"] == "pending"), None)
                    open_item, who = gate is not None, [gate.get("assigned_to") if gate else None, claims.get(p)]
                if open_item:
                    live = {"key": p, "persona": p, "kind": "legacy", "state": "live", "user_ids": who}
                    break
        return {"sequenced": False, "steps": [], "live": live,
                "live_steps": [live] if live else [], "live_stage": None}

    rp = dossier_required_personas(dossier)
    ratified = rp["ratified"]
    if ratified is None:  # level-1 not ratified yet: the proposed set is what is ahead
        in_play = {e["persona"] for e in rp["proposed"] if e.get("persona")}
    else:
        in_play = set(ratified)
    level_1_resolved = ratified is not None or scope_done
    steps = [{
        "key": "level_1", "persona": LEVEL_1_DECISION_PERSONA, "kind": "level_1",
        "state": "resolved" if level_1_resolved else "live",
        "user_ids": [(level_1 or {}).get("assigned_to") or claims.get(LEVEL_1_DECISION_PERSONA)],
    }]
    live_steps = [] if level_1_resolved else [steps[0]]
    # spec phase-b/82 (ADR 0216 §4, ADR 0220 §1): stages hand out turns — walk the stages top
    # to bottom; the first one not passed is live, and every unresolved in-play signer of it
    # is live at once, in any order. The stored order is only the "sequenced" flag now.
    live_stage: Optional[str] = None
    for stage_key, stage in REQUEST_STAGES.items():
        if stage_key == "intake":
            continue
        skipped = _stage_skipped(stage_key, dossier)
        if level_1_resolved and live_stage is None and not skipped:
            if stage_key == "release_readiness" or _stage_locked(stage_key, dossier, approvals) \
                    or not _stage_signers_passed(stage_key, dossier, approvals):
                live_stage = stage_key
            is_live_stage = live_stage == stage_key
        else:
            is_live_stage = False
        for (persona, kind, gate_type, section, _conditional, _order) in stage["signers"]:
            if _order is None or persona not in in_play:
                continue
            if ratified is not None and persona not in ratified:
                continue
            gate = next((g for g in gates if g["type"] == gate_type and g["status"] == "pending"), None) if gate_type else None
            step = {
                "key": persona, "persona": persona, "kind": kind, "stage": stage_key,
                "user_ids": [gate.get("assigned_to") if gate else None, claims.get(persona)],
                "waiting_for": None,
            }
            if section:
                resolved = sections.get(section) in _SECTION_RESOLVED_FOR_CLOSE
            else:
                resolved = _stage_gate_approved(approvals, dossier, gate_type)
            if skipped:
                step["state"] = "skipped"
            elif resolved:
                step["state"] = "resolved"
            elif is_live_stage:
                step["state"] = "live"
                live_steps.append(step)
            else:
                step["state"] = "upcoming"
                step["waiting_for"] = live_stage if level_1_resolved else "level_1"
            steps.append(step)
    # a not-ratified persona is skipped, never a turn (ADR 0185 §4) — shown so the page can say so
    if ratified is not None:
        for persona in _SIGNOFF_ORDER:
            if persona not in ratified:
                steps.append({"key": persona, "persona": persona, "kind": _SEQUENCED_SIGNERS[persona][0],
                              "stage": STAGE_OF_PERSONA[persona],
                              "state": "skipped", "user_ids": [], "waiting_for": None})
    return {
        "sequenced": True, "steps": steps,
        "live": live_steps[0] if live_steps else None,
        "live_steps": live_steps, "live_stage": live_stage,
    }


# unit U40 (ADR 0222): job actions that carry a dossier's id directly in their argv.
_DOSSIER_ARGV_JOB_ACTIONS = ("open-dossier", "plan", "qe-draft", "qa-check")


def _job_argv_value(job: dict, flag: str) -> Optional[str]:
    try:
        argv = json.loads(job.get("args_json") or "{}").get("argv") or []
    except (TypeError, ValueError):
        return None
    if flag not in argv:
        return None
    idx = argv.index(flag)
    return argv[idx + 1] if idx + 1 < len(argv) else None


def _running_job_for_dossier(conn, org_id: str, dossier_id: str) -> Optional[dict]:
    """unit U40 (ADR 0222): a queued or running job that would still change this request's
    state — the class of "background processing" the owner saw a button live through
    (statement #64). `open-dossier`/`plan`/`qe-draft`/`qa-check` carry `--dossier-id`
    directly; `level-2` names only a handoff packet, resolved through that packet's own
    dossier row. `None` for a dossier with nothing in flight."""
    for status in ("queued", "running"):
        for job in db.list_jobs(conn, org_id, status=status):
            if job["action"] in _DOSSIER_ARGV_JOB_ACTIONS:
                if _job_argv_value(job, "--dossier-id") == dossier_id:
                    return job
            elif job["action"] == "level-2":
                packet_id = _job_argv_value(job, "--handoff-packet-id")
                packet = db.get_packet(conn, org_id, packet_id) if packet_id else None
                if packet and packet.get("subject_type") == "dossier" and packet.get("subject_id") == dossier_id:
                    return job
    return None


def _next_action_item_for_persona(dossier: dict, approvals: List[dict], persona: str) -> Optional[dict]:
    """The one open item `persona`'s sequenced step (ADR 0185/0220) actually stands for —
    a section sign-off (`_SEQUENCED_SIGNERS`' `section`) or a section-less gate's pending
    approval row. `None` when the step is marked live but nothing has opened yet (a
    conditional gate not yet created) — `compute_request_action_state` then waits rather
    than guessing."""
    kind, gate_type, section = _SEQUENCED_SIGNERS.get(persona, (None, None, None))
    if section:
        return {"item_id": f"section-{section}", "kind": "signoff", "persona": persona, "stage_key": STAGE_OF_PERSONA.get(persona), "section_or_gate": section}
    if gate_type:
        gate = next((a for a in approvals if a["type"] == gate_type and a["status"] == "pending"), None)
        if gate is None:
            return None
        return {"item_id": gate["id"], "kind": "question", "persona": persona, "stage_key": STAGE_OF_PERSONA.get(persona), "section_or_gate": gate_type}
    return None


def compute_request_action_state(dossier: dict, approvals: List[dict], conn, org_id: str) -> Tuple[Optional[dict], Optional[dict]]:
    """unit U40 (ADR 0222): the one item on this request that may ever be clickable, and why
    every other pending item waits. Never more than one, by the owner's explicit ruling
    (request 04 statement #64/#66) — including within a single live stage that has more
    than one required signer (ADR 0220 §1's "several at once" is narrowed here to "several
    at once in the DB, at most one ever offered to click"), broken by the same `_order` the
    onboarding pass already assigns each sequenced signer (`_SIGNOFF_ORDER`).

    Returns `(next_action, waiting)` — exactly one is non-`None`, or both are `None` when
    there is nothing pending at all. `next_action` is `{"item_id", "kind"}`. `waiting` is
    `{"item_id", "reason_code", ...}` — `reason_code` one of `job_running` (a queued/running
    job on this dossier) or `artifact_missing` (the server's own ratify guard, unchanged).
    `waiting` only ever names the one candidate, so an item in a stage the request hasn't
    reached is never it — the client words that item's wait from the served `stages`
    (`requestFlow.ts`, `WAITING_REASON.notLiveYet`)."""
    dossier_id = dossier["id"]
    pending_l1 = next(
        (a for a in approvals if a["type"] == LEVEL_1_DECISION_GATE and a["status"] == "pending"
         and json.loads(a.get("patch_data") or "{}").get("dossier_id") == dossier_id),
        None,
    )
    candidate: Optional[dict] = None
    if pending_l1:
        candidate = {"item_id": pending_l1["id"], "kind": "level_1_decision", "persona": None, "stage_key": None, "section_or_gate": None}
    else:
        seq = request_sequence(dossier, approvals)
        live_stage = seq["live_stage"]
        if live_stage is not None:
            # ADR 0218 §2/§5: a pending question about the live (or an earlier, still-open)
            # stage locks it and goes first — the signer waits on the answer, not the
            # reverse. ADR 0222 §2: among several pending stage questions, the one offered
            # is the ratified sequence's first signer, not the newest row (`list_approvals`
            # orders `created_at DESC`, which is recency, not sign-off order). ADR 0242: an
            # earlier stage's question (intake included — `live_stage` is never `intake`)
            # is offered too, earliest stage first, so its persona is never out of turn.
            order = list(REQUEST_STAGES)
            live_index = order.index(live_stage)

            def _earliest_stage(a: dict) -> Optional[int]:
                idx = [
                    order.index(q.get("target_stage"))
                    for q in (json.loads(a.get("patch_data") or "{}").get("questions") or [])
                    if q.get("target_stage") in order and order.index(q.get("target_stage")) <= live_index
                ]
                return min(idx) if idx else None

            stage_questions = sorted(
                (a for a in approvals if a["type"] == "planning_question" and a["status"] == "pending"
                 and json.loads(a.get("patch_data") or "{}").get("dossier_id") == dossier_id
                 and _earliest_stage(a) is not None),
                key=lambda a: (_earliest_stage(a), _signoff_rank(a.get("persona")), a["created_at"]),
            )
            stage_question = stage_questions[0] if stage_questions else None
            if stage_question:
                candidate = {"item_id": stage_question["id"], "kind": "question", "persona": stage_question.get("persona"), "stage_key": live_stage, "section_or_gate": None}
            else:
                live_steps = sorted(seq["live_steps"], key=lambda s: _signoff_rank(s["persona"]))
                for step in live_steps:
                    candidate = _next_action_item_for_persona(dossier, approvals, step["persona"])
                    if candidate is not None:
                        break
                # ADR 0094 §7 / ADR 0230 §6: Release readiness has no signer tuple
                # (`signers: []`), so the loop above never names its one sign-off — the
                # closing go/no-go. By this stage the opening `feature_scope` is resolved, so
                # a pending one on the run is the closing gate. It shows as the §01 item
                # (`_expected_next_action_id`); no artifact check — the PR goal review is
                # advisory and never holds the close.
                if candidate is None and live_stage == "release_readiness":
                    closing = next(
                        (a for a in approvals if a["type"] == "feature_scope" and a["status"] == "pending"
                         and dossier.get("primary_run_id") and a.get("run_id") == dossier["primary_run_id"]),
                        None,
                    )
                    if closing:
                        candidate = {"item_id": "section-01", "kind": "signoff", "persona": closing.get("persona"), "stage_key": live_stage, "section_or_gate": None}
        elif seq["live"] is not None:  # legacy (unsequenced) request — already one item
            legacy = seq["live"]
            candidate = _next_action_item_for_persona(dossier, approvals, legacy["persona"]) or {
                "item_id": f"section-{legacy['persona']}", "kind": "signoff", "persona": legacy["persona"],
                "stage_key": None, "section_or_gate": None,
            }

    if candidate is None and not pending_l1:
        # ADR 0245: with every earlier signer done, a pending "mark ready to build"
        # (`feature_spec_build`) is the one open item — it has no persona step of its own,
        # so nothing above can name it. Only once the request has reached implementation
        # (or has no live stage), never ahead of an unsigned design sign-off.
        if request_sequence(dossier, approvals)["live_stage"] in (None, "implementation"):
            build = next(
                (a for a in approvals if a["type"] == "feature_spec_build" and a["status"] == "pending"
                 and (_gate_dossier(conn, a, org_id) or {}).get("id") == dossier_id),
                None,
            )
            if build:
                candidate = {"item_id": build["id"], "kind": "build", "persona": "tech_lead", "stage_key": None, "section_or_gate": None}

    if candidate is None:
        return None, None

    running_job = _running_job_for_dossier(conn, org_id, dossier_id)
    if running_job:
        return None, {"item_id": candidate["item_id"], "reason_code": "job_running", "job_kind": running_job["action"]}

    stage_key, section_or_gate = candidate.get("stage_key"), candidate.get("section_or_gate")
    if candidate["kind"] != "level_1_decision" and stage_key and section_or_gate:
        if not section_artifact_ready(stage_key, section_or_gate, dossier, conn, org_id):
            return None, {"item_id": candidate["item_id"], "reason_code": "artifact_missing", "section": section_or_gate}

    return {"item_id": candidate["item_id"], "kind": candidate["kind"]}, None


def _signoff_rank(persona: Optional[str]) -> int:
    try:
        return _SIGNOFF_ORDER.index(persona) if persona else len(_SIGNOFF_ORDER)
    except ValueError:
        return len(_SIGNOFF_ORDER)


def request_summary(dossier: dict, approvals: List[dict]) -> dict:
    """One request as the Sessions list shows it: heading, kind, stage and who it waits on.
    `approvals` is the org's approvals (already tenant-filtered by the caller). "Who it waits
    on" is `request_sequence`'s live steps — the one source (spec phase-b/57). Spec
    phase-b/82 (ADR 0220 §1): several signers can be live at once, so `waiting_on` carries
    `personas` (every live signer) and `user_ids` is their union; `persona` stays the first."""
    claims, _meta = split_dossier_claims(dossier.get("claims_json"))
    sections = json.loads(dossier.get("sections_json") or "{}")
    dossier_id = dossier["id"]
    level_1 = _dossier_level_1(approvals, dossier_id)
    closed = dossier.get("status") == "closed"
    scope_done = bool(level_1 and level_1["status"] == "approved")
    signed = sum(1 for k in _REQUEST_SIGNOFF_SECTIONS if sections.get(k) == "ratified")

    if closed:
        stage = "closed"
    elif request_pr_links(dossier):
        stage = "built"
    elif scope_done:
        stage = "signoffs"
    elif level_1:
        stage = "scope"
    else:
        stage = "request"

    waiting = None
    note = None
    if not closed:
        personas, user_ids = ["product_manager"], []
        if level_1 and level_1["status"] == "pending":
            user_ids = [level_1.get("assigned_to") or claims.get("product_manager")]
        else:
            if level_1 and not scope_done:
                note = "Sent back"
            live_steps = request_sequence(dossier, approvals)["live_steps"]
            if scope_done and live_steps:
                personas = [s["persona"] for s in live_steps]
                user_ids = [u for s in live_steps for u in s["user_ids"]]
            elif not scope_done:
                user_ids = [claims.get("product_manager")]
        waiting = {
            "persona": personas[0], "personas": personas,
            "user_ids": [u for u in dict.fromkeys(user_ids) if u],
        }

    return {
        "dossier_id": dossier_id,
        "heading": request_heading.heading_for(dossier),
        "heading_error": dossier_heading_error(dossier),
        "work_kind": dossier.get("work_kind"),
        "kind_label": request_heading.kind_label(dossier.get("work_kind")),
        "status": dossier.get("status"),
        "stage": stage,
        "signed": signed,
        "signed_of": len(_REQUEST_SIGNOFF_SECTIONS),
        "note": note,
        "waiting_on": waiting,
    }


def dossier_persona_claims(dossier: Optional[dict]) -> dict:
    """The `{persona: user_id}` claim map for a dossier, meta key removed (unit D10)."""
    return split_dossier_claims((dossier or {}).get("claims_json"))[0]


def dossier_required_personas(dossier: Optional[dict]) -> dict:
    """The computed/ratified required-persona record (unit D10, ADR 0100 §3). `proposed`
    is what `compute_required_personas` returned; `ratified` is the architect's set at the
    level-1 gate (`None` until level-1 approves)."""
    rp = split_dossier_claims((dossier or {}).get("claims_json"))[1].get("required_personas") or {}
    return {
        "proposed": rp.get("proposed") or [],
        "over_inclusive": bool(rp.get("over_inclusive")),
        "over_inclusive_note": rp.get("over_inclusive_note"),
        "suggestion_error": rp.get("suggestion_error"),
        "ratified": rp.get("ratified"),
        "ratified_at": rp.get("ratified_at"),
        "history": rp.get("history") or [],
    }


def persona_packet_type_map() -> dict:
    """Ratified-persona key → the packet type that persona produces, **derived from the
    frozen registry** (unit D13, ADR 0103 §1, spec phase-d/22 `tasks/01` Step 1).

    The mapping is `{spec.producer_persona_or_agent: type}` for every entry in
    `packet_types.PACKET_TYPES` whose producer is a persona in the dossier / org
    vocabulary. `feature_spec` is produced by the `feature_planning` **agent**, not a
    persona slot, so it is absent here and stays unconditional on `cmd_build`
    (spec Review Note 5). A seventh packet type needs no edit to a second list — this
    is the one derivation for packet types.

    **A renamed or added persona likewise needs no edit to a second list, as of unit
    D15** (ADR 0104 §7, spec phase-d/23 `tasks/01`): `DOSSIER_PERSONAS` and
    `ALLOWED_ORG_PERSONAS` are themselves derived from the one authored roster,
    `agent_monitoring.personas.PERSONAS`, so `known` below is already free of a second
    persona list. Before this task that claim was true of packet types only — the four
    hand-written, disagreeing persona lists this docstring used to gloss over are what
    D15 collapsed.
    """
    from agent_monitoring import packet_types

    known = set(DOSSIER_PERSONAS) | set(ALLOWED_ORG_PERSONAS)
    return {
        spec.producer_persona_or_agent: ptype
        for ptype, spec in packet_types.PACKET_TYPES.items()
        if spec.producer_persona_or_agent in known
    }


def ratifiable_personas() -> set:
    """The personas a ratified set may name — **one vocabulary, used by both the
    signer-edited path and the computed-set default** (`_approve_level_1_decision`).

    A persona belongs here when ratifying it opens a persona gate
    (`RATIFIED_PERSONA_APPROVAL_GATE`) or flips a dossier section
    (`RATIFIED_PERSONA_SECTION_FLIP`) — the six the SPA's level-1 checkbox list already
    offers. Before 2026-09-18 only the *edited* path filtered on this; the default path
    stored the computed set unfiltered, so whether `architect`/`sre_ops`/`product_manager`
    survived depended on whether the signer happened to touch the list.

    **Deliberately NOT keyed on `persona_packet_type_map()`** (owner's call, 2026-09-18):
    `architect` owes `repo_handoff` and `sre_ops` owes `deployment_view`, so a wider
    vocabulary would make `_admit_ratified_set` demand those at `plan`/`build` Step 0.
    `repo_handoff` is cut and signed by `_approve_level_1_decision` itself, so requiring it
    is a check that satisfies itself; `deployment_view` needs an Infrastructure cloud audit
    and would block the feature flow until one ran or a human declared the packet absent.
    Neither persona is offered by any screen today. A real Architect sign-off is its own
    unit, not a side effect of this vocabulary.

    `product_manager` carries no gate, no section and no packet type — ratifying it is a
    no-op in every direction (the PM's own step is the level-1 gate itself, ADR 0151 §1)."""
    return set(RATIFIED_PERSONA_APPROVAL_GATE) | set(RATIFIED_PERSONA_SECTION_FLIP)


# ADR 0225 §2: a persona whose contribution is a sign-off step (the Business Stakeholder's
# `feature_scope`, the UX Designer's `ux_intent` gate) owes no packet — the hosted flow
# never mints one, so owing it refused every Design/Build run. The types stay registered.
SIGNOFF_SATISFIED_PACKET_TYPES = ("feature_intent", "ux_intent")


def required_packet_types_for_personas(personas) -> list:
    """The packet types a ratified persona set owes, in `PACKET_TYPES` declaration order
    (a stable order for the admission loop — ADR 0103 §1). Personas that owe no packet
    type contribute nothing, and neither do the sign-off-satisfied types (ADR 0225)."""
    from agent_monitoring import packet_types

    mapping = persona_packet_type_map()
    want = {
        mapping[p] for p in (personas or [])
        if p in mapping and mapping[p] not in SIGNOFF_SATISFIED_PACKET_TYPES
    }
    return [t for t in packet_types.PACKET_TYPES if t in want]


def merge_dossier_meta(conn, org_id: str, dossier_id: str, meta_patch: dict) -> None:
    """Merge `meta_patch` into the dossier's reserved meta object inside `claims_json`,
    leaving the `{persona: user_id}` entries untouched (unit D10, ADR 0100 §3)."""
    dossier = db.get_dossier(conn, org_id, dossier_id)
    if not dossier:
        return
    raw = json.loads(dossier["claims_json"] or "{}")
    meta = dict(raw.get(DOSSIER_META_CLAIMS_KEY) or {})
    meta.update(meta_patch)
    raw[DOSSIER_META_CLAIMS_KEY] = meta
    db.update_dossier_claims(conn, org_id, dossier_id, raw)


def store_dossier_proposed_personas(
    conn, org_id: str, dossier_id: str, *, proposed, over_inclusive, over_inclusive_note,
    suggestion_error: Optional[str] = None,
) -> None:
    """Store what `ProductUnderstandingAgent.compute_required_personas` returned, from the
    `open-dossier` runtime job (unit D10, ADR 0100 §1). The architect ratifies it at the
    existing `level_1_decision` gate — this never opens a gate itself (Review Note 7)."""
    dossier = db.get_dossier(conn, org_id, dossier_id)
    existing = split_dossier_claims((dossier or {}).get("claims_json"))[1].get("required_personas") or {}
    merge_dossier_meta(conn, org_id, dossier_id, {
        "required_personas": {
            **existing,
            "proposed": list(proposed or []),
            "over_inclusive": bool(over_inclusive),
            "over_inclusive_note": over_inclusive_note,
            "suggestion_error": suggestion_error,
        },
        # clears the flag `open-dossier` set before this pass started (ADR 0185 §2 amendment)
        # — always reached, success or fail-open, so this can never stay stuck pending.
        "required_personas_pending": False,
    })


def repo_connection_name(connection: dict) -> str:
    """A connection's name is `owner/name` — the last two path segments of its `remote_url`,
    trailing `/` and `.git` stripped (spec phase-b/90 VD4). Segments are split on `/` and
    `:` so an scp-style URL works; any userinfo sits before the host, never in the last two
    segments, so a URL credential cannot reach the prompt or the card (unit X3, ADR 0070)."""
    url = str((connection or {}).get("remote_url") or "").strip().rstrip("/").removesuffix(".git")
    parts = [s for s in url.replace(":", "/").split("/") if s]
    return "/".join(parts[-2:])


def match_brief_repos(connections: List[dict], names: List[str]) -> Tuple[List[str], List[str]]:
    """The one matcher from the brief's repo names to connection ids (spec phase-b/90 VD4):
    exact, case-insensitive, whole string against `repo_connection_name`. A name matching no
    connection, or matching two, goes to `unmatched` — no substring, prefix or fuzzy match.
    Returns `(connection ids, unmatched names)`, order kept, names deduplicated."""
    by_name: Dict[str, List[str]] = {}
    for c in connections:
        by_name.setdefault(repo_connection_name(c).lower(), []).append(c["id"])
    ids: List[str] = []
    unmatched: List[str] = []
    seen: set = set()
    for raw in names or []:
        name = str(raw).strip()
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        hit = by_name.get(name.lower()) or []
        if len(hit) == 1:
            ids.append(hit[0])
        else:
            unmatched.append(name)
    return ids, unmatched


def open_level_1_for_dossier(conn, org_id: str, dossier_id: str) -> str:
    """The one path that opens a `level_1_decision` gate (spec phase-b/54, ADR 0182 §1) —
    called by the intake route at submission and by the re-open route. The join's
    `feature_description` is the dossier's stored `request_text`, never a caller field.
    `required_personas.proposed` is legitimately empty at submission; the `open-dossier`
    job refreshes it while the gate is pending. Returns the new approval id."""
    from agent_monitoring import level_1

    dossier = db.get_dossier(conn, org_id, dossier_id)
    if not dossier:
        raise HTTPException(status_code=404, detail="Dossier not found")
    dispatch = level_1.compute_level_1_dispatch(
        conn, org_id, dossier["product_id"], dossier.get("request_text") or ""
    )
    # unit D10 (ADR 0100 §3): carry the persona set the `open-dossier` job computed (class-A
    # LLM, runtime) into the dispatch the architect ratifies. This join is LLM-free (ADR 0015).
    rp = dossier_required_personas(dossier)
    dispatch["required_personas"] = {
        "proposed": rp["proposed"],
        "over_inclusive": rp["over_inclusive"],
        "over_inclusive_note": rp["over_inclusive_note"],
        "suggestion_error": rp["suggestion_error"],
        "previously_ratified": rp["ratified"],
    }
    # unit D15 (ADR 0104 §3/§5): the write-up IS the level-1 approval — carry the
    # requester's own text, kind and identity onto the dispatch the signer ratifies from.
    dispatch["request_text"] = dossier.get("request_text")
    dispatch["work_kind"] = dossier.get("work_kind")
    dispatch["requested_by"] = dossier.get("requested_by")
    claims = json.loads(dossier["claims_json"] or "{}")
    # spec phase-b/90 VD10: a re-opened gate gets the stored brief's repos (the job does not
    # run again). Read here, never in the join (VD2). No brief ⇒ neither key is written.
    brief = db.get_dossier_feature_brief(conn, org_id, dossier_id)
    brief_repos = brief_repos_unmatched = None
    if brief:
        brief_repos, brief_repos_unmatched = match_brief_repos(
            db.list_repo_connections(conn, org_id), (brief.get("touches") or {}).get("repos") or []
        )
    return db.create_level_1_decision_approval(
        conn,
        org_id,
        dossier_id=dossier_id,
        dispatch=dispatch,
        persona=LEVEL_1_DECISION_PERSONA,
        assigned_to=claims.get(LEVEL_1_DECISION_PERSONA),
        brief_repos=brief_repos,
        brief_repos_unmatched=brief_repos_unmatched,
    )


def _record_work_kind_correction(conn, org_id: str, dossier: dict, new_kind: str, resolved_by: str) -> None:
    """unit D15 (ADR 0104 §5, spec phase-d/23 `tasks/03` step 7): the level-1 signer
    corrected the requester's kind. Writes the new value onto `dossiers.work_kind`
    directly (no recomputation, ADR 0015) and records the prior value — the same shape
    the ratified persona set's `history` already uses for a superseding level-1."""
    prior = dossier.get("work_kind")
    existing = split_dossier_claims(dossier.get("claims_json"))[1].get("work_kind") or {}
    history = list(existing.get("history") or [])
    history.append({
        "from": prior,
        "corrected_by": resolved_by,
        "corrected_at": datetime.now(timezone.utc).isoformat(),
    })
    merge_dossier_meta(conn, org_id, dossier["id"], {"work_kind": {"history": history}})
    db.update_dossier_work_kind(conn, org_id, dossier["id"], new_kind)
    # Spec phase-b/55 (ADR 0183, Review Note 4): the heading's prefix follows the corrected kind.
    if dossier.get("title"):
        db.set_dossier_title(conn, org_id, dossier["id"], request_heading.with_kind_prefix(dossier["title"], new_kind))

# unit D8 (ADR 0092 §5): the accountable persona per arc42 section, transcribed from
# spec-ontology.md § Section ownership. `api_open_section_ratification` validates
# `body.persona` against this — the route validated nothing before (ADR 0092 §5 "one
# latent hole is closed while we are here"). This is a vocabulary check only; it does
# **not** touch `_require_section_ratification_approver`, which keeps its `sre_ops`-only
# resolve gate and its no-op for every other persona (self-service, as D1 built it).
SECTION_ACCOUNTABLE_PERSONA = {
    "01": "product_manager",
    "02": "architect",
    "03": "product_manager",
    "04": "architect",
    "05": "architect",
    "06": "architect",
    "07": "sre_ops",
    "08": "architect",
    "09": "architect",
    "10": "qa_test_owner",
    "11": "tech_lead",
    "12": "domain_expert",
}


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
    raise DossierGateForbidden(personas.refusal_text("not_yours", persona))


def _require_level_1_eligible_or_substitute(conn, dossier: dict, identity: Identity) -> None:
    """unit D15 (ADR 0104 §5, VD7/VD8, spec phase-d/23 `tasks/03`): the level-1 gate is
    resolvable by any ONE of `LEVEL_1_ELIGIBLE_PERSONAS` (since ADR 0151 §1, the
    `product_manager` alone), plus the org admin as substitute (ADR 0045 §5, tier 1b) — never all of
    them at once, which would be four mandatory stops wearing one name and would defeat
    VD5. **Deliberately scoped to `level_1_decision` alone**: `_require_assigned_or_substitute`
    above is the single-slot check `feature_scope`, `feature_spec`, `test_coverage` and
    `ux_intent` all share, and widening it in place would make each of those resolvable by
    three personas too — silently deleting ADR 0100's whole point (Review Note 3)."""
    if identity is None:
        raise DossierGateForbidden("No acting identity for this dossier gate")
    claims = json.loads(dossier["claims_json"] or "{}")
    if identity.user_id and any(
        claims.get(persona) == identity.user_id for persona in LEVEL_1_ELIGIBLE_PERSONAS
    ):
        return
    if identity.user_id and db.get_org_role(conn, identity.org_id, identity.user_id) == "admin":
        return
    raise DossierGateForbidden(personas.refusal_text("level1_not_eligible", None))


def _require_not_requester(dossier: dict, identity: Identity) -> None:
    """unit D15 (ADR 0104 §5, VD8): the human who raised this work request may not
    resolve their own level-1 decision — same shape as the existing self-raise refusal on
    urgency (`403 "Urgency is raised by another stakeholder, not the item's assignee"`,
    `api_raise_urgency`). **An admin acting as substitute is still refused if they are the
    requester** — substitution covers "nobody eligible is available", not "I approve my
    own work" (ADR 0104 §5). A pre-D15 dossier has no `requested_by` and is never
    refused here."""
    requested_by = dossier.get("requested_by")
    if not requested_by:
        return
    acting_as = identity.email or identity.user_id if identity else None
    if acting_as and acting_as == requested_by:
        raise DossierGateForbidden(personas.refusal_text("level1_requester", None))


# unit R7 (ADR 0063): org-scoped persona slots, first `sre_ops` alone. ADR 0151 §2 (spec
# phase-d/30 VD3): a gate with no dossier resolves its owner through this slot, so the
# Tech Lead, PM and Architect get one too. An explicit tuple, not the roster's `scope`
# field — those three stay dossier-scoped personas as well. No migration:
# `org_personas.persona` is untyped `Text`.
ALLOWED_ORG_PERSONAS = ("sre_ops", "tech_lead", "product_manager", "architect")
CLOUD_CHANGE_GATE_TYPE = "cloud_change"

# ADR 0151 §1 (spec phase-d/30 VD1): the fixed owner of each gate that had no persona
# check. `planning_question` (its tagged persona) and `section_ratification` (the
# section's accountable persona) are resolved per approval in `_gate_owner_persona`.
GATE_OWNER_PERSONA = {
    "feature_spec_build": "tech_lead",
    "feature_build_pr": "tech_lead",
    "code_correction_patch": "tech_lead",
    "policy_guardrail": "tech_lead",
    "policy_guardrail_pr": "tech_lead",
    "pr_review": "tech_lead",
    PROFILE_RATIFICATION_GATE: "product_manager",
}

DECISION_TOKEN_REFUSED = "Decisions are made in the app, not with an API token (ADR 0151 §4)"


def _gate_dossier(conn, approval: dict, org_id: str) -> Optional[dict]:
    """The dossier a gate belongs to, or `None` (ADR 0151 §2). Tried in order: a
    `dossier_id` on `patch_data` (`planning_question`, `ui_review`); the subject of the
    `feature_spec` packet a `feature_spec_build` carries; the run's recorded
    `runs.dossier_id` (a native run, ADR 0107); the dossier whose primary run it is."""
    try:
        data = json.loads(approval.get("patch_data") or "{}")
    except (TypeError, ValueError):
        data = {}
    if isinstance(data, dict):
        if data.get("dossier_id"):
            return db.get_dossier(conn, org_id, data["dossier_id"])
        if data.get("feature_spec_packet_id"):
            packet = db.get_packet(conn, org_id, data["feature_spec_packet_id"])
            if packet and packet.get("subject_type") == "dossier":
                return db.get_dossier(conn, org_id, packet["subject_id"])
    run_id = approval.get("run_id")
    if not run_id:
        return None
    run = db.get_run(conn, org_id, run_id)
    if run and run.get("dossier_id"):
        return db.get_dossier(conn, org_id, run["dossier_id"])
    return db.get_dossier_by_run_id(conn, org_id, run_id)


def prose_diff(snap_text: str, snap_version, current_text: str, current_version) -> str:
    """Unified diff of a signed section snapshot against its current text — shared by the
    staleness delta route and the dossier read (spec phase-b/58, ADR 0187 §2)."""
    # Split without line ends: a text with no final newline would otherwise glue
    # its last removed and added lines into one.
    return "\n".join(
        difflib.unified_diff(
            snap_text.splitlines(),
            current_text.splitlines(),
            fromfile=f"signed v{snap_version}",
            tofile=f"current v{current_version}",
            lineterm="",
        )
    )


def _merge_baseline_fields(conn, org_id: str, dossier: dict, key: str, entry: dict) -> dict:
    """Adds `text`/`version`/`last_signed`/`prose_diff` to `entry` from the product's `key`
    baseline row, when one exists — the read `dossier_section_artifacts` shares across §01
    (unit U14, ADR 0192 §3) and §12/§11 (spec phase-b/58, ADR 0187 §1/§2). No row / no
    product_id: `entry` is returned unchanged — fields omitted, never `null`-filled."""
    section = db.get_baseline_section(conn, org_id, dossier["product_id"], key) if dossier.get("product_id") else None
    if not section:
        return entry
    entry["text"] = section["text"]
    entry["version"] = section["version"]
    entry["last_signed"] = None
    for signed in db.list_resolved_section_ratifications(conn, org_id, section["id"]):
        snap = signed.get("section_text_snapshot")
        if snap is None:
            continue
        snap_version = signed.get("section_snapshot_version")
        entry["last_signed"] = {
            "version": snap_version,
            "at": signed.get("resolved_at") or signed.get("created_at"),
            "by": signed.get("resolved_by"),
        }
        if snap_version != section["version"]:
            entry["prose_diff"] = prose_diff(snap, snap_version, section["text"], section["version"])
        break
    return entry


def dossier_display_sections(conn, org_id: str, dossier: dict) -> dict:
    """The sections the request page shows (ADR 0216 correction 2026-09-30 (b)). §10's
    stored `waiting_for_pr`/`waiting_for_build` is written once, at open, and nothing
    refreshes it when a PR link or a build arrives later — so it is derived here from the
    same lookup the `test_coverage` gate uses. Read-only; every flow decision still reads
    the stored value (all three are "not resolved" there)."""
    sections = json.loads(dossier.get("sections_json") or "{}")
    if sections.get("10") in ("waiting_for_pr", "waiting_for_build") and request_pr_links(dossier):
        found = request_build_evidence(conn, org_id, dossier) is not None
        sections["10"] = "pending_review" if found else "waiting_for_build"
    return sections


def dossier_section_artifacts(conn, org_id: str, dossier: dict) -> dict:
    """Where each of the five section cards' artifact lives (spec phase-b/58, ADR 0187 §1/§2).
    Read-only composition; §12/§11 carry the product baseline text and a delta against the
    product's last signature. §01 gains the same baseline text (unit U14, ADR 0192 §3) but
    keeps `source: "request"` — it is not a direct-ratify baseline section like §11/§12. A
    missing row or snapshot omits fields, never fails the read."""
    out: dict = {"01": {"source": "request"}, "03": {"source": "packet"}, "10": {"source": "build_evidence"}}
    # unit U17 (ADR 0200/0201): §10 also carries the QE agent's drafted test_plan (or its
    # failure marker), same read `_test_coverage_test_plan` gives the gate's own card.
    test_plan = _test_coverage_test_plan(conn, org_id, dossier)
    if test_plan:
        out["10"]["test_plan"] = test_plan
    # ADR 0216 correction 2026-09-30 (b): the build's evidence, read live — a gate opened
    # before its build (legacy requests) carries none in its own frozen patch_data.
    # ADR 0216 correction 2026-09-30 (c): this request's builds only, one per PR link.
    evidence = request_build_evidence(conn, org_id, dossier)
    if evidence:
        out["10"]["build_evidence"] = evidence["build_evidence"]
        out["10"]["builds"] = evidence["builds"]
    # unit U20 (ADR 0207 §4, VD7): a `403` opening or closing the QA sign-off check (the
    # installation has not accepted `Checks: write`) is recorded here, next to the test
    # plan, rather than silently passing.
    _, meta = split_dossier_claims(dossier.get("claims_json"))
    if meta.get("qa_check_error"):
        out["10"]["qa_check_error"] = meta["qa_check_error"]
    for key in ("12", "11"):
        out[key] = _merge_baseline_fields(conn, org_id, dossier, key, {"source": "baseline_section"})
    out["01"] = _merge_baseline_fields(conn, org_id, dossier, "01", out["01"])
    return out


def _gates_bound_to(conn, org_id: str, dossier: dict, approvals: List[dict]) -> List[bool]:
    """`(_gate_dossier(conn, a, org_id) or {}).get("id") == dossier["id"]` for each approval,
    tried in `_gate_dossier`'s order, but with one batched run read instead of one to three
    lookups per approval (ADR 0264 §2) — the request page polls this over the whole org."""
    target = dossier["id"]
    bound: List[Optional[bool]] = []
    for a in approvals:
        try:
            data = json.loads(a.get("patch_data") or "{}")
        except (TypeError, ValueError):
            data = {}
        verdict = None
        if isinstance(data, dict):
            if data.get("dossier_id"):
                verdict = data["dossier_id"] == target
            elif data.get("feature_spec_packet_id"):
                packet = db.get_packet(conn, org_id, data["feature_spec_packet_id"])
                if packet and packet.get("subject_type") == "dossier":
                    verdict = packet["subject_id"] == target
        if verdict is None and not a.get("run_id"):
            verdict = False
        bound.append(verdict)
    runs = db.get_runs_by_ids(
        conn, org_id, sorted({a["run_id"] for a, v in zip(approvals, bound) if v is None})
    )
    for i, a in enumerate(approvals):
        if bound[i] is not None:
            continue
        run = runs.get(a["run_id"])
        if run and run.get("dossier_id"):
            bound[i] = run["dossier_id"] == target
        else:
            # The dossier whose primary run it is: only this dossier's own primary run can name it.
            bound[i] = a["run_id"] == dossier.get("primary_run_id") and (
                db.get_dossier_by_run_id(conn, org_id, a["run_id"]) or {}
            ).get("id") == target
    return bound


def dossier_gate_approvals(conn, org_id: str, dossier: dict, approvals: List[dict]) -> List[dict]:
    """Every gate that belongs to this request (spec phase-b/56, ADR 0184 §2): the primary
    run's gates plus those `_gate_dossier` binds by payload or run (`planning_question`,
    `ui_review`, `feature_spec_build`, native runs) — so the request page can decide them."""
    return [
        a for a, bound in zip(approvals, _gates_bound_to(conn, org_id, dossier, approvals))
        if (dossier.get("primary_run_id") and a.get("run_id") == dossier["primary_run_id"])
        or bound
    ]


def _request_line(dossier: dict, cache: dict) -> dict:
    if dossier["id"] not in cache:
        cache[dossier["id"]] = {
            "dossier_id": dossier["id"],
            "heading": request_heading.heading_for(dossier),
            "kind": dossier.get("work_kind"),
            "requested_by": dossier.get("requested_by"),
            "closed": dossier.get("status") == "closed",
        }
    return cache[dossier["id"]]


def approval_request_line(conn, org_id: str, approval: dict, cache: dict) -> Optional[dict]:
    """The request an approval belongs to, as the Inbox card names it — `None` when the gate
    is not request-bound. The heading is read fresh from the dossier (ADR 0183), never from
    the approval's stored payload."""
    dossier = _gate_dossier(conn, approval, org_id)
    return _request_line(dossier, cache) if dossier else None


def in_progress_requests(conn, org_id: str) -> List[dict]:
    """The Inbox's Pending tab also lists every open request with no pending card (ADR 0211,
    2026-10-04 correction note: "as long as any gate is in progress it cant leave pending").
    A request with a pending card already has its row in `GET /api/approvals`, found by the
    same `_gate_dossier` lookup, so it is skipped here — a request is never listed twice. A
    closed request never appears. `stage_*` is the request page's own live stage."""
    approvals = db.list_approvals(conn, org_id)
    carded = {
        (_gate_dossier(conn, a, org_id) or {}).get("id")
        for a in approvals if a["status"] == "pending"
    }
    cache: dict = {}
    rows = []
    for dossier in db.list_open_dossiers(conn, org_id):
        if dossier["id"] in carded:
            continue
        stage_key = current_live_stage_key(dossier, conn, org_id, approvals)
        rows.append({
            **_request_line(dossier, cache),
            "stage_key": stage_key,
            "stage_label": REQUEST_STAGES[stage_key]["label"],
        })
    return rows


def annotate_request(conn, org_id: str, rows: List[dict]) -> List[dict]:
    """Spec phase-b/56 (ADR 0184 §5): the request a run is for, on each Activity row — a link
    and a heading, nothing stored. `gate_type` is the run's pending gate, so a waiting row
    opens the right section of the request page.

    Batched (live-feed session 2, item 4): the naive per-row form issued up to three
    queries per row (`get_dossier_by_run_id`, `get_run`, `get_dossier`). Set-based reads
    turn that into a constant three queries for the whole call — one for dossiers keyed
    directly by `run_id`, one for the runs whose dossier isn't found that way, one for
    the dossiers those runs point to."""
    cache: dict = {}
    pending: dict = {}
    for a in db.list_approvals(conn, org_id, status="pending"):
        pending.setdefault(a["run_id"], a["type"])

    run_ids = [row["run_id"] for row in rows if row.get("run_id")]
    dossiers_by_run = db.get_dossiers_by_run_ids(conn, org_id, run_ids)
    missing_run_ids = [rid for rid in run_ids if rid not in dossiers_by_run]
    runs_by_id = db.get_runs_by_ids(conn, org_id, missing_run_ids)
    dossier_ids_needed = [
        run["dossier_id"] for run in runs_by_id.values() if run.get("dossier_id")
    ]
    dossiers_by_id = db.get_dossiers_by_ids(conn, org_id, dossier_ids_needed)

    out = []
    for row in rows:
        line = None
        run_id = row.get("run_id")
        if run_id:
            dossier = dossiers_by_run.get(run_id)
            if not dossier:
                run = runs_by_id.get(run_id)
                if run and run.get("dossier_id"):
                    dossier = dossiers_by_id.get(run["dossier_id"])
            if dossier:
                line = {**_request_line(dossier, cache), "gate_type": pending.get(run_id)}
        out.append({**row, "request": line})
    return out


def _require_persona_or_admin(
    conn, org_id: str, persona: Optional[str], dossier: Optional[dict], identity: Identity,
    *, assigned_to: Optional[str] = None,
) -> None:
    """ADR 0151 §2: the owning persona or the org admin. A dossier's own assignment wins
    when a dossier exists (`_require_assigned_or_substitute`); otherwise the org-scoped
    slot. `persona=None` (an untagged `planning_question`) falls back to whoever the gate
    was routed to."""
    if identity is None or not identity.user_id:
        raise DossierGateForbidden("No acting identity for this gate")
    if persona and dossier is not None:
        _require_assigned_or_substitute(conn, dossier, persona, identity)
        return
    if persona:
        slot = db.get_org_persona(conn, org_id, persona)
        if slot and slot.get("user_id") == identity.user_id:
            return
    elif assigned_to and assigned_to == identity.user_id:
        return
    if db.get_org_role(conn, identity.org_id, identity.user_id) == "admin":
        return
    raise DossierGateForbidden(personas.refusal_text("not_yours", persona))


def _gate_owner_persona(conn, approval: dict, org_id: str) -> Optional[str]:
    if approval["type"] == PLANNING_QUESTION_GATE:
        return approval.get("persona")
    if approval["type"] == SECTION_RATIFICATION_GATE:
        payload = json.loads(approval.get("patch_data") or "{}")
        section = db.get_baseline_section_by_id(conn, org_id, payload.get("baseline_section_id"))
        if section:
            return SECTION_ACCOUNTABLE_PERSONA.get(section["arc42_section"])
        return approval.get("persona")
    return GATE_OWNER_PERSONA.get(approval["type"])


def _refused_item_persona(approval: dict) -> Optional[str]:
    """The persona a refusal on this approval is worded for (unit U40, ADR 0221 §3, spec
    phase-b/83 VD7) — the item's own persona, else its gate type's owner; `None` reads plain."""
    return approval.get("persona") or GATE_OWNER_PERSONA.get(approval["type"])


def _gate_has_own_check(approval: dict) -> bool:
    """Gates whose resolvers already check the approver (ADR 0151 Context) keep that
    check; every other gate goes through `_require_gate_owner`."""
    if approval.get("persona") == "sre_ops" and approval["type"] in ("pr_review", SECTION_RATIFICATION_GATE):
        return True
    return approval["type"] in (
        *DOSSIER_GATE_TYPES, LEVEL_1_DECISION_GATE, UI_REVIEW_GATE, CLOUD_CHANGE_GATE_TYPE,
        SEAM_CHANGE_GATE, DRIFT_CHECK_GATE,
    )


def _require_gate_owner(conn, approval: dict, org_id: str, identity: Identity) -> None:
    """ADR 0151 §1/§2 for the gates that had no approver check. Called before any write."""
    _require_persona_or_admin(
        conn, org_id, _gate_owner_persona(conn, approval, org_id),
        _gate_dossier(conn, approval, org_id), identity,
        assigned_to=approval.get("assigned_to"),
    )


def _require_packet_owner(conn, org_id: str, packet_type: str, subject_type: str, subject_id: Optional[str], identity: Identity) -> None:
    """ADR 0151 §1: signing or marking a packet absent is its producer persona's step;
    an agent-produced type (`feature_spec`) belongs to the Tech Lead."""
    from agent_monitoring import packet_types

    producer = packet_types.get_packet_type_spec(packet_type).producer_persona_or_agent
    persona = producer if producer in personas.PERSONAS else "tech_lead"
    dossier = db.get_dossier(conn, org_id, subject_id) if subject_type == "dossier" and subject_id else None
    _require_persona_or_admin(conn, org_id, persona, dossier, identity)

# unit P7 (ADR 0065): per-org runtime routing config.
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
# What the customer must undo in their OWN console — deleting our row revokes nothing
# (VD7). Named per cloud so the DELETE response can say the one true thing.
#
# Azure (unit R17 tasks/03, ADR 0090 §3): the primary, recommended action is removing
# this org's own role assignments — they are scoped per resource group (or workspace),
# per org, by construction. Deleting the enterprise application is a labeled last resort,
# kept because it is the only complete-revocation path for an org confident it is the
# tenant's sole VyomGrid connection, but it deletes the ONE service-principal object every
# org in a shared Entra tenant depends on (VD6) — so it is named as such, never presented
# as equivalent to the primary action.
CLOUD_GRANT_REVOCATION_STEP = {
    "aws": "delete the IAM role and the IAM OIDC identity provider in your AWS account",
    "gcp": "delete the Workload Identity Pool provider and the service account in your GCP project",
    "azure": (
        "remove this org's own role assignments from this platform's enterprise "
        "application in your Entra tenant — or, as a last resort, delete the enterprise "
        "application itself, which also removes access for any OTHER org sharing your "
        "tenant"
    ),
}


def _aws_grant_stack_name(row: dict) -> Optional[str]:
    """The CloudFormation stack this AWS grant's template deploys as (ADR 0084 §1), for the
    panel's revocation command — the one instruction that actually cuts our access, so a
    name that does not exist there is worse than no name at all.

    `None` for a non-AWS grant, and for an AWS grant minted before `external_id` existed:
    its deployed stack carries whatever name the customer gave it and we cannot know it
    (ADR 0084 *Consequences* — deployed names are never migrated). Best-effort, like every
    other `cloud_credentials` enrichment on this module: a hint is not worth a 500."""
    if (row.get("cloud") or "") != "aws" or not row.get("external_id"):
        return None
    try:
        from agent_core import cloud_credentials

        return cloud_credentials.aws_grant_stack_name(row["external_id"])
    except Exception:  # noqa: BLE001 — a name is best-effort; the dialog copes without it
        logger.debug("aws stack-name derivation failed", exc_info=True)
        return None


def _azure_grant_role_removal_commands(row: dict) -> List[str]:
    """The `az role assignment delete` commands that remove exactly this org's own Azure
    access (unit R17 tasks/03, ADR 0090 §3) — the primary revocation action, rendered
    inline in the panel's confirm dialog the way `cloudRevocationCommand` already renders
    AWS's stack-delete command. `[]` for a non-Azure grant, or a half-configured one with
    no resolvable scope; best-effort like `_aws_grant_stack_name` above."""
    if (row.get("cloud") or "") != "azure":
        return []
    try:
        from agent_core import cloud_credentials

        return cloud_credentials.azure_role_removal_commands(row)
    except Exception:  # noqa: BLE001 — best-effort; the dialog copes with an empty list
        logger.debug("azure role-removal command derivation failed", exc_info=True)
        return []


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
                # unit R17 (ADR 0090 §2): reflect the actual per-grant IDs this grant's
                # artifact was rendered with, mirroring the AWS branch's `external_id=` above.
                external_id=row.get("external_id") or "",
            )
            return "\n".join(rendered.get("gcloud") or [])
        template = cloud_credentials.render_aws_combined_template(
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
# lives here, exactly the way `_write_guardrail_rule_locked` already writes from this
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


# --- Runtime ingest, shared by the routes and the hosted worker ------------
# `POST /api/baseline/sections` and `POST /api/profile/answers` call these, and so does
# `agent-cli`'s hosted worker directly (it has DB access and, by design, no
# AGENT_PLATFORM_PAT) — one write path, so the worker is never a weaker copy of the route
# (ADR 0131). `tenant_id` is always the caller's resolved org, never a body field.


def repos_readiness(conn, org_id: str) -> dict:
    """`{declared, connected, read, all_read}` (unit U3, ADR 0139 VD2) — one pure
    function, computed here and returned on every payload that needs it, so the SPA
    never recomputes it (Review Note — a stage/count read from two places can disagree).

    `declared` is `org_runtime_config.expected_repo_count` (`None` until an admin
    answers); `connected` is how many repos are connected; `read` is how many of those
    have succeeded at least once — `onboarding_state.status == "succeeded"` **and**
    `last_reindexed_at` is not null. `all_read` is true only once `declared` is set and
    every connected repo is read and `connected >= declared`."""
    runtime_config = db.get_org_runtime_config(conn, org_id) or {}
    declared = runtime_config.get("expected_repo_count")
    repos = db.list_repo_connections(conn, org_id)
    connected = len(repos)
    read = 0
    for repo in repos:
        if not repo.get("last_reindexed_at"):
            continue
        raw = repo.get("onboarding_state")
        state = json.loads(raw) if raw else {}
        if state.get("status") == "succeeded":
            read += 1
    all_read = declared is not None and connected >= declared and read >= declared
    return {"declared": declared, "connected": connected, "read": read, "all_read": all_read}


def _resolve_org_product_id(conn, org_id: str) -> str:
    """The org's single product profile id (ADR 0077; ADR 0092 §1 — the scope
    `baseline_sections` keys to). Get-or-created on first need, named after the org."""
    from agent_core.ontology import CURRENT_ONTOLOGY_VERSION

    org = db.get_org(conn, org_id)
    product = db.get_or_create_org_product_profile(
        conn,
        org_id,
        name=(org or {}).get("name") or "Product",
        ontology_version=CURRENT_ONTOLOGY_VERSION,
    )
    return product["id"]


class DerivedSectionOverwriteRejected(RuntimeError):
    """Raised when a hand-write would overwrite a currently-derived baseline section
    (ADR 0144 §1) — a row whose stored `produced_by` is neither empty nor `authored:*`."""


def ingest_baseline_section(
    conn,
    org_id: str,
    *,
    repo_connection_id: str,
    arc42_section: str,
    text: str,
    produced_by: Optional[str],
    input_digest: Optional[str],
    guard_against_derived_overwrite: bool = False,
) -> dict:
    """Store one derived arc42 baseline section (unit D1, ADR 0047). Idempotent on content
    hash; a real version bump recomputes staleness (unit D3). Raises `LookupError` when
    the connection is not this org's.

    `guard_against_derived_overwrite=True` (ADR 0144 §1, cookie-session writes only) raises
    `DerivedSectionOverwriteRejected` when the existing row's `produced_by` is neither empty
    nor `authored:*` — a hand-write would silently convert an agent-derived section. Never
    pass this for a PAT/bearer call: that path is the runtime reporting a real derivation,
    and it must keep writing derived rows."""
    connection = db.get_repo_connection(conn, org_id, repo_connection_id)
    if not connection:
        raise LookupError(f"repo connection {repo_connection_id!r} not found")
    # Product scope lift (unit D8, ADR 0092 §1): `repo_connection_id` still names the
    # caller's connection for the check above — an authorization check, not a scoping
    # one — but the row itself is keyed to the org's product profile.
    product_id = _resolve_org_product_id(conn, org_id)
    before = db.get_baseline_section(conn, org_id, product_id, arc42_section)
    if (
        guard_against_derived_overwrite
        and before is not None
        and before["produced_by"]
        and not before["produced_by"].startswith("authored:")
    ):
        raise DerivedSectionOverwriteRejected(
            f"section {arc42_section!r} already holds agent-derived content "
            f"(produced_by={before['produced_by']!r}); re-run understanding to redraft it "
            "from the repository, or use an instruction the model acts on (not yet built) "
            "instead of overwriting it directly"
        )
    row = db.upsert_baseline_section(
        conn,
        org_id,
        id=str(uuid.uuid4()),
        product_id=product_id,
        arc42_section=arc42_section,
        text=text,
        produced_by=produced_by,
        input_digest=input_digest,
    )
    changed = (
        before is None
        or before["version"] != row["version"]
        or before["updated_at"] != row["updated_at"]
    )
    # Staleness propagation (unit D3): only on a real version bump — a no-op ingest or a
    # first insert must not fire. Best-effort — a recompute failure must not fail the
    # ingest (the section still stored; it recomputes next time).
    prior_version = before["version"] if before else 0
    if changed and row["version"] > prior_version:
        try:
            # `recompute_section_staleness` is unmodified (ADR 0092 §3 — no second
            # staleness path): its `repo_connection_id` keyword is the scoping key it
            # passes straight through to `get_baseline_section`, which is now
            # `product_id`-keyed. Feed it the resolved product_id.
            recompute_section_staleness(
                conn,
                org_id,
                repo_connection_id=product_id,
                arc42_section=arc42_section,
                current_version=row["version"],
            )
        except Exception:  # noqa: BLE001 - surfaced-not-enforced, never fatal
            logger.exception("staleness recompute failed for %s/%s", repo_connection_id, arc42_section)
    return row


def get_baseline_section_input_digest(conn, org_id: str, arc42_section: str) -> Optional[str]:
    """The stored `input_digest` for one of the org's baseline sections, or `None` —
    the hosted worker's in-process twin of `GET /api/baseline/sections/digest`."""
    product_id = _resolve_org_product_id(conn, org_id)
    row = db.get_baseline_section(conn, org_id, product_id, arc42_section)
    return row["input_digest"] if row else None


def ingest_doc_mirror_files(conn, org_id: str, *, repo_connection_id: str, files: List[dict]) -> List[dict]:
    """Reconcile one connection's documentation mirror to exactly `files` (`{"path",
    "text"}` each) — upsert by content hash, delete any path not listed (unit D7, ADR 0075
    Decision 3). Raises `LookupError` when the connection is not this org's."""
    if not db.get_repo_connection(conn, org_id, repo_connection_id):
        raise LookupError(f"repo connection {repo_connection_id!r} not found")
    return db.replace_doc_mirror_files(
        conn,
        org_id,
        repo_connection_id=repo_connection_id,
        files=[{"path": f["path"], "text": f["text"]} for f in files],
        produced_by="onboarding",
    )


def ingest_profile_answer(
    conn,
    org_id: str,
    *,
    product_profile_id: str,
    field_key: str,
    value: Any,
    produced_by: Optional[str],
    unknown: bool = False,
    updated_by: Optional[str] = None,
) -> dict:
    """Store one onboarding-interview answer (unit D6, ADR 0071 §2/§4). Raises
    `LookupError` for a profile that is not this org's and `ValueError` for an unknown
    `field_key` (never stored — VD1) or a free-text answer to an enum field that matches no
    option (ADR 0147 §4). A `writes_through_to` field is normalized (ADR 0147 §4) and
    write-through-validated **before** anything is stored (ADR 0147 §5) — a rejected answer
    never reaches `product_profile_answers`. No per-category ratification gate opens any more
    (unit U3, ADR 0140 §5) — answering is itself the person's decision."""
    from agent_core.ontology import UNKNOWN_ANSWER, load_ontology

    profile = db.get_product_profile(conn, org_id, product_profile_id)
    if not profile:
        raise LookupError("product profile not found")
    ontology = load_ontology(version=profile["ontology_version"])
    try:
        field = ontology.field(field_key)
    except KeyError:
        raise ValueError(f"unknown ontology field_key: {field_key!r}")

    # phase-b/40 VD6 (ADR 0134 §3, ADR 0045): an answer that changes workspace settings is an
    # admin's, checked before anything is stored. `updated_by is None` is a server job (the
    # hosted in-process path, started only by an admin's Set up) and is not gated.
    if (
        field.writes_through_to == "org_runtime_config"
        and produced_by != "auto"
        and not unknown
        and updated_by is not None
        and db.get_org_role(conn, org_id, updated_by) != "admin"
    ):
        raise PermissionError("An admin answers this question — it changes your workspace settings")

    if not unknown and field.enum_values and value not in field.enum_values:
        value = _normalize_enum_free_text(field, value)

    value = UNKNOWN_ANSWER if unknown else value

    # Write-through (Step 4): only a confirmed answer, never a bare 'auto' proposal
    # (Review Note 4 — an auto value is proposed, not silently accepted), and never an
    # "I don't know". ADR 0147 §5: validated **before** the answer is stored, so a
    # rejected value never lands in `product_profile_answers` (no half-state to self-heal).
    if field.writes_through_to == "org_runtime_config" and produced_by != "auto" and not unknown:
        _write_through_org_runtime_config(conn, org_id, field_key, value, updated_by)

    row = db.upsert_profile_answer(
        conn, org_id,
        id=str(uuid.uuid4()),
        product_profile_id=profile["id"],
        field_key=field_key,
        value=value,
        produced_by=produced_by,
    )

    # ADR 0148: an enum answer that landed on "other" is stored, but the person should
    # know what it will and won't do downstream — returned as a `warning` key on the row.
    if field.enum_values and value == "other" and not unknown:
        return {**row, "warning": _other_answer_warning(field.key)}
    return row


# ADR 0148: the enum fields whose stored answer actually selects a connector at run time —
# only `cloud_provider`, via its write-through to `org_runtime_config` (the cloud-binding
# flows read that). An "Other" answer there means no connector exists for what the person
# typed. Every other enum field is info only: verified 2026-09-17, nothing reads the
# profile's `observability_provider`, `ticketing_system` or `notification_channel`
# (`incident_learning` reads a postmortem's own `observability_provider`, not the profile;
# ADR 0140's `consumed_by` names intent, not wiring).
_CONNECTOR_BACKED_ENUM_FIELDS = frozenset({"cloud_provider"})


def _other_answer_warning(field_key: str) -> str:
    if field_key in _CONNECTOR_BACKED_ENUM_FIELDS:
        return (
            "Saved — we don't have a connector for that cloud yet, so cloud reads won't "
            "use it until one is built."
        )
    return "Saved — noted as info; nothing reads this answer yet."


def _normalize_enum_free_text(field, value):
    """A free-text ("Other") answer to an enum-backed fact is translated to one of that
    field's `enum_values` before it can be stored or write through (ADR 0147 §4) — never a
    raw string into a dispatch-grade field. ADR 0150: text that is exactly an option's code
    or label is stored with no model call; anything else goes to one small LLM call
    (`agent_core.enum_answer_match`) that picks the option it means or `"other"`. A model
    failure counts as no match. An enum that offers `"other"` absorbs every no-match (the
    caller attaches ADR 0148's warning). Raises `ValueError` (surfaced as a friendly `422`,
    never the raw allowed-values list) only when the field has no `"other"` to fall back to
    — which the ADR 0148 guard test makes unreachable for every field the interview still
    asks."""
    from agent_core.enum_answer_match import EnumMatchUnavailable, match_enum_answer

    text = str(value).strip().lower()
    labels = field.option_labels or {}
    for enum_value in field.enum_values:
        if text in (enum_value.lower(), str(labels.get(enum_value, enum_value)).lower()):
            return enum_value
    try:
        matched = match_enum_answer(field.question, field.enum_values, labels, str(value))
    except EnumMatchUnavailable as exc:
        logger.warning("enum answer match unavailable for %s: %s", field.key, exc)
        matched = "other"
    if matched != "other":
        return matched
    if "other" in field.enum_values:
        return "other"
    raise ValueError(
        f"{value!r} doesn't match one of the options for this question — pick one of the "
        "options, it changes your workspace settings"
    )


def _write_through_org_runtime_config(conn, org_id: str, field_key: str, value, updated_by: Optional[str]) -> None:
    """Write one profile answer through to `org_runtime_config` (unit D6, ADR 0071
    §4, tasks/02 Step 4) via the **same** validated path `PUT
    /api/orgs/{id}/runtime-config` uses — `_validate_binding_reference` still runs,
    and the full-replace upsert reads the existing row first so an unrelated field
    already set there is preserved (Review Note 1: never a second authoritative
    copy)."""
    existing = db.get_org_runtime_config(conn, org_id) or {}
    kwargs = {
        "cloud_provider": existing.get("cloud_provider"),
        "key_vault_uri": existing.get("key_vault_uri"),
        "secrets_manager_arn": existing.get("secrets_manager_arn"),
        "secret_manager_project": existing.get("secret_manager_project"),
        "github_installation_id": existing.get("github_installation_id"),
        "ado_organization": existing.get("ado_organization"),
        "ado_project": existing.get("ado_project"),
        "updated_by": updated_by,
    }
    if field_key == "cloud_provider":
        # ADR 0148: "other" is a stored answer, but no cloud connector exists for it — it
        # routes like "none" (no cloud reads) and the caller returns the connector warning.
        if value not in ("none", "other") and value not in CLOUD_BINDING_FIELD:
            raise HTTPException(
                status_code=422,
                detail=f"cloud_provider must be one of {list(CLOUD_BINDING_FIELD)}, 'other' or 'none'",
            )
        kwargs["cloud_provider"] = None if value in ("none", "other") else value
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


class ProductQuestionResolved(RuntimeError):
    """Raised for `answer_product_question` against a question that is not `open` any
    more — a stale-arrival refusal, the same shape as a stale ratification target."""


def answer_product_question(
    conn,
    org_id: str,
    product_id: str,
    question_id: str,
    *,
    option: Optional[str] = None,
    text: Optional[str] = None,
    unknown: bool = False,
    dismiss: bool = False,
    answered_by: str,
) -> dict:
    """Answer or dismiss one open `product_questions` row (unit U3, ADR 0140 §2/§4,
    VD8/VD9). A `fact_key`-bearing question is written through `ingest_profile_answer`
    **first**, `produced_by='interview'` (a person's confirmed answer, never `'auto'` —
    Review Note 2) — so its admin-only write-through check (unchanged since unit D6)
    still fires, and fires **before** the question itself is marked answered: a
    `PermissionError` there must leave the question `open`, not half-resolved. "I don't
    know" is `answered` with both `answer_option`/`answer_text` left `None` and, for a
    fact, posted to `ingest_profile_answer` as `unknown=True`. Dismiss never records an
    `answer_option`/`answer_text` — it is a person setting the question aside, not
    answering it — but (ADR 0155) a `fact_key`-bearing question still posts
    `unknown=True` through to `ingest_profile_answer` so the field itself is not left
    with no answer row at all: `compute_completeness` reasons only about
    `product_profile_answers`, so a dismissed fact must land there the same way an "I
    don't know" does, or it would stay in `missing_required` forever despite being
    resolved from the person's point of view."""
    question = db.get_product_question(conn, org_id, product_id, question_id)
    if not question:
        raise LookupError("product question not found")
    if question["status"] != "open":
        raise ProductQuestionResolved(f"question {question_id!r} is already {question['status']}")

    if dismiss:
        fact_key = question.get("fact_key")
        if fact_key:
            ingest_profile_answer(
                conn, org_id,
                product_profile_id=product_id,
                field_key=fact_key,
                value=None,
                produced_by="interview",
                unknown=True,
                updated_by=answered_by,
            )
        resolved = db.resolve_product_question(
            conn, org_id, product_id, question_id, status="dismissed", answered_by=answered_by,
        )
        return resolved

    fact_key = question.get("fact_key")
    warning: Optional[str] = None
    if fact_key:
        ingested = ingest_profile_answer(
            conn, org_id,
            product_profile_id=product_id,
            field_key=fact_key,
            value=option if option is not None else text,
            produced_by="interview",
            unknown=unknown,
            updated_by=answered_by,
        )
        # ADR 0148: an enum answer that normalized to "other" comes back with a warning
        # for the person (connector-backed fields: no connector yet; others: info only).
        if isinstance(ingested, dict):
            warning = ingested.get("warning")

    resolved = db.resolve_product_question(
        conn, org_id, product_id, question_id,
        status="answered",
        answer_option=None if unknown else option,
        answer_text=None if unknown else text,
        answered_by=answered_by,
    )
    if warning:
        resolved = {**resolved, "warning": warning}
    return resolved


_SCP_LIKE_RE = re.compile(r"^[^@\s]+@[^:\s/]+:[^\s]+$")


def _repo_has_prior_onboard_attempt(repo: dict) -> bool:
    """True once at least one onboard/reindex run has persisted `onboarding_state` for
    this connection. The signal `enqueue_reindex_job` uses to decide whether a zero-file
    map should hard-fail (first-time) or warn (G6) — a connection with no prior attempt
    gets the harder outcome."""
    return bool(repo.get("onboarding_state"))


def enqueue_reindex_job(
    conn, org_id: str, repo: dict, initiated_by: str, trigger: Optional[str] = None
) -> str:
    """The one onboard/reindex entry point — shared by the checklist onboard, the manual
    `/reindex` action, and the push-webhook fan-out (`cli.cmd_reindex_push`). Every
    connection is hosted (ADR 0149: the server always reads); this always returns a
    queued job id.

    `trigger` (unit U3, ADR 0141 §3, VD12) is threaded straight onto the job's `--trigger`
    argv when given — the push fan-out passes `"webhook"`, Settings Re-read passes
    `"reread"`; the checklist onboard's first connect passes nothing, letting
    `cmd_onboard_repo` derive `first_read`/`new_repo` itself from this connection's and
    the product's own history."""
    # A run still waiting in the queue will clone the latest commit when it starts, so a
    # second push (or click) before then reuses it instead of queueing a duplicate run. A
    # `running` job is not reused: it may already have cloned an older commit.
    for job in db.list_jobs(conn, org_id, status="queued"):
        if job.get("action") != "onboard-repo":
            continue
        try:
            argv = json.loads(job.get("args_json") or "{}").get("argv", [])
        except ValueError:
            continue
        if "--connection-id" in argv and argv[argv.index("--connection-id") + 1:][:1] == [repo["id"]]:
            _mark_onboarding_queued(conn, org_id, repo, job["job_id"])
            return job["job_id"]
    argv = [
        "--repo-url", repo["remote_url"],
        "--scan-root", repo.get("scan_root") or "src",
        "--org-id", org_id,
        "--connection-id", repo["id"],
    ]
    if _repo_has_prior_onboard_attempt(repo):
        argv.append("--reindex")
    if trigger:
        argv += ["--trigger", trigger]
    job_id = db.create_job(
        conn,
        org_id,
        action="onboard-repo",
        args_json=json.dumps({"argv": argv}),
        initiated_by=initiated_by,
    )
    _mark_onboarding_queued(conn, org_id, repo, job_id)
    return job_id


def enqueue_audit_job(conn, org_id: str, repo: dict, product_id: str, initiated_by: str) -> str:
    """Queue one whole-repo critical-promise audit for one repo connection (phase-b/46, ADR 0171
    §7/§9). Shaped like `enqueue_reindex_job` — a hosted job, never `ALLOWED_HTTP_JOB_ACTIONS`.
    The worker runs `agent-cli audit`, which reads the connection's per-run clone. A run
    still waiting in the queue for the same connection is reused, not duplicated."""
    for job in db.list_jobs(conn, org_id, status="queued"):
        if job.get("action") != "audit":
            continue
        try:
            argv = json.loads(job.get("args_json") or "{}").get("argv", [])
        except ValueError:
            continue
        if "--repo-connection-id" in argv and argv[argv.index("--repo-connection-id") + 1:][:1] == [repo["id"]]:
            return job["job_id"]
    argv = ["--org-id", org_id, "--repo-connection-id", repo["id"], "--product-id", product_id]
    return db.create_job(
        conn, org_id, action="audit", args_json=json.dumps({"argv": argv}), initiated_by=initiated_by
    )


def enqueue_qe_draft_job(conn, org_id: str, dossier_id: str, run_id: str, initiated_by: str) -> str:
    """Queue one QE draft for a dossier's reported build (unit U18, ADR 0202 §1/§2). Shaped
    like `enqueue_audit_job` — a hosted job, never `ALLOWED_HTTP_JOB_ACTIONS`. The worker
    runs `agent-cli qe-draft`, which reads the dossier's ratified repo connection, the PR
    diff, the admitted spec and the composed brief. A run still queued for the same
    dossier + run is reused, not duplicated."""
    for job in db.list_jobs(conn, org_id, status="queued"):
        if job.get("action") != "qe-draft":
            continue
        try:
            argv = json.loads(job.get("args_json") or "{}").get("argv", [])
        except ValueError:
            continue
        if (
            "--dossier-id" in argv and argv[argv.index("--dossier-id") + 1:][:1] == [dossier_id]
            and "--run-id" in argv and argv[argv.index("--run-id") + 1:][:1] == [run_id]
        ):
            return job["job_id"]
    argv = ["--org-id", org_id, "--dossier-id", dossier_id, "--run-id", run_id]
    return db.create_job(
        conn, org_id, action="qe-draft", args_json=json.dumps({"argv": argv}), initiated_by=initiated_by
    )


def enqueue_qa_check_job(
    conn, org_id: str, dossier_id: str, outcome: str, reason: Optional[str], initiated_by: str,
) -> str:
    """Queue one 'VyomGrid · QA sign-off' check close for a dossier (unit U20, ADR 0207
    §1/§4, VD4/VD5). Shaped like `enqueue_qe_draft_job` — a hosted job, never
    `ALLOWED_HTTP_JOB_ACTIONS` (ADR 0059: no GitHub call in the request path that calls
    this). The worker runs `agent-cli qa-check`, which reads `qa_check_runs` from the
    dossier's meta and completes each PR's check on its current head. A run still queued
    for the same dossier + outcome is reused, not duplicated."""
    for job in db.list_jobs(conn, org_id, status="queued"):
        if job.get("action") != "qa-check":
            continue
        try:
            argv = json.loads(job.get("args_json") or "{}").get("argv", [])
        except ValueError:
            continue
        if (
            "--dossier-id" in argv and argv[argv.index("--dossier-id") + 1:][:1] == [dossier_id]
            and "--outcome" in argv and argv[argv.index("--outcome") + 1:][:1] == [outcome]
        ):
            return job["job_id"]
    argv = ["--org-id", org_id, "--dossier-id", dossier_id, "--outcome", outcome]
    if reason:
        argv += ["--reason", reason]
    return db.create_job(
        conn, org_id, action="qa-check", args_json=json.dumps({"argv": argv}), initiated_by=initiated_by
    )


def enqueue_read_cloud_job(conn, org_id: str, product_id: str, initiated_by: str) -> str:
    """Queue the hosted §07 run behind the Product tab's **Read the cloud** button (unit
    R20, ADR 0173 §2). Shaped like `enqueue_audit_job` — a hosted job, never
    `ALLOWED_HTTP_JOB_ACTIONS`. The worker runs `agent-cli infra-audit --org-id …`, which
    binds every read from the org's stored grants and repo connections (Review Note 2). A
    run still waiting in the queue for this org is reused, not duplicated."""
    for job in db.list_jobs(conn, org_id, status="queued"):
        if job.get("action") != "infra-audit":
            continue
        try:
            argv = json.loads(job.get("args_json") or "{}").get("argv", [])
        except ValueError:
            continue
        if "--org-id" in argv:
            return job["job_id"]
    argv = ["--org-id", org_id, "--product-id", product_id, "--report-baseline"]
    return db.create_job(
        conn, org_id, action="infra-audit", args_json=json.dumps({"argv": argv}), initiated_by=initiated_by
    )


# --- Check deployment eligibility (unit R20, spec phase-b/47 VD7, ADR 0173 §4) -----------
#
# ONE server-side answer to "does this Activity row get the Check deployment button", used
# by the Activity feed and by the enqueue route alike (Review Note 7). `ActivityItem` has no
# PR field. A hosted build before ADR 0230 kept its PR only in its `feature_build_pr`
# approval (still read, for history); since ADR 0230 it records `runs.pr_number` like a
# native run.

FEATURE_BUILD_ACTIONS = ("build", "feature-build")  # hosted `plan_build.py` / native report-run


def section_07_confirmed_pipelines(conn, org_id: str) -> Optional[List[dict]]:
    """The pipelines §07 was posted from, **only** when that §07 is confirmed — ratified by
    its `sre_ops` owner at its current version (VD3: the ratification is the one confirm).
    `None` when §07 is absent, unsigned or stale, or when no stored run of reads recomputes
    to its `input_digest` (e.g. an authored §07 correction, which carries no findings).

    The findings come from the `audit_reports` the hosted §07 run stored — never from
    §07's prose (Review Note 1): each stored run's `infra` + `pipeline` rows (one shared
    `run_id`) are recomputed with `section_07_source`, newest first, until one matches."""
    from agent_core.infra_audit import section_07_digest, section_07_source

    section = db.get_baseline_section(conn, org_id, _resolve_org_product_id(conn, org_id), "07")
    if (
        not section
        or not section.get("input_digest")
        or section.get("status") != "ratified"
        or section.get("ratified_against_version") != section.get("version")
    ):
        return None
    by_run: Dict[str, dict] = {}
    for kind in ("infra", "pipeline"):
        for row in db.list_audit_reports(conn, kind, tenant_id=org_id, limit=50):
            if not row.get("run_id"):
                continue
            entry = by_run.setdefault(row["run_id"], {"created_at": row["created_at"], "infra": [], "pipeline": []})
            try:
                findings = json.loads(row.get("findings_json") or "{}")
            except ValueError:
                continue
            if kind == "infra":
                entry["infra"].append(findings)
            else:
                entry["pipeline"].append((row.get("repo_connection_id"), findings))
    for _run_id, entry in sorted(by_run.items(), key=lambda kv: kv[1]["created_at"], reverse=True):
        source = section_07_source(entry["infra"], entry["pipeline"])
        if section_07_digest(source) == section["input_digest"]:
            return source["pipelines"]
    return None


def feature_build_pr_urls(conn, org_id: str) -> Dict[str, str]:
    """`run_id → pr_url` from historical `feature_build_pr` approvals — where a hosted
    build's PR lived before ADR 0230; every build now carries `runs.pr_number` instead."""
    return {
        a["run_id"]: a["pr_url"]
        for a in db.list_approvals(conn, org_id)
        if a.get("type") == "feature_build_pr" and a.get("run_id") and a.get("pr_url")
    }


def build_run_has_pr(run: dict, pr_urls: Dict[str, str]) -> bool:
    return (
        run.get("status") == "succeeded"
        and run.get("action") in FEATURE_BUILD_ACTIONS
        and (bool(run.get("pr_number")) or run.get("run_id") in pr_urls)
    )


def build_run_pr(conn, org_id: str, run: dict) -> Optional[dict]:
    """The build run's PR — `{"pr_url", "pr_number"}` from the hosted `feature_build_pr`
    approval when there is one, else the native `runs.pr_number` (`pr_url` then `None`)."""
    pr_url = feature_build_pr_urls(conn, org_id).get(run.get("run_id"))
    if pr_url:
        from agent_core.integrations.github_pr import parse_pr_url

        return {"pr_url": pr_url, "pr_number": parse_pr_url(pr_url).number}
    if run.get("pr_number"):
        return {"pr_url": None, "pr_number": int(run["pr_number"])}
    return None


class CheckDeploymentRequest(BaseModel):
    run_id: str

def enqueue_pipeline_status_job(conn, org_id: str, run_id: str, initiated_by: str) -> str:
    """Queue one Check deployment read for a build run (unit R20, VD6). Shaped like
    `enqueue_audit_job`, never `ALLOWED_HTTP_JOB_ACTIONS`; a check still waiting in the
    queue for the same run is reused, so a second press does not stack jobs."""
    for job in db.list_jobs(conn, org_id, status="queued"):
        if job.get("action") != "pipeline-status":
            continue
        try:
            argv = json.loads(job.get("args_json") or "{}").get("argv", [])
        except ValueError:
            continue
        if "--run-id" in argv and argv[argv.index("--run-id") + 1:][:1] == [run_id]:
            return job["job_id"]
    argv = ["--org-id", org_id, "--run-id", run_id]
    return db.create_job(
        conn, org_id, action="pipeline-status", args_json=json.dumps({"argv": argv}), initiated_by=initiated_by
    )


def deployment_check_view(conn, org_id: str, run_id: str) -> dict:
    """The latest stored `pipeline_status` result for a build run, plus whether a check is
    still waiting or running — what the Activity card shows. Reads only."""
    pending = False
    for status in ("queued", "running"):
        for job in db.list_jobs(conn, org_id, status=status):
            if job.get("action") != "pipeline-status":
                continue
            try:
                argv = json.loads(job.get("args_json") or "{}").get("argv", [])
            except ValueError:
                continue
            if "--run-id" in argv and argv[argv.index("--run-id") + 1:][:1] == [run_id]:
                pending = True
    latest = next(
        (r for r in db.list_audit_reports(conn, "pipeline_status", tenant_id=org_id, limit=200) if r.get("run_id") == run_id),
        None,
    )
    result = json.loads(latest["findings_json"]) if latest else None
    return {"run_id": run_id, "pending": pending, "result": result}

def deploy_check_eligible(conn, org_id: str, run: Optional[dict]) -> bool:
    """The Check deployment button's gate (VD7): a succeeded Feature Build run that opened a
    PR, in an org whose **confirmed** §07 findings list at least one pipeline triggered by a
    merge to main or a tag."""
    if not run or not build_run_has_pr(run, feature_build_pr_urls(conn, org_id)):
        return False
    return _has_deploying_pipeline(section_07_confirmed_pipelines(conn, org_id))


def _has_deploying_pipeline(pipelines: Optional[List[dict]]) -> bool:
    from agent_core.pipeline_triggers import DEPLOYING_TRIGGERS

    return any(p.get("trigger") in DEPLOYING_TRIGGERS for p in pipelines or [])


def annotate_deploy_check(conn, org_id: str, rows: List[dict]) -> List[dict]:
    """Adds `can_check_deployment` to Activity rows through the same rules as
    `deploy_check_eligible` — §07's findings are read once per call, and only when some row
    is a succeeded build with a PR."""
    run_ids = {r["run_id"] for r in rows if r.get("kind") == "run" and r.get("run_id")}
    runs = {
        r["run_id"]: r
        for r in db.list_runs(conn, org_id, status="succeeded", limit=500)
        if r["run_id"] in run_ids and r.get("action") in FEATURE_BUILD_ACTIONS
    }
    pr_urls = feature_build_pr_urls(conn, org_id) if runs else {}
    candidates = {rid for rid, run in runs.items() if build_run_has_pr(run, pr_urls)}
    deploying = bool(candidates) and _has_deploying_pipeline(section_07_confirmed_pipelines(conn, org_id))
    for r in rows:
        r["can_check_deployment"] = deploying and r.get("kind") == "run" and r.get("run_id") in candidates
    return rows

def audit_report_view(conn, org_id: str, report: dict) -> dict:
    """A stored `critical_promises` row for the screen: the report text, its findings, and the
    delta against the previous report for the same repo connection (new / still broken /
    resolved, keyed on promise id — same rule as the CLI's `_format_audit_delta`)."""
    findings = json.loads(report.get("findings_json") or "[]")
    older = [
        r for r in db.list_audit_reports(conn, report["kind"], tenant_id=org_id, limit=50)
        if r.get("repo_connection_id") == report.get("repo_connection_id")
        and r["created_at"] < report["created_at"]
    ]
    delta = None
    if older:
        before = {f["id"]: f for f in json.loads(older[0].get("findings_json") or "[]")}
        now = {f["id"]: f for f in findings}
        delta = {
            "previous_report_id": older[0]["report_id"],
            "new": [now[i] for i in now if i not in before],
            "still_broken": [now[i] for i in now if i in before],
            "resolved": [before[i] for i in before if i not in now],
        }
    return {
        "report_id": report["report_id"],
        "run_id": report.get("run_id"),
        "repo_connection_id": report.get("repo_connection_id"),
        "created_at": report["created_at"],
        "report": report.get("narrative") or "",
        "findings": findings,
        "delta": delta,
    }


def audit_report_markdown(view: dict) -> str:
    """The stored report (limits line first) plus the delta, as one markdown document."""
    lines = [view["report"]]
    d = view["delta"]
    lines += ["", "## Since the previous report", ""]
    if d is None:
        lines.append("No previous report — every finding is new.")
    else:
        for title, key in (("New", "new"), ("Still broken", "still_broken"), ("Resolved", "resolved")):
            lines.append(f"**{title} ({len(d[key])})**")
            lines += [f"- {f['claim']}" for f in d[key]] or ["- (none)"]
            lines.append("")
    return "\n".join(lines)


def _mark_onboarding_queued(conn, org_id: str, repo: dict, job_id: str) -> None:
    """phase-b/40 VD2: a hosted job that exists is shown as `queued` in the checklist from
    the moment it is enqueued, carrying its `job_id` so the job runner can fail it if the
    job dies before the onboard writes its own state. Existing `steps` are kept."""
    raw = repo.get("onboarding_state")
    state = json.loads(raw) if raw else {"steps": {}}
    state.update({"status": "queued", "job_id": job_id})
    db.update_repo_connection_onboarding_state(conn, org_id, repo["id"], json.dumps(state))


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


def _pr_link_entry(url: str, source: str) -> dict:
    """One PR link as stored (ADR 0229 §1). Raises `ValueError` on a non-GitHub-PR link."""
    from agent_core.integrations.github_pr import parse_pr_url

    ref = parse_pr_url(url)
    return {
        "url": f"https://github.com/{ref.owner}/{ref.repo}/pull/{ref.number}",
        "repo": f"{ref.owner}/{ref.repo}",
        "number": ref.number,
        "source": source,
        "added_at": _now_iso(),
    }


def request_pr_links(dossier: Optional[dict]) -> List[dict]:
    """This request's PR links, oldest first (ADR 0229 §2) — the only reader of "the
    request's PRs". A pre-0229 row carries only `dossiers.pr_url` and reads as a one-link
    list; a link that is not a GitHub PR link (none can be added since 2026-09-30) is
    skipped rather than failing the read."""
    if not dossier:
        return []
    _, meta = split_dossier_claims(dossier.get("claims_json"))
    if "pr_links" in meta:
        return list(meta["pr_links"] or [])
    if dossier.get("pr_url"):
        try:
            return [_pr_link_entry(dossier["pr_url"], "request")]
        except ValueError:
            return []
    return []


def set_request_pr_links(
    conn, org_id: str, dossier_id: str, *, add: Optional[str] = None, remove: Optional[str] = None,
    source: str = "manual",
) -> Optional[List[dict]]:
    """The only writer of a request's PR links (ADR 0229 §1–§2): drop `remove`, then append
    `add` unless the same link is already there. Keeps `dossiers.pr_url` = the newest link,
    only for single-link surfaces (an approval row, a notification). Returns the new list,
    or `None` for an unknown request. Raises `ValueError` on a non-GitHub-PR `add`."""
    dossier = db.get_dossier(conn, org_id, dossier_id)
    if not dossier:
        return None
    links = request_pr_links(dossier)
    if remove:
        try:
            gone = _pr_link_entry(remove, source)["url"]
        except ValueError:
            gone = remove.strip()
        links = [l for l in links if l["url"] != gone]
    if add:
        entry = _pr_link_entry(add, source)
        if all(l["url"] != entry["url"] for l in links):
            links.append(entry)
    merge_dossier_meta(conn, org_id, dossier_id, {"pr_links": links})
    db.update_dossier_pr_url(conn, None, dossier_id, links[-1]["url"] if links else None, tenant_id=org_id)
    return links


# ADR 0230 §3: the app's goal review of each PR link, in the request's meta keyed by the
# link URL — never inside `pr_links` (whose only writer is `set_request_pr_links`).
PR_REVIEWS_META_KEY = "pr_reviews"
PR_GOAL_REVIEW_ACTION = "pr-goal-review"


def request_pr_reviews(dossier: Optional[dict]) -> Dict[str, dict]:
    """The stored goal review of each of this request's **current** PR links, keyed by URL
    (ADR 0230 §3) — a link removed from the request drops out here, so its review is no
    longer shown (its GitHub comment stays)."""
    if not dossier:
        return {}
    _, meta = split_dossier_claims(dossier.get("claims_json"))
    stored = meta.get(PR_REVIEWS_META_KEY) or {}
    return {l["url"]: stored[l["url"]] for l in request_pr_links(dossier) if l["url"] in stored}


def set_pr_review(conn, org_id: str, dossier_id: str, url: str, patch: dict) -> Optional[dict]:
    """The only writer of `pr_reviews` (ADR 0230 §3): merge `patch` into one link's entry,
    reading the request fresh so a concurrent write to another key is kept."""
    dossier = db.get_dossier(conn, org_id, dossier_id)
    if not dossier:
        return None
    _, meta = split_dossier_claims(dossier.get("claims_json"))
    reviews = dict(meta.get(PR_REVIEWS_META_KEY) or {})
    entry = {**(reviews.get(url) or {}), **patch}
    reviews[url] = entry
    merge_dossier_meta(conn, org_id, dossier_id, {PR_REVIEWS_META_KEY: reviews})
    return entry


def pr_reviews_view(conn, org_id: str, dossier: dict) -> Dict[str, dict]:
    """`request_pr_reviews`, served to the page: an entry still marked queued/running with
    no job left in flight (the worker died) reads as failed with a plain reason — never a
    spinner that never ends, and Review again is offered again."""
    view = {}
    for url, entry in request_pr_reviews(dossier).items():
        entry = dict(entry)
        if entry.get("status") in ("queued", "running") and not pr_goal_review_in_flight(conn, org_id, dossier["id"], url):
            entry["status"] = "failed"
            entry["error"] = entry.get("error") or "The review stopped before it finished. Press Review again."
        view[url] = entry
    return view


def pr_goal_review_in_flight(conn, org_id: str, dossier_id: str, url: str) -> bool:
    """A queued or running `pr-goal-review` job for this request's link — one at a time."""
    for status in ("queued", "running"):
        for job in db.list_jobs(conn, org_id, status=status):
            if (
                job["action"] == PR_GOAL_REVIEW_ACTION
                and _job_argv_value(job, "--dossier-id") == dossier_id
                and _job_argv_value(job, "--pr-url") == url
            ):
                return True
    return False


def enqueue_pr_goal_review(
    conn, org_id: str, dossier_id: str, url: str, *, trigger: str, initiated_by: Optional[str] = None,
) -> Optional[str]:
    """Queue one goal review of one PR link (ADR 0230 §2/§5) — a hosted job, never in the
    request path (ADR 0059). `None` when one is already queued or running for that link.
    The entry is marked `queued` first; an earlier result stays shown until the new one
    lands."""
    if pr_goal_review_in_flight(conn, org_id, dossier_id, url):
        return None
    set_pr_review(conn, org_id, dossier_id, url, {
        "status": "queued", "trigger": trigger, "requested_at": _now_iso(), "error": None,
    })
    argv = ["--org-id", org_id, "--dossier-id", dossier_id, "--pr-url", url]
    return db.create_job(
        conn, org_id, action=PR_GOAL_REVIEW_ACTION, args_json=json.dumps({"argv": argv}),
        initiated_by=initiated_by,
    )


def release_readiness_live(dossier: dict, approvals: List[dict]) -> bool:
    """Is this open request at Release readiness (ADR 0230 §2)? Sequenced: it is the live
    stage (Verification has passed). Legacy: its closing go/no-go has opened."""
    if not dossier or dossier.get("status") != "open":
        return False
    if request_sequence(dossier, approvals)["live_stage"] == "release_readiness":
        return True
    scopes = [
        a for a in approvals
        if a.get("run_id") and a["run_id"] == dossier.get("primary_run_id") and a["type"] == "feature_scope"
    ]
    return len(scopes) >= 2


def enqueue_pr_goal_reviews(conn, org_id: str, dossier_id: str) -> List[str]:
    """ADR 0230 §2: once Release readiness is live, every PR link on the request with no
    review yet gets one — at go-live, and once for a link added later. Idempotent: a link
    with any stored entry is never auto-reviewed again (Review again is the only re-run)."""
    dossier = db.get_dossier(conn, org_id, dossier_id)
    if not dossier or not release_readiness_live(dossier, db.list_approvals(conn, org_id)):
        return []
    _, meta = split_dossier_claims(dossier.get("claims_json"))
    stored = meta.get(PR_REVIEWS_META_KEY) or {}
    jobs = []
    for link in request_pr_links(dossier):
        if link["url"] in stored:
            continue
        job_id = enqueue_pr_goal_review(conn, org_id, dossier_id, link["url"], trigger="release_readiness")
        if job_id:
            jobs.append(job_id)
    return jobs


def derive_pr_url(conn, org_id: str, repo: Optional[str], pr_number: int, packet: Optional[dict]) -> Optional[str]:
    """The PR link for a native build report, which carries only a repo name and a number.
    The packet's first repo connection wins; without one, the report's `repo` must match
    exactly one of the org's connections. GitHub only — `parse_pr_url` is GitHub-only, so
    any other host returns `None` and the request page asks for the link by hand."""
    rc = None
    ids = (packet or {}).get("repo_connection_ids") or []
    if ids:
        rc = db.get_repo_connection(conn, org_id, ids[0])
    elif repo:
        want = repo.strip().lower()
        matches = []
        for c in db.list_repo_connections(conn, org_id):
            name = (_repo_full_name_from_remote_url(c.get("remote_url") or "") or "").lower()
            if name == want or name.endswith("/" + want):
                matches.append(c)
        rc = matches[0] if len(matches) == 1 else None
    if not rc or (rc.get("provider") or "").lower() != "github":
        return None
    full_name = _repo_full_name_from_remote_url(rc.get("remote_url") or "")
    return f"https://github.com/{full_name}/pull/{int(pr_number)}" if full_name else None


def _build_tenant_config_dict(conn, org_id: str) -> dict:
    """A `TenantConfig`-shaped dict (unit P7, ADR 0065 §3) for one hosted org
    (`org_id ≡ tenant_id`): installation id / ADO fields from the
    `org_runtime_config` store, `repos` from the org's `repo_connections`, `environment`
    carrying only the secret-store binding **reference** (ADR 0015 — never a resolved
    secret). Artifact URIs are absent by design: a hosted org's artifacts come from the
    per-run cache (ADR 0015)."""
    from agent_core.models.tenant import TenantConfig

    row = db.get_org_runtime_config(conn, org_id) or {}
    repos = []
    repo_connection_ids = []
    for rc in db.list_repo_connections(conn, org_id):
        full_name = _repo_full_name_from_remote_url(rc.get("remote_url") or "")
        if full_name:
            repos.append(full_name)
            repo_connection_ids.append(rc["id"])

    provider = row.get("cloud_provider")
    environment = None
    if provider:
        environment = {"tenant_id": org_id, "cloud_provider": provider}
        binding_field = CLOUD_BINDING_FIELD.get(provider)
        if binding_field:
            environment[provider] = {binding_field: row.get(binding_field)}

    config = TenantConfig(
        tenant_id=org_id,
        github_installation_id=row.get("github_installation_id"),
        repos=repos,
        repo_connection_ids=repo_connection_ids,
        environment=environment,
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
    """The closing go/no-go (D5's "bookending") is the dossier's single mandatory
    close-time human touchpoint — the second of ADR 0094 §7's two unconditional stops
    (the first being level-1). It opens once every *required* section is resolved
    (`ratified` or, for a section whose persona is not in the ratified set, `not_required`
    — unit D10, ADR 0100 §3) and no persona gate is still pending.

    It is a second `feature_scope` approval, assigned to `business_stakeholder` when that
    persona is in the ratified set, otherwise to the `product_manager` who owns level-1
    (fallback signer, unit D10; ADR 0151 §1 — the close decision itself is never conditional even when
    every persona gate is). Unassigned ⇒ an org admin substitutes, like any dossier gate."""
    dossier = db.get_dossier(conn, org_id, dossier_id)
    if not dossier or dossier["status"] != "open" or not dossier["primary_run_id"]:
        return
    run_id = dossier["primary_run_id"]
    sections = json.loads(dossier["sections_json"])
    if any(sections.get(s) not in _SECTION_RESOLVED_FOR_CLOSE for s in ("01", "03", "11", "12", "10")):
        return
    run_approvals = [a for a in db.list_approvals(conn, org_id) if a["run_id"] == run_id]
    # every approvals-backed persona gate (incl. the opening feature_scope) must be
    # resolved before the go/no-go can be the next thing to act on. `"feature_spec"` is
    # listed explicitly: no longer opened (ADR 0151 §1), but a legacy pending one still
    # holds the close until the PM resolves it (spec phase-d/30 VD5).
    seq = request_sequence(dossier, db.list_approvals(conn, org_id))
    if seq["sequenced"]:
        # spec phase-b/57: gates open in turn, so "none pending" proves nothing — close waits
        # until the sequence is exhausted (a not-yet-open step is still live-to-be).
        # spec phase-b/82 (ADR 0220 §1): a stage with no turn of its own (Implementation
        # waiting on its PR) or one held by a question has no live step but is still live.
        if seq["live"] is not None or seq["live_stage"] not in (None, "release_readiness"):
            return
    elif any(
        a["status"] == "pending"
        and a["type"] in (*RATIFIED_PERSONA_APPROVAL_GATE.values(), "feature_spec")
        for a in run_approvals
    ):
        return
    # ADR 0230 §1 (supersedes ADR 0179): close no longer waits for any merge decision —
    # merging happens in GitHub. The PR goal review is advisory and never holds it.
    existing_scope = [a for a in run_approvals if a["type"] == "feature_scope"]
    if any(g["status"] == "pending" for g in existing_scope):
        return
    if len(existing_scope) >= 2:
        return  # opening + closing feature_scope already exist
    persona_claims = dossier_persona_claims(dossier)
    ratified = set(dossier_required_personas(dossier)["ratified"] or [])
    signer = "business_stakeholder" if "business_stakeholder" in ratified else LEVEL_1_DECISION_PERSONA
    closing_gate_id = db.create_approval(
        conn, run_id, "feature_scope", None,
        persona=signer, assigned_to=persona_claims.get(signer), tenant_id=org_id,
    )
    # ADR 0218 §3 Correction 2026-09-27 (found in code review after the Implementation/
    # legacy flush gaps): `release_readiness` has `signers: []` by the same design as
    # `implementation` (both read via a bespoke `stage_gate_passed`/`section_artifact_ready`
    # branch, never a signer tuple), so it can never be a sequenced `live_stage` either —
    # `_open_next_sequence_step`'s flush never fires for it. This closing-gate open IS
    # release_readiness's one real "this stage is live" moment, the same shape as
    # `cmd_build`'s implementation-stage flush, so it is flushed here instead.
    flush_pending_stage_questions(conn, org_id, dossier_id, "release_readiness")
    # ADR 0230 §2: the same moment is when every PR link gets its goal review (a legacy
    # request has no live stage, so this is its only go-live).
    enqueue_pr_goal_reviews(conn, org_id, dossier_id)
    # unit U14 (ADR 0192 §2): the version the closing go/no-go reads — every input at its
    # most-real by now, and the guarantee that a no-PR request has a score row by go/no-go
    # time. A scoring failure must not strand the gate that was just opened.
    try:
        from agent_monitoring import feature_score

        feature_score.rescore(conn, org_id, dossier_id, created_by="system:closing_gate")
    except Exception:  # noqa: BLE001 - surfaced-not-enforced; never blocks the gate-open
        logger.exception("closing-gate rescore failed for dossier %s", dossier_id)
    # unit S6 trigger 2 (Review Note 12): if the closing signer is on auto, resolve it
    # from a model recommendation like the opening one. `product_manager` is not a covered
    # persona (ADR 0151), so the fallback path is always human — this is a no-op then.
    _enqueue_auto_persona_decision(conn, org_id, dossier["id"], signer, closing_gate_id)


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
    # ADR 0229 §4: a delegation left over for QA is ignored — QA is always a person
    if persona not in delegations or persona == "qa_test_owner":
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


def _experience_snapshot(conn, org_id: str, dossier: dict) -> dict:
    """Deterministic outcome snapshot for an `experience_entries.payload_json` (unit D18,
    ADR 0112 §2). Built only from rows that already exist — the dossier's work kind and
    request text, the sections it actually ratified, the gates resolved on its primary
    run and the verb each carried, its runs, and the D8 drift classifications. No LLM,
    no new free-text field."""
    try:
        sections = json.loads(dossier.get("sections_json") or "{}")
    except (TypeError, ValueError):
        sections = {}
    ratified = {
        s: st for s, st in sections.items()
        if st == "ratified" and not s.startswith("__")
    }

    gates: list = []
    run_id = dossier.get("primary_run_id")
    if run_id:
        for a in db.list_approvals(conn, org_id):
            if a.get("run_id") == run_id and a.get("status") in ("approved", "rejected"):
                gates.append({
                    "type": a.get("type"),
                    "decision": a.get("decision"),
                    "status": a.get("status"),
                    "resolved_by": a.get("resolved_by"),
                    "reason": a.get("reason"),
                })

    runs = [
        r["run_id"] for r in db.list_runs(conn, org_id, limit=200)
        if r.get("dossier_id") == dossier["id"]
    ]
    if run_id and run_id not in runs:
        runs.append(run_id)

    drift: list = []
    try:
        for a in db.find_drift_checks(conn, org_id, dossier_id=dossier["id"]):
            payload = json.loads(a.get("patch_data") or "{}")
            drift.append({
                "arc42_section": payload.get("arc42_section"),
                "classification": payload.get("classification") or a.get("status"),
            })
    except Exception:  # noqa: BLE001 - best-effort snapshot; a missing drift row is not a failure
        pass

    return {
        "work_kind": dossier.get("work_kind"),
        "request_text": dossier.get("request_text"),
        "ratified_sections": ratified,
        "gates": gates,
        "runs": runs,
        "drift_checks": drift,
    }


def _record_experience_entry(
    conn,
    org_id: str,
    dossier: dict,
    *,
    event: str,
    decision: Optional[str] = None,
    reason: Optional[str] = None,
    conditions_json: Optional[str] = None,
    extra: Optional[dict] = None,
) -> None:
    """Best-effort write of one `experience_entries` row (unit D18, ADR 0112 §2/§3).
    Wrapped in the same narrow try/except the close path uses for the D8 benchmark
    bookkeeping: **a failure to record experience may never fail a close, a kill, or a
    recycle** (spec Review Note 5). `work_kind` is copied from `dossiers.work_kind`
    (VD4); a pre-D15 dossier with no kind is recorded as `other`."""
    try:
        payload = _experience_snapshot(conn, org_id, dossier)
        if extra:
            payload.update(extra)
        work_kind = dossier.get("work_kind") or "other"
        db.write_experience_entry(
            conn,
            org_id,
            dossier_id=dossier["id"],
            work_kind=work_kind,
            event=event,
            payload=payload,
            sequence=db.next_experience_sequence(conn, org_id, dossier["id"]),
            decision=decision,
            reason=reason,
            conditions_json=conditions_json,
        )
        # unit D18 (ADR 0112 §4, VD6/VD8, spec phase-d/27 `tasks/03` Step 5): a terminal
        # close or kill enqueues one `compile-skills` job — the orchestrator runs the
        # model call as `agent-cli`, never the hosted backend (ADR 0015). A `recycled`
        # write enqueues NOTHING (VD6/VD8 — a recycle is not a compile trigger).
        # Best-effort: an enqueue failure may never block the close/kill (Review Note 5).
        if event in ("closed", "killed"):
            db.create_job(
                conn,
                org_id,
                action="compile-skills",
                args_json=json.dumps({"argv": ["--tenant", org_id, "--work-kind", work_kind]}),
                initiated_by="skill-compile",
            )
    except Exception:  # noqa: BLE001 - surfaced-not-enforced; never blocks the close/kill/recycle
        logger.exception("experience entry (%s) failed for dossier %s", event, dossier.get("id"))


def _is_closing_go_no_go(conn, org_id: str, approval: dict, dossier: dict) -> bool:
    """Whether this `feature_scope` approval is the closing go/no-go, not the opening one.
    The one rule — approve closes on it, kill closes on it, send-back is refused on it
    (ADR 0230 2026-10-03 correction note)."""
    if approval["type"] != "feature_scope":
        return False
    prior_resolved_scope = [
        a for a in db.list_approvals(conn, org_id)
        if a["run_id"] == approval["run_id"] and a["type"] == "feature_scope"
        and a["id"] != approval["id"]
        # spec phase-b/57: a sent-back opening scope gate is re-lived, so on a sequenced
        # request a rejected row is not "the opening one already resolved"
        and a["status"] in (("approved",) if stored_signoff_order(dossier) is not None else ("approved", "rejected"))
    ]
    # The closing go/no-go is the second feature_scope resolved on this dossier — or,
    # when `business_stakeholder` was not in the ratified set, the *only* one (§01 was
    # marked `not_required` at level-1 approval, unit D10, ADR 0100 §3).
    return bool(prior_resolved_scope) or json.loads(dossier["sections_json"]).get("01") in _SECTION_RESOLVED_FOR_CLOSE


_CLOSING_GO_NO_GO_NO_SEND_BACK = (
    "The final go/no-go can't be sent back. Leave it pending while the fix is made and add the "
    "new PR link; approve when the review looks right, or kill it."
)


def _refuse_closing_go_no_go_send_back(conn, org_id: str, approval: dict) -> None:
    """ADR 0230 2026-10-03 correction note: Release readiness has no signer to re-open the
    closing go/no-go, so `reject`/`recycle` would strand the request. Refused before any write."""
    if approval["type"] != "feature_scope" or not approval.get("run_id"):
        return
    dossier = db.get_dossier_by_run_id(conn, org_id, approval["run_id"])
    if dossier and _is_closing_go_no_go(conn, org_id, approval, dossier):
        raise HTTPException(status_code=422, detail=_CLOSING_GO_NO_GO_NO_SEND_BACK)


def _approve_dossier_gate(
    conn, approval: dict, org_id: str, resolved_by: str, identity: "Identity", *, decision: str = "approve"
) -> dict:
    dossier = db.get_dossier_by_run_id(conn, org_id, approval["run_id"]) if approval["run_id"] else None
    if not dossier:
        raise LookupError(f"No dossier found for approval {approval['id']}")
    _require_assigned_or_substitute(conn, dossier, approval["persona"], identity)

    if approval["type"] == "test_coverage":
        # ADR 0207 2026-10-03 note: approving QA's sign-off also signs the dossier's current
        # test plan — one decision, one card — mirroring `_approve_feature_spec_build_approval`.
        # Same "current" rule as `_test_coverage_test_plan`: the newest version.
        plans = db.list_packets(conn, org_id, subject_type="dossier", subject_id=dossier["id"], type="test_plan")
        test_plan = plans[-1] if plans else None
        if test_plan and test_plan["status"] not in ("signed", "superseded", "withdrawn"):
            db.sign_packet(conn, org_id, test_plan["id"], signed_by=resolved_by)
            # As `api_sign_packet`: closes the 'VyomGrid · QA sign-off' check. Best-effort —
            # a failure here never fails the approval.
            try:
                enqueue_qa_check_job(conn, org_id, dossier["id"], "success", None, resolved_by)
            except Exception:
                logger.exception("qa-check enqueue failed for signed test_plan %s", test_plan["id"])

    db.resolve_approval(conn, approval["id"], status="approved", resolved_by=resolved_by)

    if approval["type"] == "feature_scope":
        sections = json.loads(dossier["sections_json"])
        if _is_closing_go_no_go(conn, org_id, approval, dossier):
            db.close_dossier(conn, org_id, dossier["id"])
            # unit D8 (ADR 0094 §5, `tasks/09`): write what the work really reached. No
            # person is asked about a difference from the prediction (ADR 0250 §1) — it goes
            # into the session digest's "Not met at close". Never fails the close — a
            # benchmark bookkeeping error must not block a feature.
            try:
                from agent_monitoring import benchmark

                closed_dossier = db.get_dossier(conn, org_id, dossier["id"])
                benchmark.write_actual_touches(conn, org_id, closed_dossier)
            except Exception:  # noqa: BLE001 - surfaced-not-enforced; never blocks the close
                logger.exception("benchmark close-time bookkeeping failed for dossier %s", dossier["id"])
            # unit D18 (ADR 0112 §2/§3, spec phase-d/27 `tasks/01`): the terminal close is
            # a completed execution — record its outcome as one `experience_entries` row.
            # Best-effort (Review Note 5): a recording failure must not block the close.
            _record_experience_entry(
                conn, org_id, db.get_dossier(conn, org_id, dossier["id"]) or dossier,
                event="closed", decision=decision,
            )
            # unit U43 (ADR 0235 §1, spec phase-b/86 VD4): only this closing go/no-go — a
            # shipped close — enqueues the update job; the worker runs it (ADR 0015). Kill,
            # recycle and the admin hand-close never reach here. It may never block the close.
            try:
                db.create_job(
                    conn, org_id, action="close-update",
                    args_json=json.dumps({"argv": ["--org-id", org_id, "--dossier-id", dossier["id"]]}),
                    initiated_by=resolved_by,
                )
            except Exception:  # noqa: BLE001 - surfaced-not-enforced; never blocks the close
                logger.exception("failed to enqueue close-update job for dossier %s", dossier["id"])
        else:
            sections["01"] = "ratified"
            db.update_dossier_sections(conn, org_id, dossier["id"], sections)
            _open_next_sequence_step(conn, org_id, dossier["id"])
    else:
        sections = json.loads(dossier["sections_json"])
        # `ux_intent` (unit D10) and `security_review` (unit D17) are section-less persona
        # gates — the UX Designer signs the feature's UX intent and Security / Compliance
        # signs its non-negotiable constraints, neither a baseline section — so they flip
        # nothing here; `_maybe_open_closing_gate` below is all that runs.
        arc42 = DOSSIER_GATE_SECTION.get(approval["type"])
        if arc42:
            sections[arc42] = "ratified"
            db.update_dossier_sections(conn, org_id, dossier["id"], sections)
        _open_next_sequence_step(conn, org_id, dossier["id"])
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


def _approve_close_proposal(conn, approval: dict, org_id: str, resolved_by: str) -> dict:
    """Approve a sign-off card that holds a proposal (ADR 0237 §1, spec phase-b/86 VD12): the
    section is written here, at the signature, never at close. Order matters (Review Notes 7–9):
    refuse if moved → point this card at the next version (so the ADR 0168 withdraw inside the upsert
    skips it) → upsert → stale older signatures (before the card resolves, so no duplicate gate) →
    copy the marks the card showed → `_approve_section_ratification`, the only writer of `ratified`.
    A failure after the upsert leaves the section at the new version and this card pending at it, so
    pressing Approve again completes it. Every function called here is unchanged."""
    payload = json.loads(approval["patch_data"] or "{}")
    proposal = payload["close_proposal"]
    section_key, product_id = payload["arc42_section"], proposal["product_id"]
    section = db.get_baseline_section(conn, org_id, product_id, section_key)
    version = section["version"] if section else 0
    if version != payload.get("target_version"):
        raise ValueError(
            f"section {section_key} is now v{version}, but this ratification gate was opened "
            f"against v{payload.get('target_version')} — open a fresh gate against the current version"
        )
    produced_by = f"close:{proposal['dossier_id']}"
    if section and section["text"] == proposal["proposed_text"] and section.get("produced_by") == produced_by:
        new = section  # an earlier Approve wrote the section and stopped: resume after the upsert
    else:
        payload["target_version"] = version + 1
        db.update_approval_patch_data(conn, approval["id"], json.dumps(payload))
        approval = dict(approval, patch_data=json.dumps(payload))
        new = db.upsert_baseline_section(
            conn, org_id, id=payload["baseline_section_id"], product_id=product_id, arc42_section=section_key,
            text=proposal["proposed_text"], produced_by=produced_by, input_digest=None,
        )
        if new["version"] != version + 1:
            # The proposed text equals the stored text: nothing to sign. Put the card back as it was.
            payload["target_version"] = version
            db.update_approval_patch_data(conn, approval["id"], json.dumps(payload))
            raise ValueError(f"section {section_key} already reads as this proposal — nothing to sign; reject the card")
        if section and section.get("input_digest") is not None:
            # Put the stored input digest back (same text, so a digest refresh only, no second
            # version bump), so an unchanged next understanding run digest-matches and leaves the
            # signed text alone.
            new = db.upsert_baseline_section(
                conn, org_id, id=payload["baseline_section_id"], product_id=product_id, arc42_section=section_key,
                text=proposal["proposed_text"], produced_by=produced_by, input_digest=section["input_digest"],
            )
    recompute_section_staleness(
        conn, org_id, repo_connection_id=product_id, arc42_section=section_key, current_version=new["version"]
    )
    return _approve_section_ratification(conn, approval, org_id, resolved_by)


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


def _reject_dossier_gate(
    conn, approval: dict, org_id: str, reason: str, resolved_by: str, decision: str = "reject",
) -> dict:
    db.resolve_approval(conn, approval["id"], status="rejected", reason=reason, resolved_by=resolved_by)
    if decision == "reject" and approval.get("run_id"):
        # spec phase-b/57 (ADR 0185 §5): a send-back parks the sequence — the same step is live again.
        dossier = db.get_dossier_by_run_id(conn, org_id, approval["run_id"])
        if dossier:
            _open_next_sequence_step(conn, org_id, dossier["id"])
    return db.get_approval(conn, org_id, approval["id"])


def _level_1_dossier(conn, approval: dict, org_id: str) -> dict:
    payload = json.loads(approval["patch_data"] or "{}")
    dossier = db.get_dossier(conn, org_id, payload.get("dossier_id"))
    if not dossier:
        raise LookupError(f"No dossier found for level-1 approval {approval['id']}")
    return dossier


def _handoff_view(packet: dict) -> dict:
    """Reshape a `type='repo_handoff'` packet row back into D8's per-repo hand-off
    response shape, byte-identical (unit D10, ADR 0099 §3 fold, spec phase-d/19
    `tasks/01` Step 6) — including `section_05_version`, the version-stamp field name
    the SPA reads."""
    return {
        "id": packet["id"],
        "tenant_id": packet["tenant_id"],
        "dossier_id": packet["subject_id"],
        "repo_connection_id": packet["repo_connection_ids"][0] if packet["repo_connection_ids"] else None,
        "document_json": json.dumps(packet["payload_json"]),
        "section_05_version": packet["signed_against"],
        "created_at": packet["created_at"],
        "document": packet["payload_json"],
    }


def _proposed_persona_keys(dossier: dict) -> list:
    """The persona keys of the computed (proposed) set stored on a dossier (unit D10)."""
    return [e["persona"] for e in dossier_required_personas(dossier)["proposed"] if e.get("persona")]


def _build_run_report_text(conn, run_id: str) -> str:
    """The Feature Build run's test-run evidence as readable text. `runs` stores only
    `report_chars`, so the text itself comes out of that run's `context_snapshots` row —
    the `feature_build` block (`agent_core.context.context_bus.FeatureBuildResult`).
    Best-effort by construction: a missing or unparseable snapshot yields `""`, never an
    exception, because a gate must still open."""
    try:
        raw = db.get_context_snapshot(conn, run_id)
        build = (json.loads(raw) if raw else {}).get("feature_build") or {}
    except Exception:  # noqa: BLE001 - display evidence, never a reason to block a gate
        return ""
    if not build:
        return ""
    lines = [f"Build status: {build.get('status') or 'unknown'}"]
    if build.get("test_command"):
        lines.append(f"Test command: {' '.join(build['test_command'])}")
    if build.get("tests_passed") is not None:
        lines.append(f"Tests passed: {build['tests_passed']}")
    if build.get("test_output"):
        lines.append(f"\nTest output:\n{build['test_output']}")
    if build.get("self_check_report"):
        lines.append(f"\nSelf-check report:\n{build['self_check_report']}")
    return "\n".join(lines)


def _repo_matches(link_repo: str, run_repo: str) -> bool:
    """`owner/name` against a run's repo, which a native report often gives as a bare
    directory name — full names compare whole, otherwise the tails compare (the same tail
    rule `derive_pr_url` and `qe_draft._resolve_repo_connection` use)."""
    a, b = (link_repo or "").strip().lower(), (run_repo or "").strip().lower()
    if not a or not b:
        return False
    if "/" in a and "/" in b:
        return a == b
    return a.split("/")[-1] == b.split("/")[-1]


def request_build_evidence(conn, org_id: str, dossier: Optional[dict]) -> Optional[dict]:
    """The Feature Build test-run evidence for THIS request (ADR 0216 correction
    2026-09-30 (c), ADR 0229) — the one lookup behind the Verification must-exist check,
    the evidence a `test_coverage` gate carries, U28's version, §10's shown status and the
    request read. ADR 0073's shape: evidence attaches to the gate's `patch_data`, never to a
    section's text; no new table.

    A run counts when it is `succeeded`, a `FEATURE_BUILD_ACTIONS` action, in this org, and
    **belongs to this request** — its `dossier_id` is the request, or its `packet_id` is one
    of the request's packets — **and** its repo + PR number match one of the request's PR
    links (`request_pr_links`). A hosted `build` run naming neither dossier nor packet keeps
    the old org + PR-number match. `list_runs` is newest first, so each link gets its newest
    build; `build_evidence` is the newest overall.

    **No match returns `None`**, so a gate carries no evidence key at all — not an empty
    object that reads like evidence."""
    links = request_pr_links(dossier)
    if not links:
        return None
    packets = {
        p["id"]: p for p in db.list_packets(conn, org_id, subject_type="dossier", subject_id=dossier["id"])
    }
    by_link: dict = {}
    for r in db.list_runs(conn, org_id, status="succeeded", limit=200):
        if r.get("action") not in FEATURE_BUILD_ACTIONS or not r.get("pr_number"):
            continue
        dossier_run, packet_id = r.get("dossier_id"), r.get("packet_id")
        if dossier_run is None and packet_id is None:
            if r.get("action") != "build":
                continue
            candidates = [l for l in links if l["number"] == r["pr_number"]]  # hosted: org + PR number
        else:
            if dossier_run != dossier["id"] and packet_id not in packets:
                continue
            repo = r.get("repo") or ""
            ids = (packets.get(packet_id) or {}).get("repo_connection_ids") or []
            if ids:
                rc = db.get_repo_connection(conn, org_id, ids[0])
                repo = _repo_full_name_from_remote_url((rc or {}).get("remote_url") or "") or repo
            candidates = [l for l in links if l["number"] == r["pr_number"] and _repo_matches(l["repo"], repo)]
        for link in candidates:
            by_link.setdefault(link["url"], {
                "run_id": r["run_id"],
                "status": r["status"],
                "pr_number": r["pr_number"],
                "pr_url": link["url"],
                "report": _build_run_report_text(conn, r["run_id"]),
            })
    if not by_link:
        return None
    builds = [by_link[l["url"]] for l in links if l["url"] in by_link]
    # dicts keep insertion order and runs arrive newest first: the first entry is the newest build
    return {"build_evidence": next(iter(by_link.values())), "builds": builds}


def _test_coverage_test_plan(conn, org_id: str, dossier: dict) -> Optional[dict]:
    """unit U18 ([ADR 0202](../../../docs/decisions/0202-the-test-plan-is-drafted-by-a-hosted-job-when-a-builds-pr-is-reported-never-inside-the-developers-build-command.md)
    §4, amending [ADR 0200](../../../docs/decisions/0200-the-test-plan-is-drafted-by-a-seventh-agent-the-qe-agent-never-by-a-regex.md)/
    [ADR 0201](../../../docs/decisions/0201-a-failed-qe-derivation-fails-open-with-a-visible-marker-and-auto-coverage-never-approves-a-model-drafted-test-plan.md)):
    the QE agent's drafted `test_plan` — or its failure marker — for a `test_coverage`
    gate's card. Read-only composition; writes nothing (the same discipline
    `request_build_evidence` above uses).

    Reads the dossier's current `test_plan` packet (draft or signed) first. When none
    exists, falls back to the newest `qe-draft` **run for this dossier** (joined by
    `dossier_id`, never a PR-number join — F7): a `failed` run's `error` surfaces as the
    marker even though it wrote no packet. Returns `None` when there is neither a packet
    nor a failed run (the gate predates the job, or it has not run yet) — the card then
    states plainly that nothing was drafted, rather than rendering an empty object."""
    packets = db.list_packets(
        conn, org_id, subject_type="dossier", subject_id=dossier["id"], type="test_plan",
    )
    current = packets[-1] if packets else None
    if current:
        payload = current.get("payload_json") or {}
        return {
            "packet_id": current["id"],
            "status": current["status"],
            "produced_by": current.get("produced_by"),
            "cases": payload.get("cases") or [],
            "coverage_notes": payload.get("coverage_notes"),
            "plain_summary": payload.get("plain_summary"),
        }
    run = next(
        (
            r for r in db.list_runs(conn, org_id, limit=200)
            if r.get("action") == "qe-draft" and r.get("dossier_id") == dossier["id"]
        ),
        None,
    )
    if run is None or run.get("status") != "failed" or not run.get("error"):
        return None
    return {"test_plan_error": run["error"]}


def _open_ratified_persona_gates(conn, org_id: str, dossier: dict, ratified: list) -> list:
    """Open one gate per persona in `ratified` (unit D10, ADR 0100 §3). **Reached only
    from `_approve_level_1_decision`** — the persona-set pass never self-applies (spec
    Review Note 7). Sections whose persona is *not* ratified are marked `not_required` so
    the close condition stays reachable (the dependency-bump path). Returns the approval
    ids opened."""
    ratified_set = set(ratified or [])
    opened: list = []
    sequenced = stored_signoff_order(dossier) is not None
    if not sequenced:  # legacy (grandfathered): one gate per ratified persona, all at once
        for persona in RATIFIED_PERSONA_APPROVAL_GATE:
            if persona in ratified_set:
                opened.append(_open_persona_gate(conn, org_id, dossier, persona))
    if sequenced:
        # A re-open that drops a stage while keeping its person ticked: that person's pending
        # gate has no turn any more, so withdraw it (same wording as the dropped-person case).
        for a in db.list_approvals(conn, org_id):
            persona = a.get("persona")
            if (
                a["run_id"] == dossier["primary_run_id"] and a["status"] == "pending"
                and persona in STAGE_OF_PERSONA and a["type"] == RATIFIED_PERSONA_APPROVAL_GATE.get(persona)
                and _stage_skipped(STAGE_OF_PERSONA[persona], dossier)
            ):
                db.resolve_approval(
                    conn, a["id"], status="withdrawn",
                    reason="its stage was removed from the request's path by a superseding level-1 decision",
                    resolved_by=None,
                )
    sections = json.loads(dossier["sections_json"])
    changed = False
    for section, persona in CONDITIONAL_SECTION_PERSONA.items():
        if persona not in ratified_set and sections.get(section) != "ratified":
            sections[section] = "not_required"
            changed = True
    # spec phase-b/82 (ADR 0220 §2, VD5): a section whose stage the stage path dropped is
    # not required either, so the close condition stays reachable — same marking as above.
    if sequenced:
        for signer in request_section_signers():
            if _stage_skipped(signer["stage"], dossier) and sections.get(signer["key"]) != "ratified":
                sections[signer["key"]] = "not_required"
                changed = True
    # ADR 0269 §4: a superseding level-1 that puts a section's person and stage back on the
    # path makes it required again — else a stage added back at a re-open passes unsigned.
    for signer in request_section_signers():
        if (
            sections.get(signer["key"]) == "not_required"
            and signer["persona"] in ratified_set
            and not _stage_skipped(signer["stage"], dossier)
        ):
            sections[signer["key"]] = "unstarted"
            changed = True
    if changed:
        db.update_dossier_sections(conn, org_id, dossier["id"], sections)
    if sequenced:  # spec phase-b/57: only the first live step opens; each resolve opens the next
        opened += _open_next_sequence_step(conn, org_id, dossier["id"])
    return opened


def _open_persona_gate(conn, org_id: str, dossier: dict, persona: str, *, notify: bool = False) -> str:
    """Create one persona's gate row (+ standing auto-delegation enqueue). `notify` fires
    `notify_approval_created` at the moment of opening — sequenced requests only (ADR 0185 §3)."""
    gate_type = RATIFIED_PERSONA_APPROVAL_GATE[persona]
    # Gap G4b / ADR 0136 §2: a `test_coverage` gate carries its dossier's Feature Build evidence.
    extra_patch_data = (
        request_build_evidence(conn, org_id, dossier)
        if gate_type == "test_coverage" else None
    )
    # unit U17 (ADR 0200/0201): the QE agent's drafted test_plan, or its failure marker,
    # rides beside build_evidence — a second key on the same dict, never a second gate.
    if gate_type == "test_coverage":
        test_plan = _test_coverage_test_plan(conn, org_id, dossier)
        if test_plan:
            extra_patch_data = dict(extra_patch_data or {}, test_plan=test_plan)
    # unit U25 (ADR 0212 §4, spec phase-b/73 VD5): `security_review`/`ux_intent` carry the
    # constraints/ux_intent halves the intake pass stored — same attach-at-open pattern as
    # `test_coverage`'s `build_evidence`/`test_plan` above, read from dossier meta, not
    # recomputed. Empty (or a pre-U25 dossier with neither key) omits the field, never `[]`.
    if gate_type in ("security_review", UX_INTENT_GATE):
        _, meta = split_dossier_claims(dossier.get("claims_json"))
        key = "constraints" if gate_type == "security_review" else "ux_intent"
        value = meta.get(key)
        if value:
            extra_patch_data = dict(extra_patch_data or {}, **{key: value})
    # unit U28 (ADR 0214 §1, spec phase-b/73 VD10): `test_coverage` points at its
    # artifacts rather than only copying them — `build_evidence` has no natural version
    # (it is the newest succeeded build run, not a versioned row), so its ref's version is
    # a content hash of the report; `test_plan` is a real packet, so its ref's version is
    # the packet's own monotonic version. The frozen copies above are kept as the
    # "version at open" record; the pointer is what a re-check reads (tasks/08).
    if gate_type == "test_coverage":
        refs = []
        if extra_patch_data and extra_patch_data.get("build_evidence"):
            refs.append({
                "kind": "build_evidence",
                "id": extra_patch_data["build_evidence"]["run_id"],
                "version": _content_hash(extra_patch_data["build_evidence"].get("report") or ""),
            })
        if extra_patch_data and extra_patch_data.get("test_plan", {}).get("packet_id"):
            refs.append({
                "kind": "test_plan",
                "id": extra_patch_data["test_plan"]["packet_id"],
                "version": _current_packet_version(conn, org_id, extra_patch_data["test_plan"]["packet_id"]),
            })
        if refs:
            extra_patch_data = dict(extra_patch_data or {}, artifact_refs=refs)
    approval_id = db.create_approval(
        conn, dossier["primary_run_id"], gate_type, dossier.get("pr_url"),
        persona=persona, assigned_to=dossier_persona_claims(dossier).get(persona),
        extra_patch_data=extra_patch_data, tenant_id=org_id,
    )
    # unit S6 (ADR 0053): auto coverage decides in its turn — the row only exists in its turn.
    _enqueue_auto_persona_decision(conn, org_id, dossier["id"], persona, approval_id)
    if notify:
        try:
            from agent_monitoring.notifications import notify_approval_created

            notify_approval_created(
                gate_type, dossier["primary_run_id"], pr_url=dossier.get("pr_url") or "",
                detail=f"Approval ID: {approval_id}", conn=conn, org_id=org_id, approval_id=approval_id,
            )
        except Exception:  # noqa: BLE001 - a channel outage degrades to the pull-based inbox
            pass
    return approval_id


def _open_next_sequence_step(conn, org_id: str, dossier_id: str) -> list:
    """Spec phase-b/57 (ADR 0185 §3): open the live step's gate if it is approvals-backed and has
    no pending row yet. Idempotent (never a double-open); a no-op for legacy requests, for the
    level-1 step, and for §11/§12 turns (section flip, no row). Also what re-lives a sent-back step.

    unit U36 (ADR 0218 §2, VD3): after (not instead of) the gate-opening logic above —
    the one choke point that flushes whichever `target_stage` just went live's
    `pending_stage_questions` queue, whether that turn is a gate row or a direct-ratify
    section flip. No second flush site exists anywhere else."""
    dossier = db.get_dossier(conn, org_id, dossier_id)
    if not dossier or dossier["status"] != "open" or not dossier["primary_run_id"]:
        return []
    approvals = db.list_approvals(conn, org_id)
    seq = request_sequence(dossier, approvals)
    opened: list = []
    if seq["sequenced"]:
        # spec phase-b/82 (ADR 0216 §4, ADR 0220 §1): every live signer of the live stage
        # gets its gate at once — each still opened only when no pending row of its type
        # exists, so a second call never double-opens.
        for live in seq["live_steps"]:
            if live["kind"] != "gate":
                continue
            gate_type = RATIFIED_PERSONA_APPROVAL_GATE[live["persona"]]
            if not any(
                a["run_id"] == dossier["primary_run_id"] and a["type"] == gate_type and a["status"] == "pending"
                for a in approvals
            ):
                opened.append(_open_persona_gate(conn, org_id, dossier, live["persona"], notify=True))
    live_stage = seq["live_stage"]
    if live_stage:
        flush_pending_stage_questions(conn, org_id, dossier_id, live_stage)
    elif not seq["sequenced"]:
        # ADR 0218 §3 Correction 2026-09-27 (owner ruling 2026-09-27): a legacy
        # (pre-sequence) dossier's live step carries no `stage` key at all
        # (`request_sequence`'s legacy branch returns `{"key", "persona", "kind":
        # "legacy", ...}`), so `live_stage` is always None here and no queued question
        # was ever drained for these dossiers — permanently stranded, same failure mode
        # as the sequenced-Implementation gap above. A legacy dossier has no single live
        # stage to match one at a time (it has no stored order at all), so every queued
        # stage is flushed at once instead.
        _, _legacy_meta = split_dossier_claims(dossier.get("claims_json"))
        for _stage_key in list((_legacy_meta.get(PENDING_STAGE_QUESTIONS_META_KEY) or {}).keys()):
            flush_pending_stage_questions(conn, org_id, dossier_id, _stage_key)
    # ADR 0230 §2: Release readiness live (or a link added while it is) — review each PR
    # link that has no review yet. Both link writers call this function.
    enqueue_pr_goal_reviews(conn, org_id, dossier_id)
    return opened


def advance_live_stage(conn, org_id: str, dossier_id: Optional[str], resolved_by: Optional[str] = None) -> None:
    """ADR 0267: open the live step's gate and queued questions, then release the held `level-2`
    jobs and the held Design run if nothing holds them now. Run after every act that can change
    what is live or what holds a run — a question answered, rejected or killed, an Analysis spec
    signed — and by Restart. Idempotent: each step skips what it already opened or queued."""
    if not dossier_id:
        return
    _open_next_sequence_step(conn, org_id, dossier_id)
    _release_held_level_2(conn, org_id, dossier_id, resolved_by)
    _release_held_design_run(conn, org_id, dossier_id, resolved_by)


def _withdraw_dropped_persona_gates(conn, org_id: str, dossier: dict, prev_ratified: list, new_ratified: list) -> list:
    """On a superseding level-1 (unit D10, ADR 0100 §6): a persona dropped from the
    ratified set has its still-**pending** gate marked `withdrawn` with a reason — never
    deleted, and with **no** downstream regeneration (Review Note 12). Already-resolved
    gates are left exactly as they are. Returns the withdrawn approval ids."""
    dropped = set(prev_ratified or []) - set(new_ratified or [])
    if not dropped:
        return []
    run_id = dossier["primary_run_id"]
    drop_gate_types = {RATIFIED_PERSONA_APPROVAL_GATE[p] for p in dropped if p in RATIFIED_PERSONA_APPROVAL_GATE}
    withdrawn: list = []
    for a in db.list_approvals(conn, org_id):
        if (
            a["run_id"] == run_id
            and a["status"] == "pending"
            and a["type"] in drop_gate_types
            and a.get("persona") in dropped
        ):
            db.resolve_approval(
                conn, a["id"], status="withdrawn",
                reason="persona removed from the ratified set by a superseding level-1 decision",
                resolved_by=None,
            )
            withdrawn.append(a["id"])
    return withdrawn


def _withdraw_dropped_repo_handoffs(conn, org_id: str, dossier: dict, effective_repos: list, approval_id: str) -> list:
    """ADR 0177 §4 (spec phase-b/50 VD9): a repo outside the ratified set has its **live**
    `repo_handoff` packet withdrawn (with the reason) and its **queued** `level-2` job
    cancelled. A claimed/running job is left alone — `require_admitted_packet` refuses the
    non-`signed` packet. Resolved history is never reached. Returns the withdrawn packet ids."""
    keep = set(effective_repos)
    withdrawn: list = []
    for p in db.list_packets(
        conn, org_id, subject_type="dossier", subject_id=dossier["id"], type="repo_handoff"
    ):
        if p["status"] == "withdrawn" or (p.get("repo_connection_ids") or [None])[0] in keep:
            continue
        db.withdraw_packet(
            conn, org_id, p["id"],
            reason=f"repo removed from the ratified set at level-1 (approval {approval_id})",
        )
        withdrawn.append(p["id"])
    if withdrawn:
        for job in db.list_jobs(conn, org_id, status="queued"):
            if job["action"] != "level-2":
                continue
            argv = json.loads(job["args_json"] or "{}").get("argv") or []
            if any(a == "--handoff-packet-id" and i + 1 < len(argv) and argv[i + 1] in withdrawn
                   for i, a in enumerate(argv)):
                db.cancel_job(conn, org_id, job["job_id"])
    return withdrawn


HELD_LEVEL_2_META_KEY = "held_level_2"


def _enqueue_level_2(org_id: str, packet_id: str, repo_connection_id: str, initiated_by: Optional[str] = None) -> None:
    from agent_core.orchestrator import enqueue_job

    # unit R19 tasks/05 (VD11): no `--repo-path` — `cmd_level_2` clones the
    # connection's repo itself, through `per_run_checkout`, never `/app`.
    enqueue_job(
        "level-2",
        ["--handoff-packet-id", packet_id, "--repo-connection-id", repo_connection_id],
        org_id,
        initiated_by=initiated_by,
    )


def _pending_intake_questions(conn, org_id: str, dossier_id: str) -> list:
    """What holds Analysis back (ADR 0242, widened by ADR 0246 N6): pending `planning_question`
    rows carrying an `intake` or `analysis` question, plus — while `analysis` is on the
    request's path — analysis questions still queued for it (they open when it goes live)."""
    held: list = [
        a for a in db.find_planning_question_approvals(conn, org_id, dossier_id=dossier_id)
        if a["status"] == "pending"
        and any(q.get("target_stage") in ("intake", "analysis")
                for q in (json.loads(a.get("patch_data") or "{}").get("questions") or []))
    ]
    dossier = db.get_dossier(conn, org_id, dossier_id)
    if dossier and not _stage_skipped("analysis", dossier):
        _, meta = split_dossier_claims(dossier.get("claims_json"))
        held += list((meta.get(PENDING_STAGE_QUESTIONS_META_KEY) or {}).get("analysis") or [])
    return held


def _release_held_level_2(conn, org_id: str, dossier_id: Optional[str], resolved_by: Optional[str] = None) -> None:
    """ADR 0242: once no intake question is pending, enqueue the `level-2` jobs level-1
    approval held — one per held hand-off (ADR 0103 §5). The meta entry is cleared before
    enqueueing, and a packet that is withdrawn or already has a `level-2` job is skipped,
    so a second answer or a re-run enqueues nothing."""
    if not dossier_id or _pending_intake_questions(conn, org_id, dossier_id):
        return
    dossier = db.get_dossier(conn, org_id, dossier_id)
    _, meta = split_dossier_claims((dossier or {}).get("claims_json"))
    held = list(meta.get(HELD_LEVEL_2_META_KEY) or [])
    if not held:
        return
    merge_dossier_meta(conn, org_id, dossier_id, {HELD_LEVEL_2_META_KEY: []})
    enqueued = _level_2_handoff_ids(conn, org_id)
    for entry in held:
        packet = db.get_packet(conn, org_id, entry["packet_id"])
        if not packet or packet["status"] == "withdrawn" or entry["packet_id"] in enqueued:
            continue
        _enqueue_level_2(org_id, entry["packet_id"], entry["repo_connection_id"], resolved_by)


def _level_2_handoff_ids(conn, org_id: str) -> set:
    """Every hand-off packet id some `level-2` job (any status) was queued for."""
    ids: set = set()
    for job in db.list_jobs(conn, org_id):
        if job["action"] != "level-2":
            continue
        argv = json.loads(job["args_json"] or "{}").get("argv") or []
        ids.update(argv[i + 1] for i, a in enumerate(argv) if a == "--handoff-packet-id" and i + 1 < len(argv))
    return ids


HELD_DESIGN_RUN_META_KEY = "held_design_run"


def _pending_design_questions(conn, org_id: str, dossier_id: str) -> list:
    """ADR 0246 (D2): what keeps the Design run from starting — pending `planning_question`
    rows carrying a `design` question, plus design questions still queued for the stage."""
    held: list = [
        a for a in db.find_planning_question_approvals(conn, org_id, dossier_id=dossier_id)
        if a["status"] == "pending"
        and any(q.get("target_stage") == "design"
                for q in (json.loads(a.get("patch_data") or "{}").get("questions") or []))
    ]
    dossier = db.get_dossier(conn, org_id, dossier_id)
    if dossier and not _stage_skipped("design", dossier):
        _, meta = split_dossier_claims(dossier.get("claims_json"))
        held += list((meta.get(PENDING_STAGE_QUESTIONS_META_KEY) or {}).get("design") or [])
    return held


def _create_design_run(conn, org_id: str, run: dict, initiated_by: Optional[str]) -> None:
    db.create_job(
        conn, org_id, action="plan",
        args_json=json.dumps({"argv": [
            "--phase", "design",
            "--analysis-packet-id", run["analysis_packet_id"],
            "--dossier-id", run["dossier_id"],
            "--org-id", org_id,
            "--repo-connection-id", run["repo_connection_id"],
        ]}),
        priority=0, timeout_seconds=DESIGN_TIMEOUT_SECONDS, initiated_by=initiated_by,
    )


def start_or_hold_design_run(
    conn, org_id: str, dossier_id: str, analysis_packet_id: str, repo_connection_id: str,
    initiated_by: Optional[str],
) -> bool:
    """ADR 0246 (D2): queue the Design `plan` run now, or — while a Design-stage question is
    still open — hold it on the dossier's meta for `_release_held_design_run`. Returns
    whether it was queued now."""
    run = {"analysis_packet_id": analysis_packet_id, "dossier_id": dossier_id, "repo_connection_id": repo_connection_id}
    if _pending_design_questions(conn, org_id, dossier_id):
        merge_dossier_meta(conn, org_id, dossier_id, {HELD_DESIGN_RUN_META_KEY: run})
        return False
    _create_design_run(conn, org_id, run, initiated_by)
    return True


def _release_held_design_run(conn, org_id: str, dossier_id: Optional[str], resolved_by: Optional[str] = None) -> None:
    """ADR 0246 (D2): once no Design-stage question is open, queue the Design run `start_or_hold_design_run`
    held. The meta entry is cleared before queueing, and a closed request or a packet that already has
    a Design job is skipped, so a second answer queues nothing."""
    if not dossier_id or _pending_design_questions(conn, org_id, dossier_id):
        return
    dossier = db.get_dossier(conn, org_id, dossier_id)
    _, meta = split_dossier_claims((dossier or {}).get("claims_json"))
    run = meta.get(HELD_DESIGN_RUN_META_KEY)
    if not run:
        return
    merge_dossier_meta(conn, org_id, dossier_id, {HELD_DESIGN_RUN_META_KEY: None})
    if not dossier or dossier["status"] != "open":
        return
    if _design_jobs(conn, org_id, run["analysis_packet_id"]):
        return
    _create_design_run(conn, org_id, run, resolved_by)


def _design_jobs(conn, org_id: str, analysis_packet_id: str) -> List[dict]:
    """Every Design `plan` job (any status) cut from this Analysis packet."""
    out = []
    for job in db.list_jobs(conn, org_id):
        if job["action"] != "plan":
            continue
        argv = json.loads(job["args_json"] or "{}").get("argv") or []
        if analysis_packet_id in argv and "design" in argv:
            out.append(job)
    return out


def _is_signed_analysis_spec(packet: Optional[dict]) -> bool:
    """A signed Analysis-phase `feature_spec` of a dossier — the packet whose sign hands the
    request to Design (ADR 0258 §1). The phase is the run's `context_manifest.phase`; a packet
    written before the manifest existed (unit U44) falls back to the Analysis run's own shape
    (unit U34): acceptance criteria filled and no spec text — a Design or Claude Code spec
    always carries `spec_markdown`."""
    if not (packet and packet.get("type") == "feature_spec" and packet.get("subject_type") == "dossier"
            and packet.get("status") == "signed"):
        return False
    payload = packet.get("payload_json") or {}
    phase = (payload.get("context_manifest") or {}).get("phase")
    if phase:
        return phase == "analysis"
    return bool(payload.get("acceptance_criteria")) and not payload.get("spec_markdown")


def queue_design_after_analysis_sign(conn, org_id: str, packet: dict, initiated_by: Optional[str]) -> bool:
    """ADR 0258 §1: once an Analysis spec is signed — by the §12 ratify or the packet Sign route —
    queue (or hold, ADR 0246) its Design run. Does nothing for any other packet, a closed request,
    a skipped Design stage, a packet with no repo, or a packet that already has a Design job.
    Returns whether it queued or held a run."""
    if not _is_signed_analysis_spec(packet):
        return False
    repo_connection_id = (packet.get("repo_connection_ids") or [None])[0]
    if not repo_connection_id:
        logger.warning(
            "Analysis packet %s signed but names no repo connection — Design run not enqueued", packet["id"],
        )
        return False
    dossier = db.get_dossier(conn, org_id, packet["subject_id"])
    if not dossier or dossier["status"] != "open" or _stage_skipped("design", dossier):
        return False
    if (_dossier_feature_spec_packet(conn, org_id, dossier) or {}).get("id") != packet["id"]:
        return False  # a superseded spec never starts Design
    if _design_jobs(conn, org_id, packet["id"]):
        return False
    start_or_hold_design_run(conn, org_id, dossier["id"], packet["id"], repo_connection_id, initiated_by)
    return True


def _live_handoffs(conn, org_id: str, dossier_id: str) -> List[dict]:
    """The request's signed, not-withdrawn `repo_handoff` packets — what level-1 hands to Analysis."""
    return [
        p for p in db.list_packets(conn, org_id, subject_type="dossier", subject_id=dossier_id, type="repo_handoff")
        if p["status"] == "signed"
    ]


_ACTIVE_JOB_STATUSES = ("queued", "running")
# ADR 0258 §2: the stages a server job feeds — the only ones that can stall, and restart.
_STALLABLE_STAGES = {"analysis": "Analysis", "design": "Design"}


def _request_jobs(conn, org_id: str, dossier_id: str) -> List[dict]:
    """Every job for this request, newest first: its argv names the dossier or one of its
    packets (a `level-2` job carries only its hand-off id)."""
    ids = {dossier_id} | {
        p["id"] for p in db.list_packets(conn, org_id, subject_type="dossier", subject_id=dossier_id)
    }
    out = []
    for job in db.list_jobs(conn, org_id):
        argv = json.loads(job["args_json"] or "{}").get("argv") or []
        if ids.intersection(argv):
            out.append(job)
    return sorted(out, key=lambda j: j.get("submitted_at") or "", reverse=True)


def _restart_plan(conn, org_id: str, dossier: dict, stage_key: str) -> list:
    """What "Restart this step" would start (ADR 0258 §3), as `(kind, packet_id, repo)` tuples —
    empty when nothing can be started. Repos matter only here: Analysis re-runs `level-2` for
    each hand-off whose repo has no spec yet; Design re-runs the Design run of the request's
    current signed Analysis spec."""
    if stage_key == "design":
        packet = _dossier_feature_spec_packet(conn, org_id, dossier)
        repo = (packet.get("repo_connection_ids") or [None])[0] if _is_signed_analysis_spec(packet) else None
        return [("design", packet["id"], repo)] if repo else []
    specced = {
        r for p in db.list_packets(conn, org_id, subject_type="dossier", subject_id=dossier["id"], type="feature_spec")
        for r in (p.get("repo_connection_ids") or [])
    }
    return [
        ("level-2", h["id"], h["repo_connection_ids"][0])
        for h in _live_handoffs(conn, org_id, dossier["id"])
        if h.get("repo_connection_ids") and h["repo_connection_ids"][0] not in specced
    ]


def stalled_stage(conn, org_id: str, dossier: dict, approvals: Optional[List[dict]] = None) -> Optional[dict]:
    """ADR 0258 §2: the request's live gate is in progress, yet no job for the request is queued
    or running, nobody has a question to answer, and nothing is ready to sign. Returns
    `{stage_key, reason, can_restart}`, else `None`. Derived on read: no write, no poller
    (ADR 0039, ADR 0068). Only Analysis and Design — a server job feeds them; every other stage
    waits on a person or on Claude Code. Fail safe: anything it cannot read is not stalled."""
    try:
        if not dossier or dossier.get("status") != "open":
            return None
        if approvals is None:
            approvals = db.list_approvals(conn, org_id)
        live = current_live_stage_key(dossier, conn, org_id, approvals)
        if live not in _STALLABLE_STAGES:
            return None
        _, meta = split_dossier_claims(dossier.get("claims_json"))
        # something to answer: a question card — ADR 0267: a queued question has no card, so it
        # is not one, and a run held for it with nothing open is a stall Restart can advance
        if any(a["status"] == "pending" for a in
               db.find_planning_question_approvals(conn, org_id, dossier_id=dossier["id"])):
            return None
        unopened = bool(meta.get(HELD_LEVEL_2_META_KEY) or meta.get(HELD_DESIGN_RUN_META_KEY)
                        or (meta.get(PENDING_STAGE_QUESTIONS_META_KEY) or {}).get(live))
        # something to sign: an unsigned spec, or the live stage's own sign-off with its artifact ready
        spec = _dossier_feature_spec_packet(conn, org_id, dossier)
        if spec and spec["status"] == "draft":
            return None
        if live == "design" and section_artifact_ready("design", "11", dossier, conn, org_id):
            return None
        if live == "analysis" and not _live_handoffs(conn, org_id, dossier["id"]):
            return None  # level-1 not decided yet
        if any(_gates_bound_to(conn, org_id, dossier, [a for a in approvals if a["status"] == "pending"])):
            return None
        jobs = _request_jobs(conn, org_id, dossier["id"])
        if any(j["status"] in _ACTIVE_JOB_STATUSES for j in jobs):
            return None
        label = _STALLABLE_STAGES[live]
        if unopened:
            return {"stage_key": live, "reason": "Questions for this step were never opened",
                    "can_restart": True, "cause": "unopened"}
        failed = jobs and jobs[0]["status"] in ("failed", "cancelled", "timed_out")
        reason = f"The last {label} run {jobs[0]['status'].replace('_', ' ')}" if failed else f"No {label} run is going"
        return {"stage_key": live, "reason": reason, "can_restart": bool(_restart_plan(conn, org_id, dossier, live))}
    except Exception:
        logger.exception("stall check failed for dossier %s", (dossier or {}).get("id"))
        return None


def _approve_level_1_decision(
    conn, approval: dict, org_id: str, resolved_by: str, identity: "Identity",
    ratified_personas: Optional[list] = None, work_kind: Optional[str] = None,
    ratified_repos: Optional[list] = None, ratified_stages: Optional[list] = None,
) -> dict:
    """Resolve a `level_1_decision` gate (unit D8, ADR 0094 §2/§3). On approval:

    1. write **one `predicted` `dossier_touches` row per touched block, seam and section**
       (`db.add_dossier_touches` is idempotent on its unique key — a second resolve
       inserts nothing);
    2. **cut and store the per-repo hand-offs** — one `type='repo_handoff'` packet per
       repo connection the dispatch names (unit D10, ADR 0099 §3 fold), each stamped with
       the current `baseline_sections` version of `"05"` as `signed_against`. Written
       **once**: `db.create_packet` refuses to overwrite a `repo_handoff` for the same
       `(dossier, connection)` (ADR 0094 §3, carried forward verbatim), so a re-opened
       level-1 gate skips a repo that already has a hand-off rather than raising, and
       **enqueues no `level-2` job for it** (unit D13, ADR 0103 §5, VD10) — one
       `level-2` job is enqueued per newly-cut hand-off, carrying that packet's id.

    `predicted` is never overwritten by the `actual` touches `tasks/09` writes at close —
    they are separate rows, and the gap between them is the benchmark (ADR 0094 §5)."""
    from agent_monitoring import level_1

    dossier = _level_1_dossier(conn, approval, org_id)
    _require_level_1_eligible_or_substitute(conn, dossier, identity)
    _require_not_requester(dossier, identity)
    # ADR 0185 amendment (step zero): the open-dossier pass lands before scope is decidable.
    if not dossier["primary_run_id"]:
        raise ValueError(personas.refusal_text("level1_preparing", None))
    # ADR 0185 §2 amendment: approving scope ratifies the required-persona set as it stands
    # this instant. Doing that before the suggestion pass has landed ratifies an empty/wrong
    # set ("ask 0 people") — wait it out rather than race it. Checked before signoff order
    # since personas compute first in the pipeline (dossier.py's open-dossier flow).
    if required_personas_pending(dossier):
        raise ValueError(personas.refusal_text("level1_signers_pending", None))
    # ADR 0185 §2 amendment: approving scope is what opens every downstream gate
    # (`_open_ratified_persona_gates` below). Doing that before the sign-off order has
    # landed makes it mistake a sequenced request for a legacy one and open every gate at
    # once instead of one at a time — wait it out rather than race it.
    if signoff_order_pending(dossier):
        raise ValueError(personas.refusal_text("level1_order_pending", None))
    dispatch = json.loads(approval["patch_data"] or "{}").get("dispatch") or {}

    # unit D15 (ADR 0104 §5, spec phase-d/23 `tasks/03` step 7): a corrected kind is
    # written back to `dossiers.work_kind` directly — it never re-runs
    # `compute_required_personas` (ADR 0015), exactly like an edited persona set already
    # does not re-run the LLM pass that proposed it.
    _kind_corrected_to = None
    if work_kind and work_kind != dossier.get("work_kind"):
        _kind_corrected_to = work_kind
        _record_work_kind_correction(conn, org_id, dossier, work_kind, resolved_by)
        dossier = db.get_dossier(conn, org_id, dossier["id"])

    # ADR 0177 §1 (spec phase-b/50 VD1–VD3): the approver's repo edit is filtered through
    # `dispatch.repos` — trim or restore, never invent. Absent ⇒ the computed set stands.
    computed_repos = list(dispatch.get("repos", []))
    if ratified_repos is None:
        effective_repos = computed_repos
    else:
        effective_repos = [r for r in dict.fromkeys(ratified_repos) if r in computed_repos]
        patch = json.loads(approval["patch_data"] or "{}")
        patch["ratified_repos"] = effective_repos
        patch["computed_repos"] = computed_repos
        db.update_approval_patch_data(conn, approval["id"], json.dumps(patch))

    # unit U33 (ADR 0217 §2, spec phase-b/76 VD5): the PM's stage-path edit, re-sorted to
    # `REQUEST_STAGES`'s own key order — the ratified stages carry no order worth preserving
    # from the request body. ADR 0269 §2: any `REQUEST_STAGES` key may be kept, so a stage the
    # AI dropped can come back; the never-skipped stages are always in, so the ratified path
    # is never empty (an empty one would make `_stage_skipped` fall back to `.proposed`).
    computed_stages = list(
        (split_dossier_claims(dossier.get("claims_json")))[1].get("stage_path", {}).get("proposed", [])
    )
    if ratified_stages is None:
        effective_stages = computed_stages
    else:
        _filtered_stages = set(ratified_stages) | _NEVER_SKIPPED_STAGES
        effective_stages = [k for k in REQUEST_STAGES if k in _filtered_stages]
        # ADR 0269 §6: Implementation waits for a PR built from a Design spec — without Design
        # nothing can start that build, so the request would wait for ever.
        if "implementation" in effective_stages and "design" not in effective_stages:
            raise ValueError("Implementation needs the Design stage — tick Design too, or untick Implementation.")
        # Same rule one step up: the Design run starts only when an Analysis spec is signed.
        if "design" in effective_stages and "analysis" not in effective_stages:
            raise ValueError("Design needs the Analysis stage — tick Analysis too, or untick Design.")
        # re-read: the repos block above may already have written `patch_data` this call
        patch = json.loads(db.get_approval(conn, org_id, approval["id"])["patch_data"] or "{}")
        patch["ratified_stages"] = effective_stages
        patch["computed_stages"] = computed_stages
        db.update_approval_patch_data(conn, approval["id"], json.dumps(patch))
        # unit U33 (ADR 0217 §2): only written on an explicit edit — `ratified_stages=None`
        # leaves `stage_path.ratified` unset and `.proposed` standing, like `ratified_repos`.
        # ADR 0269 §6: written here, before the level-2 hold check below reads the path — else
        # an added-back Analysis is judged skipped and a removed one is still waited on.
        _current_stage_path = split_dossier_claims(dossier.get("claims_json"))[1].get("stage_path") or {}
        merge_dossier_meta(conn, org_id, dossier["id"], {"stage_path": {
            **_current_stage_path,
            "ratified": effective_stages,
            "ratified_at": datetime.now(timezone.utc).isoformat(),
            "ratified_by": resolved_by,
        }})

    db.resolve_approval(conn, approval["id"], status="approved", resolved_by=resolved_by)

    # `predicted` touches come from the ratified set (VD3): keep only the realizations of
    # ratified repos, and the blocks/seams/sections that still have a realizing repo.
    # Empty set ⇒ zero rows (VD2). The computed dispatch stays verbatim on patch_data.
    if ratified_repos is None:
        touch_dispatch = dispatch
    else:
        keep = set(effective_repos)
        realizations = [r for r in dispatch.get("realizations", []) if r["repo_connection_id"] in keep]
        block_keys = {r["block_key"] for r in realizations}
        blocks = [b for b in dispatch.get("blocks", []) if b["block_key"] in block_keys]
        seams = [
            s for s in dispatch.get("seams", [])
            if s.get("provider_block_key") in block_keys
            or any(c["consumer_block_key"] in block_keys for c in s.get("consumers", []))
        ]
        section_keys = {b.get("describing_section") for b in blocks} | {
            s.get("describing_section") for s in seams
        }
        touch_dispatch = {
            "blocks": blocks,
            "seams": seams,
            "sections": [s for s in dispatch.get("sections", []) if s["arc42_section"] in section_keys],
        }
    db.add_dossier_touches(
        conn,
        org_id,
        dossier["id"],
        kind="predicted",
        touches=level_1.dispatch_touches(touch_dispatch),
        source="level_1",
    )
    _withdraw_dropped_repo_handoffs(conn, org_id, dossier, effective_repos, approval["id"])

    section_05 = db.get_baseline_section(conn, org_id, dossier["product_id"], "05")
    section_05_version = section_05["version"] if section_05 else 0
    # ADR 0242: while an intake question is pending, Analysis waits — the cut hand-offs are
    # held on the dossier's meta and `_release_held_level_2` enqueues them on the last answer.
    hold_level_2 = bool(_pending_intake_questions(conn, org_id, dossier["id"]))
    held: list = []
    for repo_connection_id in effective_repos:
        if any(
            p["status"] != "withdrawn"
            for p in db.list_packets(
                conn, org_id, subject_type="dossier", subject_id=dossier["id"],
                type="repo_handoff", repo_connection_id=repo_connection_id,
            )
        ):
            continue  # cut once — a live hand-off is never regenerated (a withdrawn one is dead, VD4)
        handoff_packet = db.create_packet(
            conn,
            org_id,
            type="repo_handoff",
            producer="agent",
            subject_type="dossier",
            subject_id=dossier["id"],
            repo_connection_ids=[repo_connection_id],
            payload_json=level_1.build_repo_handoff(
                dispatch,
                dossier_id=dossier["id"],
                repo_connection_id=repo_connection_id,
                section_05_version=section_05_version,
            ),
            signed_by=resolved_by,
            signed_against=section_05_version,
            status="signed",
        )
        # unit D13 (ADR 0103 §5, VD10): one `level-2` job per repo, carrying the packet
        # id this loop just cut — the id never travels by convention. A repo skipped
        # above (hand-off already existed) enqueues nothing: re-approving a level-1 gate
        # must not re-dispatch level-2 sessions (spec Review Note 12 / Evaluation
        # Criteria — zero additional packets, zero additional jobs on a re-resolve).
        if hold_level_2:
            held.append({"packet_id": handoff_packet["id"], "repo_connection_id": repo_connection_id})
        else:
            _enqueue_level_2(org_id, handoff_packet["id"], repo_connection_id, resolved_by)
    if held:
        _, _meta = split_dossier_claims((db.get_dossier(conn, org_id, dossier["id"]) or {}).get("claims_json"))
        merge_dossier_meta(
            conn, org_id, dossier["id"],
            {HELD_LEVEL_2_META_KEY: list(_meta.get(HELD_LEVEL_2_META_KEY) or []) + held},
        )

    # unit D10 (ADR 0100 §3): ratify the required-persona set and open its gates. This is
    # the ONLY place a dossier persona gate opens — the computed set never self-applies
    # (spec Review Note 7). `ratified_personas` is the architect's edited set from the
    # approve call; absent one, the computed `proposed` set stands. An **empty** ratified
    # set is legal — it opens zero persona gates and the dossier still reaches close via
    # the go/no-go (ADR 0100 §3, the dependency-bump path).
    rp = dossier_required_personas(dossier)
    prev_ratified = rp["ratified"]
    # One vocabulary for both paths (2026-09-18) — see `ratifiable_personas`. Before this
    # only the edited path filtered, so a persona that opens nothing survived or not
    # depending on whether the signer happened to touch the list.
    vocab = ratifiable_personas()
    if ratified_personas is None:
        new_ratified = (
            [p for p in _proposed_persona_keys(dossier) if p in vocab]
            if prev_ratified is None
            else list(prev_ratified)
        )
    else:
        new_ratified = [p for p in dict.fromkeys(ratified_personas) if p in vocab]

    history = list(rp["history"])
    if prev_ratified is not None:
        # A superseding level-1 (ADR 0100 §6): record it, withdraw dropped personas'
        # still-open gates, keep resolved gates resolved, regenerate nothing downstream.
        history.append({
            "ratified": list(prev_ratified),
            "superseded_at": datetime.now(timezone.utc).isoformat(),
            "superseded_by_approval": approval["id"],
        })
        _withdraw_dropped_persona_gates(conn, org_id, dossier, prev_ratified, new_ratified)

    merge_dossier_meta(conn, org_id, dossier["id"], {"required_personas": {
        "proposed": rp["proposed"],
        "over_inclusive": rp["over_inclusive"],
        "over_inclusive_note": rp["over_inclusive_note"],
        "ratified": new_ratified,
        "ratified_at": datetime.now(timezone.utc).isoformat(),
        "ratified_by": resolved_by,
        "history": history,
    }})

    # unit U15 (ADR 0195 §1): level-1 stays LLM-free — a deterministic sentence built
    # from this resolution's own data, never a model call. Best-effort: it must never
    # fail or delay the approval it follows, and it reads no `feature_brief_json` before
    # or after (spec phase-b/65 Review Note 8).
    try:
        _persona_names = ", ".join(
            personas.PERSONAS[p].display_name if p in personas.PERSONAS else p for p in new_ratified
        ) or "nobody"
        _brief_entry_text = f"Level-1 approved by {resolved_by}: sign-offs ratified for {_persona_names}"
        if _kind_corrected_to:
            _brief_entry_text += f"; kind corrected to {_kind_corrected_to}"
        if effective_repos:
            _brief_entry_text += f"; repos: {', '.join(effective_repos)}"
        db.append_dossier_feature_brief(
            conn, org_id, dossier["id"],
            {"gate": "level_1_decision", "text": _brief_entry_text},
        )
    except Exception:  # noqa: BLE001 - the brief append never fails the approval
        pass

    # ADR 0151 §1 (spec phase-d/30 VD5): the PM's level-1 approval is §03's ratification,
    # whatever the ratified set — there is no separate `feature_spec` gate any more.
    dossier = db.get_dossier(conn, org_id, dossier["id"])  # re-read: sections/meta moved
    sections = json.loads(dossier["sections_json"])
    if sections.get("03") != "ratified":
        sections["03"] = "ratified"
        db.update_dossier_sections(conn, org_id, dossier["id"], sections)
        dossier = db.get_dossier(conn, org_id, dossier["id"])
    _open_ratified_persona_gates(conn, org_id, dossier, new_ratified)
    # A Design stage added back after Analysis was already signed has no later sign to start it.
    # Guards inside make this a no-op unless the current Analysis spec is signed and has no Design job.
    _spec = _dossier_feature_spec_packet(conn, org_id, dossier)
    if _spec:
        queue_design_after_analysis_sign(conn, org_id, _spec, resolved_by)
    _maybe_open_closing_gate(conn, org_id, dossier["id"])

    return db.get_approval(conn, org_id, approval["id"])


def _reject_level_1_decision(conn, approval: dict, org_id: str, reason: str, resolved_by: str, identity: "Identity") -> dict:
    """Rejecting a level-1 dispatch records that this scoping is not sanctioned — no
    touches are written, no hand-off is cut, the dossier stays open for a fresh level-1
    pass. Same assignee/substitute gate as the approve path."""
    dossier = _level_1_dossier(conn, approval, org_id)
    _require_level_1_eligible_or_substitute(conn, dossier, identity)
    _require_not_requester(dossier, identity)
    db.resolve_approval(conn, approval["id"], status="rejected", reason=reason, resolved_by=resolved_by)
    return db.get_approval(conn, org_id, approval["id"])


def _seam_change_consumer_connections(conn, org_id: str, product_id: str, consumers: list) -> list:
    """The connections that must hear about a seam change: every connection holding a
    `block_realizations` row for a consuming block (task 08 Step 3). An `unknown`-evidence
    consumer has no block to realize, so it contributes nothing here — which is exactly
    why the notification set is flagged *possibly incomplete* rather than trusted."""
    block_keys = sorted({c["consumer_block_key"] for c in consumers if c.get("consumer_block_key")})
    if not block_keys:
        return []
    realizations = db.list_block_realizations(conn, org_id, product_id, block_keys=block_keys)
    return sorted({r["repo_connection_id"] for r in realizations if r.get("repo_connection_id")})


def open_seam_change(conn, org_id: str, seam_key: str, body: "SeamChangeRequest", identity: "Identity") -> dict:
    """Open a `seam_change` gate (unit D8, ADR 0094 §4). The seam and dossier are already
    validated by the route. `breaks_existing_callers` is taken **verbatim** from the
    request — the server holds no opinion of its own on it (spec Review Note 6). Ticked
    ⇒ every consuming connection is notified through P4's path **at open time, before the
    approval resolves**; unticked notifies nobody."""
    from agent_monitoring import notifications

    seam = db.get_product_seam(conn, org_id, body.product_id, seam_key)
    consumers = [
        {"consumer_block_key": c["consumer_block_key"], "evidence": c["evidence"]}
        for c in db.list_seam_consumers(conn, org_id, body.product_id, seam_key)
    ]
    is_unknown = any(c["evidence"] == "unknown" for c in consumers)
    consumers_state = "unknown" if is_unknown else "known"
    consumers_message = "unknown consumers — human check" if is_unknown else None
    caused_by_unknown = (
        is_unknown if body.caused_by_unknown_consumer is None else bool(body.caused_by_unknown_consumer)
    )

    dossier = db.get_dossier(conn, org_id, body.dossier_id)
    persona = (seam or {}).get("owner_persona")
    claims = json.loads((dossier or {}).get("claims_json") or "{}")
    assigned_to = claims.get(persona) if persona else None

    approval_id = db.create_seam_change_approval(
        conn,
        org_id,
        seam_key=seam_key,
        product_id=body.product_id,
        dossier_id=body.dossier_id,
        repo_connection_id=body.repo_connection_id,
        proposed_change=body.proposed_change or {},
        consumers=consumers,
        breaks_existing_callers=body.breaks_existing_callers,
        unknown_consumer_caused=caused_by_unknown,
        consumers_state=consumers_state,
        consumers_message=consumers_message,
        persona=persona,
        assigned_to=assigned_to,
    )

    if body.breaks_existing_callers:
        connection_ids = _seam_change_consumer_connections(conn, org_id, body.product_id, consumers)
        notified = notifications.notify_seam_change_consumers(
            conn,
            org_id,
            seam_key=seam_key,
            seam_identifier=(seam or {}).get("identifier"),
            consuming_connection_ids=connection_ids,
            incomplete=is_unknown,
            landed=False,
        )
        payload = json.loads(db.get_approval(conn, org_id, approval_id)["patch_data"] or "{}")
        payload["notified_connections"] = notified
        payload["notification_incomplete"] = is_unknown
        db.update_approval_patch_data(conn, approval_id, json.dumps(payload))

    return db.get_approval(conn, org_id, approval_id)


def _approve_seam_change(conn, approval: dict, org_id: str, resolved_by: str, identity: "Identity") -> dict:
    """Resolve a `seam_change` gate (unit D8, ADR 0094 §4). On approval the roster is
    updated to the proposed change, §05 is re-derived through the **unmodified** ADR 0048
    input gate (which bumps `"05"`'s version and stales its signer via D3's untouched
    path — no second staleness mechanism), and every consuming connection is notified that
    the change **landed**. On rejection nothing is written."""
    payload = json.loads(approval["patch_data"] or "{}")
    product_id = payload["product_id"]
    seam_key = payload["seam_key"]
    dossier = db.get_dossier(conn, org_id, payload.get("dossier_id"))
    if not dossier:
        raise LookupError(f"No dossier found for seam_change approval {approval['id']}")
    _require_assigned_or_substitute(
        conn, dossier, approval.get("persona") or "architect", identity
    )

    change = payload.get("proposed_change") or {}
    fields = change.get("fields") if isinstance(change.get("fields"), dict) else {}
    seam = db.get_product_seam(conn, org_id, product_id, seam_key)
    if seam and (fields or "provider_block_key" in change):
        merged = {**seam, **fields}
        db.upsert_product_seam(
            conn,
            org_id,
            product_id,
            seam_key=seam_key,
            provider_block_key=merged.get("provider_block_key"),
            contract_kind=merged.get("contract_kind"),
            identifier=merged.get("identifier"),
            owner_persona=merged.get("owner_persona"),
            stability=merged.get("stability"),
            relationship=merged.get("relationship"),
            describing_section=merged.get("describing_section") or "05",
        )
    for c in change.get("consumers", []) or []:
        db.upsert_seam_consumer(
            conn, org_id, product_id,
            seam_key=seam_key,
            consumer_block_key=c["consumer_block_key"],
            evidence=c["evidence"],
        )

    db.resolve_approval(conn, approval["id"], status="approved", resolved_by=resolved_by)

    try:
        from agent_core.agents.product_import import derive_section_05_from_roster

        derive_section_05_from_roster(conn, org_id, product_id)
    except Exception:  # noqa: BLE001 - surfaced-not-enforced; a missing model must not fail the approval
        logger.exception("§05 re-derivation after seam_change %s failed", approval["id"])

    if payload.get("breaks_existing_callers"):
        from agent_monitoring import notifications

        consumers = [
            {"consumer_block_key": r["consumer_block_key"], "evidence": r["evidence"]}
            for r in db.list_seam_consumers(conn, org_id, product_id, seam_key)
        ]
        connection_ids = _seam_change_consumer_connections(conn, org_id, product_id, consumers)
        notifications.notify_seam_change_consumers(
            conn,
            org_id,
            seam_key=seam_key,
            seam_identifier=(seam or {}).get("identifier"),
            consuming_connection_ids=connection_ids,
            incomplete=payload.get("consumers_state") == "unknown",
            landed=True,
        )
        payload["landed"] = True
        db.update_approval_patch_data(conn, approval["id"], json.dumps(payload))

    return db.get_approval(conn, org_id, approval["id"])


def _reject_seam_change(conn, approval: dict, org_id: str, reason: str, resolved_by: str, identity: "Identity") -> dict:
    """Rejecting a `seam_change` writes **nothing** to the roster (task 08 Step 5) — the
    seam and its consumers are untouched, no §05 re-derivation, no landed notification."""
    payload = json.loads(approval["patch_data"] or "{}")
    dossier = db.get_dossier(conn, org_id, payload.get("dossier_id"))
    if not dossier:
        raise LookupError(f"No dossier found for seam_change approval {approval['id']}")
    _require_assigned_or_substitute(
        conn, dossier, approval.get("persona") or "architect", identity
    )
    db.resolve_approval(conn, approval["id"], status="rejected", reason=reason, resolved_by=resolved_by)
    return db.get_approval(conn, org_id, approval["id"])


def _resolve_drift_check(
    conn, approval: dict, org_id: str, resolved_by: str, identity: "Identity",
    *, classification: str, reason: Optional[str] = None,
) -> dict:
    """Record the human's answer to a close-time drift question (unit D8, ADR 0094 §6).
    `classification` is `fine` or `something_wrong` — **only** `something_wrong` scores
    against the benchmark (task 09 Step 4). Nothing here writes section text or reverts a
    derivation; the code already won the text."""
    payload = json.loads(approval["patch_data"] or "{}")
    dossier = db.get_dossier(conn, org_id, payload.get("dossier_id"))
    if not dossier:
        raise LookupError(f"No dossier found for drift_check approval {approval['id']}")
    _require_assigned_or_substitute(
        conn, dossier, approval.get("persona") or SECTION_ACCOUNTABLE_PERSONA.get(payload.get("arc42_section"), "architect"), identity
    )
    payload["classification"] = classification
    db.update_approval_patch_data(conn, approval["id"], json.dumps(payload))
    db.resolve_approval(
        conn, approval["id"],
        status="approved" if classification == "fine" else "rejected",
        reason=reason,
        resolved_by=resolved_by,
    )
    return db.get_approval(conn, org_id, approval["id"])


def _argv_value(argv: List[str], flag: str) -> Optional[str]:
    """The value following `flag` in a stashed replay argv, or `None`. Used to recover
    `--repo-path` from `planning_replay_argv` without a second stash of the same value
    (unit D16)."""
    for i, item in enumerate(argv):
        if item == flag and i + 1 < len(argv):
            return argv[i + 1]
    return None


def is_ai_delegation(answer: Optional[str]) -> bool:
    return " ".join(re.sub(r"[^\w\s]", " ", (answer or "").casefold()).split()).startswith("ai can decide")


def answer_sources(questions: List[dict], answers: List[str]) -> List[str]:
    """spec phase-b/88 VD3 (ADR 0239 §2): each answer's source, set by the server by exact
    text match against that question's options — `recommendation`, `other_option` or
    `own_words`. No trimming or case-folding (Review Note 5): the option button fills the
    box with the option's text verbatim, and an edited text is the person's own words."""
    sources: List[str] = []
    for i, answer in enumerate(answers):
        q = questions[i] if i < len(questions) else (questions[0] if questions else {})
        options = [o for o in (q or {}).get("options") or [] if isinstance(o, dict)]
        if is_ai_delegation(answer):
            sources.append("delegated_to_ai")
        elif any(o.get("recommended") and o.get("text") == answer for o in options):
            sources.append("recommendation")
        elif any(o.get("text") == answer for o in options):
            sources.append("other_option")
        else:
            sources.append("own_words")
    return sources


def _answered_as_substitute(conn, org_id: str, approval: dict, payload: dict, answerer_id: str) -> bool:
    """spec phase-b/88 VD3: the ADR 0045 admin branch — the answerer is neither the
    question's assignee nor the dossier's claim holder for its persona. Both of those are
    user ids, so `answerer_id` is the caller's user id, never the email `resolved_by` stores."""
    if answerer_id and answerer_id == approval.get("assigned_to"):
        return False
    persona = approval.get("persona")
    dossier_id = payload.get("dossier_id")
    if persona and dossier_id:
        dossier = db.get_dossier(conn, org_id, dossier_id)
        if dossier_persona_claims(dossier).get(persona) == answerer_id:
            return False
    return True


def _answerer_id(identity: Optional["Identity"], resolved_by: str) -> str:
    """The answerer's user id for the substitute check; `resolved_by` only when a caller passes
    no identity (it is then the user id itself, as the auto-persona job passes it)."""
    return (identity.user_id if identity is not None else None) or resolved_by


def _record_answers(
    conn, org_id: str, approval: dict, payload: dict, answers: List[str], answerer_id: str,
) -> None:
    """spec phase-b/88 VD3: the one place a planning question's answers are written onto
    `patch_data` — the answers, their sources, and the substitute flag when it applies."""
    payload["answers"] = list(answers)
    payload["answer_sources"] = answer_sources(payload.get("questions") or [], list(answers))
    if _answered_as_substitute(conn, org_id, approval, payload, answerer_id):
        payload["answered_as_substitute"] = True
    else:
        payload.pop("answered_as_substitute", None)


def _append_gate_question_brief(
    conn, org_id: str, approval: dict, payload: dict, answers: List[str], *, verb: str, resolved_by: str,
) -> None:
    """unit U16 (ADR 0198 §2): one best-effort deterministic entry per gate-question
    resolution, through the SAME `append_dossier_feature_brief` mechanism unit U15 built —
    never a parallel ledger (ADR 0066). Composed from the resolution's own strings — no
    model call, no paraphrase. Follows the `_record_gate_learning` best-effort shape: a
    failed append is logged and swallowed, never fails the resolution (ADR 0195 §3)."""
    dossier_id = payload.get("dossier_id")
    if not dossier_id:
        return
    try:
        stage = payload.get("stage", "plan")
        persona = approval.get("persona") or "unassigned"
        lines = [
            f"Gate question ({stage}, round {payload.get('round')}) {verb} by "
            f"{resolved_by} for {persona}:"
        ]
        sources = payload.get("answer_sources") or []
        for i, q in enumerate(payload.get("questions") or []):
            answer = answers[i] if i < len(answers) else (answers[0] if answers else "(no answer recorded)")
            source = sources[i] if i < len(sources) else (sources[0] if sources and i >= len(answers) else None)
            lines.append(f"Q: {q.get('question')}")
            lines.append(_answer_line(answer, source, resolved_by))
        db.append_dossier_feature_brief(
            conn, org_id, dossier_id, {"gate": "gate_question", "text": "\n".join(lines)},
        )
    except Exception:  # noqa: BLE001 - the brief append never fails the resolution
        logger.warning("gate-question brief append failed for dossier %s", dossier_id, exc_info=True)


def _approve_planning_question(
    conn, approval: dict, org_id: str, resolved_by: str, answers: Optional[List[str]],
    answerer_id: str,
) -> dict:
    """Resolve a `planning_question` gate (unit D16, ADR 0108 §3). `approve` with no
    `answers` is a **422** — a `ValueError` here would be a 409 (`/approve`) or 400
    (`/decision`), neither of which is what VD5 asks for, so this raises `HTTPException`
    directly (Review Note 4). The answers
    are recorded on `patch_data.answers`, next to the questions `tasks/01` wrote — who
    answered and when are `resolved_by`/`resolved_at`, already on the row."""
    if not answers:
        raise HTTPException(
            status_code=422,
            detail=(
                "'planning_question' requires an 'answers' payload — approving a "
                "question without answering it would re-run planning with nothing new, "
                "and the agent would ask again (VD5)."
            ),
        )
    payload = json.loads(approval["patch_data"] or "{}")
    _record_answers(conn, org_id, approval, payload, list(answers), answerer_id)
    db.update_approval_patch_data(conn, approval["id"], json.dumps(payload))
    db.resolve_approval(conn, approval["id"], status="approved", resolved_by=resolved_by)
    _append_gate_question_brief(
        conn, org_id, approval, payload, list(answers), verb="approved", resolved_by=resolved_by,
    )
    sibling_runs = _resolve_duplicate_questions(
        conn, org_id, approval, list(answers), status="approved", reason=None, resolved_by=resolved_by,
    )
    _maybe_queue_resign(conn, org_id, approval, payload, resolved_by)
    _maybe_resume_planning(conn, org_id, approval["run_id"])
    for run_id in sibling_runs:
        _maybe_resume_planning(conn, org_id, run_id)
    _close_spec_decisions(conn, org_id, approval, payload, list(answers))
    # ADR 0267: the answer may make the next step live — open its queued questions, then release.
    advance_live_stage(conn, org_id, payload.get("dossier_id"), resolved_by)
    return db.get_approval(conn, org_id, approval["id"])



def _close_spec_decisions(conn, org_id: str, approval: dict, payload: dict, answers: List[str]) -> None:
    """ADR 0243: an answered spec-decision question moves its row from the asking packet's
    `decisions_required` to `decisions_verified` (`origin_id` = this question's approval) —
    on every still-`draft` spec of the request that lists it, since a resubmit carries the
    row forward onto a newer packet than the one that asked it."""
    dossier_id = payload.get("dossier_id")
    asked = [
        (q, answers[i]) for i, q in enumerate(payload.get("questions") or [])
        if q.get("origin") == SPEC_DECISION_ORIGIN and i < len(answers)
    ]
    # ADR 0246 (D3): spec rows whose decision this question was already asking when they arose.
    asked += [
        ({"question": r["question"]}, answers[r["index"]]) for r in payload.get("closes_spec_rows") or []
        if r.get("index", -1) < len(answers)
    ]
    if not dossier_id or not asked:
        return
    drafts = db.list_packets(conn, org_id, subject_type="dossier", subject_id=dossier_id, type="feature_spec")
    for q, answer in asked:
        for p in drafts:
            if p["status"] == "draft":
                db.close_packet_decision(
                    conn, org_id, p["id"], question=q["question"], answer=answer,
                    closed_by_persona=approval.get("persona"), origin_id=approval["id"],
                )

# spec phase-b/82 (ADR 0220 §3): the stages an answered question can send back for
# re-signing. Triage is changed through the level-1 re-cut instead (ADR 0100 §6), and
# Implementation's one signer is build-bound (a rebuild opens a new `ui_review`).
_RESIGN_STAGES = ("analysis", "design", "verification")


def resign_candidates(dossier: dict, approvals: List[dict], stage_key: str) -> List[str]:
    """The ratified signers of `stage_key` who have already signed it (spec phase-b/82, ADR
    0220 §3) — the only people an answered question about that stage can ask to sign again.
    A section counts as signed only when `ratified` (never `not_required`); a section-less
    gate when its newest row is approved."""
    sections = json.loads(dossier.get("sections_json") or "{}")
    ratified = set(dossier_required_personas(dossier)["ratified"] or [])
    out: List[str] = []
    for (persona, _kind, gate_type, section, _conditional, order) in REQUEST_STAGES[stage_key]["signers"]:
        if order is None or persona not in ratified:
            continue
        signed = (
            sections.get(section) == "ratified" if section
            else _stage_gate_approved(approvals, dossier, gate_type)
        )
        if signed:
            out.append(persona)
    return out


def _maybe_queue_resign(conn, org_id: str, approval: dict, payload: dict, resolved_by: Optional[str]) -> None:
    """Spec phase-b/82 (ADR 0220 §3, owner ruling 2026-09-27): an answered question about a
    stage someone already signed may change what they signed. For each such stage, lock it
    (`resign_pending`, read by `_stage_locked`) and enqueue one `resign-pick` job — the model
    reads the question and its answer and names who signs again. Sequenced requests only
    (legacy requests are unchanged, VD6); a stage nobody has signed yet needs no re-sign."""
    dossier_id = payload.get("dossier_id")
    dossier = db.get_dossier(conn, org_id, dossier_id) if dossier_id else None
    if not dossier or dossier["status"] != "open" or stored_signoff_order(dossier) is None:
        return
    targets = {q.get("target_stage") for q in payload.get("questions") or []}
    approvals = db.list_approvals(conn, org_id)
    for stage_key in _RESIGN_STAGES:
        if stage_key not in targets or not resign_candidates(dossier, approvals, stage_key):
            continue
        _, meta = split_dossier_claims(dossier.get("claims_json"))
        pending = dict(meta.get(RESIGN_PENDING_META_KEY) or {})
        pending[stage_key] = approval["id"]
        merge_dossier_meta(conn, org_id, dossier_id, {RESIGN_PENDING_META_KEY: pending})
        dossier = db.get_dossier(conn, org_id, dossier_id)
        db.create_job(
            conn, org_id, action="resign-pick",
            args_json=json.dumps({"argv": [
                "--dossier-id", dossier_id, "--org-id", org_id,
                "--stage", stage_key, "--question-approval-id", approval["id"],
            ]}),
            initiated_by=resolved_by or "resign-pick",
        )


def reopen_stage_signoffs(
    conn, org_id: str, dossier_id: str, stage_key: str, personas: List[str], question_id: str,
    *, pick_error: Optional[str] = None,
) -> None:
    """Spec phase-b/82 (ADR 0220 §3): re-open the named signers' sign-offs of `stage_key`
    after an answered question, then release the stage's `resign_pending` lock and let the
    sequence re-open whatever is live. A section goes back to `pending_review` (its old
    signature kept in `section_signatures_history`); `ux_intent`/`security_review` get a
    fresh pending row, which is the newest row the stage reads. An empty `personas` (the
    model named nobody) only releases the lock. One feature-brief line records it."""
    dossier = db.get_dossier(conn, org_id, dossier_id)
    if not dossier:
        return
    allowed = set(resign_candidates(dossier, db.list_approvals(conn, org_id), stage_key))
    personas = [p for p in personas if p in allowed]
    sections = json.loads(dossier.get("sections_json") or "{}")
    _, meta = split_dossier_claims(dossier.get("claims_json"))
    signatures = dict(meta.get("section_signatures") or {})
    history = list(meta.get("section_signatures_history") or [])
    reopen_gates: List[str] = []
    for (persona, _kind, gate_type, section, _conditional, order) in REQUEST_STAGES[stage_key]["signers"]:
        if order is None or persona not in personas:
            continue
        if section:
            sections[section] = "pending_review"
            if section in signatures:
                history.append({"section": section, **signatures.pop(section), "reopened_by_question": question_id})
        else:
            reopen_gates.append(persona)
    db.update_dossier_sections(conn, org_id, dossier_id, sections)
    pending = dict(meta.get(RESIGN_PENDING_META_KEY) or {})
    pending.pop(stage_key, None)
    merge_dossier_meta(conn, org_id, dossier_id, {
        "section_signatures": signatures, "section_signatures_history": history,
        RESIGN_PENDING_META_KEY: pending,
    })
    dossier = db.get_dossier(conn, org_id, dossier_id)
    for persona in reopen_gates:
        _open_persona_gate(conn, org_id, dossier, persona, notify=True)
    try:
        who = ", ".join(personas) if personas else "nobody"
        note = f" (picker failed: {pick_error} — everyone who signed re-signs)" if pick_error else ""
        db.append_dossier_feature_brief(conn, org_id, dossier_id, {
            "gate": "planning_question",
            "text": f"An answered question about {REQUEST_STAGES[stage_key]['label']} asks {who} to sign again{note}",
        })
    except Exception:  # noqa: BLE001 - the brief line never fails the re-open
        pass
    _open_next_sequence_step(conn, org_id, dossier_id)


def _resolve_duplicate_questions(
    conn, org_id: str, answered: dict, answers: List[str], *, status: str,
    reason: Optional[str], resolved_by: str,
) -> List[str]:
    """ADR 0177 §3 (spec phase-b/50 VD7): resolve every still-pending `planning_question`
    on the dossier that links to `answered`, with the same answers (mapped by the linked
    question index), the same status/`resolved_by`, and `resolved_via` = the answered
    approval id. Resolves rows only — resume is the caller's job, once per distinct run
    (Review Note 3). Returns the distinct run ids of the resolved siblings other than
    the answered approval's own run (whose resume the caller already makes)."""
    answered_payload = json.loads(answered["patch_data"] or "{}") or {}
    dossier_id = answered_payload.get("dossier_id")
    if not dossier_id:
        return []
    runs: List[str] = []
    for row in db.find_planning_question_approvals(conn, org_id, dossier_id=dossier_id):
        if row["status"] != "pending":
            continue
        payload = json.loads(row["patch_data"] or "{}")
        if payload.get("duplicates_approval_id") != answered["id"]:
            continue
        idx = payload.get("duplicates_question_index") or []
        payload["answers"] = [answers[i] if i < len(answers) else answers[0] for i in idx] or list(answers)
        # spec phase-b/88 VD3 (Review Note 2): sources from the sibling's OWN questions;
        # the substitute flag is copied from the answered row.
        payload["answer_sources"] = answer_sources(payload.get("questions") or [], payload["answers"])
        if answered_payload.get("answered_as_substitute"):
            payload["answered_as_substitute"] = True
        payload["resolved_via"] = answered["id"]
        db.update_approval_patch_data(conn, row["id"], json.dumps(payload))
        db.resolve_approval(conn, row["id"], status=status, reason=reason, resolved_by=resolved_by)
        # ADR 0246 (D3): a linked spec-decision row closes its spec row with the shared answer.
        _close_spec_decisions(conn, org_id, row, payload, payload["answers"])
        if row["run_id"] and row["run_id"] != answered["run_id"] and row["run_id"] not in runs:
            runs.append(row["run_id"])
    return runs


def _reject_planning_question(
    conn, approval: dict, org_id: str, reason: str, resolved_by: str, decision: str, answerer_id: str,
) -> dict:
    """`reject` re-runs planning with the reason as the answer of record (Review Note 9,
    `approval-model.md` rule 5) — it does not kill the run. `kill` abandons it: the row
    still resolves `rejected` (matching every other gate's `kill`), but no job is
    enqueued (VD1 — the job boundary is the only pause/resume mechanism, so "abandoned"
    just means nothing picks it up)."""
    payload = json.loads(approval["patch_data"] or "{}")
    _record_answers(conn, org_id, approval, payload, [reason], answerer_id)
    db.update_approval_patch_data(conn, approval["id"], json.dumps(payload))
    db.resolve_approval(conn, approval["id"], status="rejected", reason=reason, resolved_by=resolved_by)
    if approval["run_id"]:
        db.record_run_complete(conn, approval["run_id"], status="rejected", error=f"Rejected: {reason}")
    _append_gate_question_brief(
        conn, org_id, approval, payload, [reason], verb=decision, resolved_by=resolved_by,
    )
    if decision == "reject":
        sibling_runs = _resolve_duplicate_questions(
            conn, org_id, approval, [reason], status="rejected", reason=reason, resolved_by=resolved_by,
        )
        _maybe_resume_planning(conn, org_id, approval["run_id"])
        for run_id in sibling_runs:
            _maybe_resume_planning(conn, org_id, run_id)
        # ADR 0243: the reason is the answer of record, so the decision closes with it.
        _close_spec_decisions(conn, org_id, approval, payload, [reason] * len(payload.get("questions") or []))
    # ADR 0242: a rejected or killed intake question no longer holds Analysis back;
    # ADR 0267: open the step that is live now first, so its queued questions get a card.
    advance_live_stage(conn, org_id, payload.get("dossier_id"), resolved_by)
    return db.get_approval(conn, org_id, approval["id"])


def _compose_feature_brief_log(conn, org_id: str, dossier: dict) -> List[dict]:
    """The "what happened so far" log for a dossier's feature brief (unit U15, ADR 0195
    §1) — composed at read time from three existing sources, never stored as a fourth
    copy (Review Note 3 / Verified Decision 5): the brief's own `appends[]` (written by
    the same call that drafted the artifact it documents), the request's
    `dossier_learnings` ledger (ADR 0189, unit U12 — unchanged, joined not duplicated),
    and every resolved dossier gate's own decision/resolver/reason read straight off the
    `approvals` row. Each of the three sources is read independently; one failing
    degrades to the other two with a rendered notice rather than an empty, silent log —
    this function writes nothing anywhere.

    Each entry: `{"origin": "brief"|"learning"|"approval", "text", "at", "gate"?
    "resolved_by"?}` sorted by `at`, stable for equal timestamps (source order below,
    then list order) so a repeated call renders the same order."""
    entries: List[dict] = []
    degraded: List[str] = []

    try:
        brief = (dossier or {}).get("feature_brief") or db.get_dossier_feature_brief(conn, org_id, dossier["id"])
        for a in (brief or {}).get("appends") or []:
            entries.append({
                "origin": "brief",
                "gate": a.get("gate"),
                "text": a.get("text") or "",
                "at": a.get("appended_at") or "",
            })
    except Exception:  # noqa: BLE001 - one source's failure never empties the whole log
        logger.warning("feature brief log: could not read appends for dossier %s", dossier.get("id"), exc_info=True)
        degraded.append("the brief's own entries could not be read")

    try:
        for e in db.list_dossier_learnings(conn, org_id, dossier["id"]):
            entries.append({
                "origin": "learning",
                "gate": e.get("origin_type"),
                "text": e.get("text") or "",
                "at": e.get("created_at") or "",
            })
    except Exception:  # noqa: BLE001
        logger.warning("feature brief log: could not read dossier_learnings for dossier %s", dossier.get("id"), exc_info=True)
        degraded.append("the request's learning ledger could not be read")

    try:
        for a in dossier_gate_approvals(conn, org_id, dossier, db.list_approvals(conn, org_id)):
            if a.get("status") not in ("approved", "rejected", "withdrawn"):
                continue
            reason = a.get("reason") or a.get("conditions") or ""
            text = f"{a.get('type')} {a.get('decision') or a.get('status')}" + (f" — {reason}" if reason else "")
            entries.append({
                "origin": "approval",
                "gate": a.get("type"),
                "text": text,
                "at": a.get("resolved_at") or a.get("created_at") or "",
                "resolved_by": a.get("resolved_by"),
            })
    except Exception:  # noqa: BLE001
        logger.warning("feature brief log: could not read resolved approvals for dossier %s", dossier.get("id"), exc_info=True)
        degraded.append("resolved gate decisions could not be read")

    entries.sort(key=lambda e: e.get("at") or "")
    if degraded:
        entries.append({
            "origin": "notice",
            "gate": None,
            "text": "This log is incomplete: " + "; ".join(degraded) + ".",
            "at": "",
        })
    return entries


def _compose_dossier_learnings_file(conn, org_id: str, dossier_id: Optional[str]) -> Optional[str]:
    """The request's learning ledger as one markdown file for a planning replay (spec
    phase-b/60, ADR 0189 §3b), oldest first for narrative order. Each entry is a small
    front-matter block carrying its structured origin (ids live there, never in the prose
    line — ADR 0024) followed by the entry's own words. Composed once per enqueue into its own
    temp dir — never merged with the `--clarifying-answers` file. No entries → `None`, no file."""
    if not dossier_id:
        return None
    entries = list(reversed(db.list_dossier_learnings(conn, org_id, dossier_id)))
    if not entries:
        return None
    blocks: List[str] = [dossier_learning_block(e) for e in entries]
    learnings_dir = Path(tempfile.mkdtemp(prefix="dossier-learnings-"))
    path = learnings_dir / f"{dossier_id}.md"
    path.write_text("\n".join(blocks), encoding="utf-8")
    return str(path)


def _maybe_resume_planning(conn, org_id: str, run_id: Optional[str]) -> None:
    """Re-invoke planning once the **last** pending `planning_question` on `run_id`
    resolves (VD6, Review Note 5) — mirrors `_maybe_open_closing_gate`'s "no persona gate
    is still pending" check. Every resolved (approved or rejected) `planning_question` on
    the run contributes its questions and answers to one `--clarifying-answers` file
    (VD8: rounds are unbounded, so this fires again on any later round exactly the same
    way); the replay argv is the one `tasks/01` stashed, used verbatim — never
    reconstructed (mirrors `_regenerate_recycled_packet`'s refusal to guess).

    unit U16 (ADR 0198 §2): a resolved row with **no** stashed replay action/argv at all
    is now a legitimate shape, not corruption — the producer had no re-run path, and the
    answer already reached it as context via `_append_gate_question_brief` at resolution.
    Such a row still contributes its answers to the drain file below (harmless — the file
    is only used if something *does* enqueue), but resume only fires when at least one
    resolved row on the run stashed a replay (`had_replayable`); otherwise the resolution
    stands alone and this returns without writing a file or enqueueing anything. This is
    distinct from the R19 local-`--repo-path` refusal a few lines down, which stays
    corruption and keeps its behaviour verbatim — the two failure modes are not merged."""
    if not run_id:
        return
    run_approvals = [a for a in db.list_approvals(conn, org_id) if a["run_id"] == run_id]
    if any(a["status"] == "pending" and a["type"] == PLANNING_QUESTION_GATE for a in run_approvals):
        return
    resolved = [a for a in run_approvals if a["type"] == PLANNING_QUESTION_GATE]
    if not resolved:
        return

    replay_action: Optional[str] = None
    replay_argv: Optional[List[str]] = None
    lines: List[str] = []
    seen: set = set()
    dossier_id: Optional[str] = None
    trigger_approval_id: Optional[str] = None
    had_replayable = False
    for a in sorted(resolved, key=lambda r: r["created_at"]):
        payload = json.loads(a["patch_data"] or "{}")
        action = payload.get("planning_replay_action")
        argv = payload.get("planning_replay_argv")
        if action and argv:
            had_replayable = True
            replay_action = replay_action or action
            replay_argv = replay_argv or argv
            trigger_approval_id = a["id"]
        dossier_id = dossier_id or payload.get("dossier_id")
        seen.add(a["id"])
        _append_answer_lines(lines, a, payload)

    if not had_replayable:
        return

    # ADR 0177 §3 (spec phase-b/50 VD8): every replay carries the dossier's prior answers,
    # not just this run's — sibling repos plan one feature from one answer set. Only
    # resolved, answered rows count: a killed row, or one still open, contributes nothing;
    # a linked duplicate's answer is its source's, already present.
    if dossier_id:
        rows = db.find_planning_question_approvals(conn, org_id, dossier_id=dossier_id)
        for a in sorted(rows, key=lambda r: r["created_at"]):
            if a["id"] in seen or a["status"] not in ("approved", "rejected") or a.get("decision") == "kill":
                continue
            payload = json.loads(a["patch_data"] or "{}")
            if payload.get("answers") and not payload.get("resolved_via"):
                _append_answer_lines(lines, a, payload)

    # unit R19 tasks/05 (VD11, Review Note 7): the stashed argv must name a repo
    # connection for the replay job to clone through `per_run_checkout` — a stash with
    # only a local `--repo-path` predates R19 and cannot be replayed on our servers
    # (there is no such path here, and it must never run against `/app`, ADR 0015).
    connection_id = _argv_value(replay_argv, "--repo-connection-id")
    if not connection_id:
        reason = (
            "cannot resume planning on our servers: the stashed invocation only names "
            "a local --repo-path, from a run that predates unit R19 (ADR 0149 §1) — "
            "refusing rather than replaying it against our own image (ADR 0015)"
        )
        if trigger_approval_id:
            db.set_approval_reason(conn, trigger_approval_id, reason)
        return

    answers_dir = Path(tempfile.mkdtemp(prefix="clarifying-answers-"))
    answers_path = answers_dir / f"{run_id}.md"
    answers_path.write_text("\n".join(lines), encoding="utf-8")

    from agent_core.orchestrator import enqueue_job

    argv = list(replay_argv) + ["--clarifying-answers", str(answers_path)]
    # Only `plan` accepts the flag (the `level-2` parser has neither it nor --clarifying-answers).
    learnings_path = _compose_dossier_learnings_file(conn, org_id, dossier_id) if replay_action == "plan" else None
    if learnings_path:  # empty ledger: no flag, argv exactly as before (VD4)
        argv += ["--dossier-learnings", learnings_path]
    enqueue_job(replay_action, argv, org_id)



# unit U25 (ADR 0212 §3, spec phase-b/73 VD7): a gate whose artifact is still empty at
# approve time gets no exception carved out — this runs for every gate type except
# `level_1_decision` (never has an "artifact" to be empty) and the "as today" row
# `approve_approval` already resolved before this spec (cloud_change, seam_change,
# drift_check, planning_question, code_correction_patch — Review Note 4/7). Approve is
# the ONLY path this runs on; reject/send-back never call it.
_EMPTY_GATE_CHECK_EXEMPT = {
    LEVEL_1_DECISION_GATE, CLOUD_CHANGE_GATE_TYPE, "seam_change", "drift_check",
    PLANNING_QUESTION_GATE, "code_correction_patch",
}


def _require_nonempty_gate_artifact(conn, org_id: str, approval: dict) -> None:
    """A pending gate opened before this spec shipped has no `constraints`/`ux_intent` in
    its `patch_data` — treated exactly like a real empty answer (Review Note 7): the
    approve is refused, never crashes."""
    gate_type = approval["type"]
    if gate_type in _EMPTY_GATE_CHECK_EXEMPT:
        return
    patch_data = json.loads(approval["patch_data"] or "{}")
    if gate_type == "security_review":
        if not patch_data.get("constraints"):
            raise ValueError(personas.refusal_text("nothing_to_approve", _refused_item_persona(approval)))
        return
    if gate_type == UX_INTENT_GATE:
        if not patch_data.get("ux_intent"):
            raise ValueError(personas.refusal_text("nothing_to_approve", _refused_item_persona(approval)))
        return
    if gate_type == "policy_guardrail":
        from agent_core.context.context_bus import PolicyGuardrailCandidate

        try:
            candidate = PolicyGuardrailCandidate.model_validate_json(approval["patch_data"] or "{}")
        except Exception:  # noqa: BLE001 - an unparseable candidate is exactly the empty case
            raise ValueError("nothing to approve yet — the guardrail proposal produces it")
        if not candidate.rule_text.strip():
            raise ValueError("nothing to approve yet — the guardrail proposal produces it")
        return
    if gate_type == PROFILE_RATIFICATION_GATE:
        if not patch_data.get("target_versions"):
            raise ValueError("nothing to approve yet — the onboarding interview produces it")
        return
    # unit U32 (ADR 0216 §3, spec phase-b/75 VD1/VD2): every other stage-section gate
    # (today: `feature_scope`, `test_coverage`, `ui_review`) falls through to the same
    # per-section readiness check §11/§12's ratify route refuses on — Approve is refused,
    # not just a ratify click. A gate type not attributed to any `REQUEST_STAGES` section
    # (e.g. `pr_review`, `feature_spec_build`) has no dispatch entry and is a no-op here,
    # same as before this spec.
    dispatch = _GATE_TYPE_STAGE_SECTION.get(gate_type)
    if dispatch is None:
        return
    stage_key, section_or_gate = dispatch
    dossier = _gate_dossier(conn, approval, org_id)
    if dossier is None:
        return
    if not section_artifact_ready(stage_key, section_or_gate, dossier, conn, org_id):
        raise ValueError(personas.refusal_text("nothing_to_approve", _refused_item_persona(approval)))


def _content_hash(text: str) -> str:
    """A stand-in version number for an artifact with no natural one — a build's evidence
    report, or a diff-derived gate's own evidence (unit U28, ADR 0214 §1, VD10)."""
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _current_packet_version(conn, org_id: str, packet_id: str) -> Optional[int]:
    """The **current** version among a packet's family (unit U28, ADR 0214 §1): a
    superseding packet gets a new id, so re-fetching `packet_id` itself never reflects a
    re-produced artifact — the newest packet of the same `(subject_id, type)` does."""
    packet = db.get_packet(conn, org_id, packet_id)
    if not packet:
        return None
    siblings = db.list_packets(
        conn, org_id, subject_type=packet["subject_type"], subject_id=packet["subject_id"],
        type=packet["type"],
    )
    return siblings[-1]["version"] if siblings else packet["version"]


def _current_artifact_version(conn, org_id: str, dossier: Optional[dict], ref: dict) -> Optional[object]:
    """The artifact's version **as it stands now** (unit U28, ADR 0214 §1/§2) — read, never
    recomputed by a model call. `None` means "could not be determined", which never blocks
    an approve (a read failure is not staleness)."""
    kind = ref.get("kind")
    if kind == "test_plan" or kind == "feature_spec":
        return _current_packet_version(conn, org_id, ref.get("id"))
    if kind == "build_evidence":
        if not dossier:
            return None
        evidence = request_build_evidence(conn, org_id, dossier)
        return _content_hash((evidence or {}).get("build_evidence", {}).get("report") or "") if evidence else None
    if kind == "ui_review_evidence":
        # unit U28 (owner ruling 2026-09-25): nothing today regenerates a `ui_review`
        # gate's own diff evidence in place — a rebuild opens a brand-new run and a
        # brand-new `ui_review` approval, never rewrites this one. The pointer is wired
        # for the same mechanism everywhere (ADR 0214 §1), but is inert by construction:
        # "current" is always this approval's own stored ref version.
        return ref.get("version")
    return None


def current_artifact_versions(conn, org_id: str, approval: dict) -> Dict[str, object]:
    """unit U30 (ADR 0214 §3, spec phase-b/73 `tasks/08`): the artifact's version **as it
    stands now**, keyed by `kind`, for every ref on a gate's `patch_data.artifact_refs` —
    attached at GET time exactly like `age_days` is (`api_list_approvals`/`api_get_approval`),
    never a model call, never written back. The card compares this against the frozen
    `artifact_refs[].version` (the version at open) to lead with "changed since this
    sign-off was asked" (VD11) — the same read this module's own approve-time check
    (`_require_current_gate_artifact`) uses to decide whether to refuse. `{}` for a gate
    with no pointer, or when every ref's current version could not be determined."""
    try:
        refs = json.loads(approval.get("patch_data") or "{}").get("artifact_refs") or []
    except (TypeError, ValueError):
        return {}
    if not refs:
        return {}
    dossier = _gate_dossier(conn, approval, org_id)
    out: Dict[str, object] = {}
    for ref in refs:
        current = _current_artifact_version(conn, org_id, dossier, ref)
        if current is not None:
            out[ref["kind"]] = current
    return out


def gate_linked_spec(conn, org_id: str, approval: dict) -> Optional[dict]:
    """ADR 0113 / S4 P9: the UX and security gates open at the Design click, before the spec
    exists, so they carry no `artifact_refs`. Once the request's `feature_spec` packet exists
    this hands the card its text to show **beside** the question — read at GET time, never
    frozen, never checked at approve time (`_require_current_gate_artifact` is untouched, so
    nothing new blocks). `None` for any other gate type or while there is no spec."""
    if approval.get("type") not in (UX_INTENT_GATE, SECURITY_REVIEW_GATE):
        return None
    dossier = _gate_dossier(conn, approval, org_id)
    packet = _dossier_feature_spec_packet(conn, org_id, dossier) if dossier else None
    markdown = ((packet or {}).get("payload_json") or {}).get("spec_markdown")
    if not markdown:
        return None
    return {"packet_id": packet["id"], "version": packet["version"], "markdown": markdown}


def _require_current_gate_artifact(
    conn, org_id: str, approval: dict, artifact_versions_shown: Optional[Dict[str, object]] = None,
) -> None:
    """unit U28 (ADR 0214 §1/§3, spec phase-b/73 VD10/VD11): a gate carrying
    `patch_data.artifact_refs` refuses an approve whose artifact moved since the signer
    was shown it. `artifact_versions_shown` (keyed by `kind`, from the approve body) is
    the version the card displayed at the moment of approving; a gate type carrying no
    pointer, or a ref this function cannot resolve a current version for, is never
    refused by this check (Review Note 7 — never a false 409)."""
    patch_data = json.loads(approval["patch_data"] or "{}")
    refs = patch_data.get("artifact_refs")
    if not refs:
        return
    dossier = _gate_dossier(conn, approval, org_id)
    for ref in refs:
        current = _current_artifact_version(conn, org_id, dossier, ref)
        if current is None:
            continue
        shown = (artifact_versions_shown or {}).get(ref.get("kind"), ref.get("version"))
        if shown != current:
            raise ValueError(personas.refusal_text("artifact_changed", _refused_item_persona(approval)))


# unit U40 (ADR 0222): the gate types `compute_request_action_state` actually orders — the
# ones a viewer would find inside the corner pop-up's single `next_action`. Every other gate
# type (`pr_review`, `cloud_change`, …) sits outside the one-clickable-
# item rule entirely and is never checked here.
_TURN_CHECKED_GATE_TYPES = {
    LEVEL_1_DECISION_GATE, PLANNING_QUESTION_GATE, "feature_scope", "test_coverage",
    UX_INTENT_GATE, SECURITY_REVIEW_GATE, "feature_spec_build",
}


def _expected_next_action_id(approval: dict) -> str:
    """The `next_action.item_id` this approval would show up as (unit U40, ADR 0222) — the
    client's synthetic `"section-" + key` for a section-backed gate (matching the id
    `requestFlowController` gives every signoff item, direct-ratify or not), else the
    approval's own id (a plain question, `ux_intent`, `security_review`)."""
    section = _LEGACY_GATE_SECTION.get(approval["type"])
    return f"section-{section}" if section else approval["id"]


def _require_current_turn(conn, org_id: str, approval: dict) -> None:
    """unit U40 (ADR 0222): refuses an approve/reject on a request-bound gate that is not
    the request's one `next_action` right now — background work still running, its own
    artifact not ready, or simply not its turn (statement #64: the server must refuse this,
    not just hide the button). A gate type outside `_TURN_CHECKED_GATE_TYPES`, or one bound
    to no dossier, is unaffected."""
    if approval["type"] not in _TURN_CHECKED_GATE_TYPES:
        return
    dossier = _gate_dossier(conn, approval, org_id)
    if dossier is None:
        return
    approvals = dossier_gate_approvals(conn, org_id, dossier, db.list_approvals(conn, org_id))
    next_action, _waiting = compute_request_action_state(dossier, approvals, conn, org_id)
    if next_action is None or next_action["item_id"] != _expected_next_action_id(approval):
        raise ValueError(personas.refusal_text("out_of_turn", _refused_item_persona(approval)))


def approval_your_turn_ids(conn, org_id: str, identity: Optional["Identity"], rows: List[dict]) -> set:
    """The Inbox's "waiting on you" (2026-09-28, stream `frontend-ux`): the ids of the
    `rows` waiting on the caller. A request-bound gate the one-clickable rule orders
    (`_TURN_CHECKED_GATE_TYPES`) counts only when it is its request's `next_action` right now
    (ADR 0222) **and** the caller may resolve it — the same two checks `approve_approval` runs
    (`_require_current_turn`, `_require_gate_resolver`), so it is flagged exactly when its
    request page's pop-up would offer the caller a live button. Every other row keeps the
    direct-assignment rule the Inbox always used. Each request's next action is computed
    once, and each org gate's request is looked up once (not once per request)."""
    if identity is None or not identity.user_id:
        return set()
    out = set()
    candidates = []
    for row in rows:
        dossier = (
            _gate_dossier(conn, row, org_id)
            if row.get("status") == "pending" and row["type"] in _TURN_CHECKED_GATE_TYPES else None
        )
        if dossier is not None:
            candidates.append((row, dossier))
        elif row.get("assigned_to") == identity.user_id:
            out.add(row["id"])
    if not candidates:
        return out
    org_approvals = db.list_approvals(conn, org_id)
    # `dossier_gate_approvals`' own rule, with each gate's `_gate_dossier` resolved once.
    gate_dossier_id = {a["id"]: (_gate_dossier(conn, a, org_id) or {}).get("id") for a in org_approvals}
    next_ids: Dict[str, Optional[str]] = {}
    for row, dossier in candidates:
        if dossier["id"] not in next_ids:
            gates = [
                a for a in org_approvals
                if (dossier.get("primary_run_id") and a.get("run_id") == dossier["primary_run_id"])
                or gate_dossier_id.get(a["id"]) == dossier["id"]
            ]
            next_action, _waiting = compute_request_action_state(dossier, gates, conn, org_id)
            next_ids[dossier["id"]] = next_action["item_id"] if next_action else None
        if next_ids[dossier["id"]] != _expected_next_action_id(row):
            continue
        try:
            _require_gate_resolver(conn, row, org_id, identity)
        except DossierGateForbidden:
            continue
        out.add(row["id"])
    return out


def approve_approval(
    conn, org_id: str, approval_id: str, resolved_by: str, identity: Optional["Identity"] = None,
    ratified_personas: Optional[list] = None, work_kind: Optional[str] = None,
    answers: Optional[List[str]] = None, decision: str = "approve",
    ratified_repos: Optional[list] = None, ratified_stages: Optional[list] = None,
    artifact_versions_shown: Optional[Dict[str, object]] = None,
) -> dict:
    approval = db.get_approval(conn, org_id, approval_id)
    if not approval:
        raise LookupError(f"Approval {approval_id} not found")
    if approval["status"] != "pending":
        raise ValueError(personas.refusal_text("not_pending", _refused_item_persona(approval)))
    # ADR 0151 §2 (spec phase-d/30 Review Note 2): the owner check runs before any write.
    if not _gate_has_own_check(approval):
        _require_gate_owner(conn, approval, org_id, identity)
    _require_nonempty_gate_artifact(conn, org_id, approval)
    _require_current_gate_artifact(conn, org_id, approval, artifact_versions_shown)
    _require_current_turn(conn, org_id, approval)

    if approval["type"] == PLANNING_QUESTION_GATE:
        return _approve_planning_question(
            conn, approval, org_id, resolved_by, answers, _answerer_id(identity, resolved_by),
        )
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
    if approval["type"] == UI_REVIEW_GATE:
        # unit D17 (ADR 0109 §4): approving `ui_review` is what creates the
        # `feature_build_pr` merge gate. Not one of `DOSSIER_GATE_TYPES` — it opened at
        # build time, not level-1, and flips no arc42 section.
        return _approve_ui_review(conn, approval, org_id, resolved_by, identity)
    if approval["type"] in DOSSIER_GATE_TYPES:
        return _approve_dossier_gate(conn, approval, org_id, resolved_by, identity, decision=decision)
    if approval["type"] == CLOUD_CHANGE_GATE_TYPE:
        return _approve_cloud_change_gate(conn, approval, org_id, resolved_by, identity)
    if approval["type"] == SECTION_RATIFICATION_GATE:
        _require_section_ratification_approver(conn, approval, identity)
        if "close_proposal" in json.loads(approval["patch_data"] or "{}"):
            return _approve_close_proposal(conn, approval, org_id, resolved_by)
        return _approve_section_ratification(conn, approval, org_id, resolved_by)
    if approval["type"] == PROFILE_RATIFICATION_GATE:
        return _approve_profile_ratification(conn, approval, org_id, resolved_by)
    if approval["type"] == LEVEL_1_DECISION_GATE:
        return _approve_level_1_decision(
            conn, approval, org_id, resolved_by, identity,
            ratified_personas=ratified_personas, work_kind=work_kind,
            ratified_repos=ratified_repos, ratified_stages=ratified_stages,
        )
    if approval["type"] == SEAM_CHANGE_GATE:
        return _approve_seam_change(conn, approval, org_id, resolved_by, identity)
    if approval["type"] == DRIFT_CHECK_GATE:
        return _resolve_drift_check(conn, approval, org_id, resolved_by, identity, classification="fine")

    # `feature_build_pr` and any other bare-`pr_url` gate: ADR 0153
    # §4 — our servers never merge. The decision is recorded; the merge happens in GitHub
    # under the customer's own branch rules.
    db.resolve_approval(conn, approval_id, status="approved", resolved_by=resolved_by)
    return db.get_approval(conn, org_id, approval_id)


def reject_approval(
    conn, org_id: str, approval_id: str, reason: str, resolved_by: str,
    identity: Optional["Identity"] = None, decision: str = "reject",
) -> dict:
    """`decision` (unit D16, ADR 0108 §9) is the verb that led here — `"reject"` by
    default (the plain `/reject` route has no other meaning), or `"kill"`/`"recycle"`
    when called from `resolve_approval_decision`'s shared reject/kill/recycle dispatch.
    Every existing type here ignores it; `planning_question` is the first for which
    `reject` and `kill` diverge (VD1/VD11 — `reject` re-runs planning, `kill` abandons the
    run for good)."""
    if not reason or not reason.strip():
        raise ValueError("A reject reason is required")

    approval = db.get_approval(conn, org_id, approval_id)
    if not approval:
        raise LookupError(f"Approval {approval_id} not found")
    if approval["status"] != "pending":
        raise ValueError(personas.refusal_text("not_pending", _refused_item_persona(approval)))
    # ADR 0151 §2: same owner check as `approve_approval`, before any write.
    if not _gate_has_own_check(approval):
        _require_gate_owner(conn, approval, org_id, identity)

    if approval["type"] == PLANNING_QUESTION_GATE:
        return _reject_planning_question(
            conn, approval, org_id, reason, resolved_by, decision, _answerer_id(identity, resolved_by),
        )
    if approval["type"] == SEAM_CHANGE_GATE:
        return _reject_seam_change(conn, approval, org_id, reason, resolved_by, identity)
    if approval["type"] == UI_REVIEW_GATE:
        # unit D17 (ADR 0109 §4): reject / kill create no merge gate; the PR stays draft
        # and the reason reaches it as one blocking comment (ADR 0013).
        return _reject_ui_review(conn, approval, org_id, reason, resolved_by, identity)
    if approval["type"] == DRIFT_CHECK_GATE:
        # Rejecting a drift question is the human saying "something wrong" (ADR 0094 §6) —
        # the reason is that classification's note. The section's text still followed
        # reality through the ordinary re-derivation; this only decides whether it scores.
        return _resolve_drift_check(
            conn, approval, org_id, resolved_by, identity, classification="something_wrong", reason=reason
        )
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
        if approval["type"] == SECTION_RATIFICATION_GATE and "close_proposal" in json.loads(approval["patch_data"] or "{}"):
            # spec phase-b/86 VD12: a proposal sent nothing back — the section, its signatures and
            # its notes are unchanged, so the note withdrawal below does not run.
            return db.get_approval(conn, org_id, approval_id)
        if approval["type"] == SECTION_RATIFICATION_GATE:
            # unit U5, ADR 0145 §3, VD10 (Review Note 4): send-back withdraws every
            # active note on this section, on the server, so it holds from the Inbox
            # and from Product alike. A section with no active notes is a no-op; no
            # job is enqueued. Runs only after the approver check and the resolve above.
            payload = json.loads(approval["patch_data"] or "{}")
            section = db.get_baseline_section_by_id(conn, org_id, payload.get("baseline_section_id"))
            if section:
                db.withdraw_product_notes(
                    conn, org_id, section["product_id"],
                    arc42_section=section["arc42_section"], withdrawn_by=resolved_by,
                )
        return db.get_approval(conn, org_id, approval_id)
    if approval["type"] == LEVEL_1_DECISION_GATE:
        return _reject_level_1_decision(conn, approval, org_id, reason, resolved_by, identity)
    if approval["type"] in DOSSIER_GATE_TYPES:
        dossier = db.get_dossier_by_run_id(conn, org_id, approval["run_id"]) if approval["run_id"] else None
        if not dossier:
            raise LookupError(f"No dossier found for approval {approval['id']}")
        _require_assigned_or_substitute(conn, dossier, approval["persona"], identity)
        if decision in ("reject", "recycle"):
            _refuse_closing_go_no_go_send_back(conn, org_id, approval)
        return _reject_dossier_gate(conn, approval, org_id, reason, resolved_by, decision)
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
    # act on it; that's a larger decision the ADR explicitly leaves open.
    _post_pr_rejection_blocker(conn, approval["pr_url"], org_id, reason)

    db.resolve_approval(conn, approval_id, status="rejected", reason=reason, resolved_by=resolved_by)
    return db.get_approval(conn, org_id, approval_id)


def _post_pr_rejection_blocker(conn, pr_url: str, org_id: str, reason: str) -> None:
    """The one ADR 0013 blocking-comment poster (ADR 0001's write-back channel). Extracted
    from `reject_approval`'s generic path so `ui_review`'s reject (unit D17) reuses it
    rather than adding a second poster. D6: link to the app only, no approve/reject
    affordance in the comment itself."""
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

    code, out, err = _github_pr_write(conn, org_id, pr_url, comment="\n".join(comment_lines))
    if code != 0:
        raise RuntimeError(f"GitHub PR comment failed: {err or out}")


# --- Decision verbs (unit D12, ADR 0102 §1) ---------------------------
#
# `approvals.status` keeps exactly its three existing values (`pending|approved|rejected`)
# — it is read by every dispatch branch above, in both backends and the SPA, and none of
# them is touched here. The verb a reviewer actually invoked lives in the new `decision`
# column instead, written by `db.set_approval_decision` — a column-only UPDATE that never
# reads or writes `status`. `approve`/`reject` still run through the existing
# `approve_approval`/`reject_approval` dispatch unchanged; `kill` and `recycle` reuse
# `reject_approval` too (both map to `status="rejected"` per the table below) — the only
# thing `recycle` adds beyond `reject` is task 02's regeneration job, layered on top of
# this function, never inside it. `hold` is the one verb that never calls either: it must
# leave `status` at `pending` and the row in the queue (Review Note 2).

LEGAL_DECISIONS = ("approve", "approve_with_conditions", "reject", "kill", "hold", "recycle")

DECISION_TO_STATUS = {
    "approve": "approved",
    "approve_with_conditions": "approved",
    "reject": "rejected",
    "kill": "rejected",
    "hold": "pending",
    "recycle": "rejected",
}

_REASON_REQUIRED_DECISIONS = ("reject", "kill", "recycle")

# Unit D12 tasks/02 (ADR 0102 §2, VD10/VD11). `repo_handoff`'s only producer is a
# byproduct of approving the level-1 gate, and `feature_intent`'s only producer is an
# inbound ADO webhook ingress — neither is an independently re-invokable agent call, so
# recycling either is refused outright rather than silently no-op'd or guessed at.
NOT_RECYCLABLE_PACKET_TYPES = ("repo_handoff", "feature_intent")


def _resolve_recycle_packet_id(approval: dict, packet_id: Optional[str]) -> Optional[str]:
    """The caller-supplied `packet_id` (the same `DecisionRequest` field
    `approve_with_conditions` already reuses) names the packet to recycle. Falls back to
    a packet id recorded on the approval's own `patch_data`, under any of the
    per-flow key names in use today, for a caller that already has the approval loaded
    and did not think to resupply the id."""
    if packet_id:
        return packet_id
    patch_data = approval.get("patch_data")
    if not patch_data:
        return None
    try:
        data = json.loads(patch_data)
    except (TypeError, ValueError):
        return None
    for key in ("packet_id", "feature_spec_packet_id", "test_plan_packet_id", "deployment_view_packet_id"):
        if data.get(key):
            return data[key]
    return None


def _notify_packet_recycle(conn, org_id: str, packet: dict, reason: str, *, mode: str) -> None:
    """Steps 4/5 (unit D12 tasks/02): a recycled `customer_upload` or `absent` packet has
    no producing agent to re-run — it re-uses P4's generic broadcast notifier
    (`notify_approval_created`) rather than a second notification mechanism."""
    from agent_monitoring.notifications import notify_approval_created

    if mode == "reask":
        detail = (
            f"Recycle requested for a declared-absent '{packet['type']}' packet "
            f"({packet['id']}) — reviewer's reason: {reason}. Please provide this packet."
        )
    else:
        detail = (
            f"Recycle requested for the uploaded '{packet['type']}' packet "
            f"({packet['id']}) — reviewer's reason: {reason}. Please upload a revised version."
        )
    notify_approval_created("packet_recycle", run_id=None, detail=detail, conn=conn, org_id=org_id)


def _regenerate_recycled_packet(
    conn, org_id: str, packet: dict, reason: str, *, approval_id: Optional[str] = None,
) -> None:
    """Unit D12 tasks/02 (ADR 0102 §2, VD3/VD4). Dispatches by the packet's *producer*
    (not only its type) — the same packet type can arrive from an agent, a customer
    upload, or a declared absence (unit D10), and each recycles differently:

    - `producer == "absent"` (Step 5): re-asks for the packet, no job, no packet row.
    - `producer == "customer_upload"` (Step 4): notifies the uploader with the reason,
      no job.
    - `producer == "agent"`: enqueues one regeneration job for the producing agent,
      carrying the reason. The packet is marked `superseded` the moment the job is
      requested, not when it finishes — a failed regeneration job then leaves the old
      packet inert and the failure visible instead of silently staying authoritative for
      a redo nobody completed, and it is never auto-retried (Review Note 5). The job's
      own `create_packet`/`supersede_packet` call, if it succeeds, writes the real
      replacement with `version` + 1 and `supersedes` pointing here.

    No cascade (Review Note 4): only this one packet is touched or enqueued for; nothing
    derived from it is regenerated, marked, or enqueued here.
    """
    from agent_core.orchestrator import enqueue_job

    producer = packet["producer"]
    if producer == "absent":
        _notify_packet_recycle(conn, org_id, packet, reason, mode="reask")
        return
    if producer == "customer_upload":
        _notify_packet_recycle(conn, org_id, packet, reason, mode="reupload")
        return

    payload = packet.get("payload_json") or {}
    recycle_action = payload.get("_recycle_action")
    recycle_argv = payload.get("_recycle_argv")
    if not recycle_action or not recycle_argv:
        raise ValueError(
            f"packet {packet['id']!r} (type={packet['type']!r}) has no recorded "
            "regeneration input and cannot be recycled — it predates unit D12 tasks/02"
        )
    # unit R19 tasks/05 (VD11, Review Note 7): same refusal as `_maybe_resume_planning`
    # — a stashed argv naming only a local `--repo-path` predates R19 and is never
    # replayed against `/app` (ADR 0015).
    if _argv_value(recycle_argv, "--repo-path") and not _argv_value(recycle_argv, "--repo-connection-id"):
        if approval_id:
            db.set_approval_reason(
                conn, approval_id,
                "cannot recycle on our servers: the stashed invocation only names a "
                "local --repo-path, from a run that predates unit R19 (ADR 0149 §1) — "
                "refusing rather than replaying it against our own image (ADR 0015)",
            )
        return
    db.mark_packet_superseded(conn, org_id, packet["id"])
    argv = list(recycle_argv) + ["--recycle-of", packet["id"], "--recycle-reason", reason]
    if recycle_action == "plan" and packet["type"] == "feature_spec" and packet.get("subject_type") == "dossier":
        # spec phase-b/60 (ADR 0189 §3b): a planning regeneration carries the ledger too.
        learnings_path = _compose_dossier_learnings_file(conn, org_id, packet.get("subject_id"))
        if learnings_path:
            argv += ["--dossier-learnings", learnings_path]
    enqueue_job(recycle_action, argv, org_id)


def _require_gate_resolver(conn, approval: dict, org_id: str, identity: Optional["Identity"]) -> None:
    """Whoever may approve or reject this gate — each gate's own existing check where it
    has one, else `_require_gate_owner` (ADR 0151 §1's `hold` row)."""
    t = approval["type"]
    payload = json.loads(approval.get("patch_data") or "{}")
    if not _gate_has_own_check(approval):
        _require_gate_owner(conn, approval, org_id, identity)
    elif t == LEVEL_1_DECISION_GATE:
        dossier = _level_1_dossier(conn, approval, org_id)
        _require_level_1_eligible_or_substitute(conn, dossier, identity)
        _require_not_requester(dossier, identity)
    elif t == UI_REVIEW_GATE:
        _require_ui_review_approver(conn, approval, org_id, identity)
    elif t == CLOUD_CHANGE_GATE_TYPE:
        _require_cloud_change_approver(conn, approval, identity)
    elif t == "pr_review":
        _require_pr_review_escalation_approver(conn, approval, identity)
    elif t == SECTION_RATIFICATION_GATE:
        _require_section_ratification_approver(conn, approval, identity)
    else:
        if t in DOSSIER_GATE_TYPES:
            dossier = db.get_dossier_by_run_id(conn, org_id, approval["run_id"]) if approval["run_id"] else None
            persona = approval["persona"]
        else:  # seam_change, drift_check — the persona defaults their resolvers use
            dossier = db.get_dossier(conn, org_id, payload.get("dossier_id"))
            persona = approval.get("persona") or (
                SECTION_ACCOUNTABLE_PERSONA.get(payload.get("arc42_section"), "architect")
                if t == DRIFT_CHECK_GATE else "architect"
            )
        if not dossier:
            raise LookupError(f"No dossier found for approval {approval['id']}")
        _require_assigned_or_substitute(conn, dossier, persona, identity)


def _record_dossier_learning(conn, org_id: str, dossier_id: str, **fields) -> None:
    """Best-effort append to the request's learning ledger (ADR 0189 §2, VD7). A learning is
    context, never the decision of record — a failure to write one is logged and swallowed,
    it may never fail the send-back or resolution the human just made. Nothing reads the
    ledger back into a gate (ADR 0039), and nothing here touches a section (ADR 0093)."""
    try:
        db.create_dossier_learning(conn, org_id, dossier_id, **fields)
    except Exception:
        logger.exception("dossier learning write failed (dossier=%s event=%s)", dossier_id, fields.get("event"))


def _record_gate_learning(
    conn, org_id: str, approval: dict, event: str, text: str, resolved_by: str
) -> None:
    """The ledger write for a dossier-bound gate resolution (`rejected` /
    `approved_with_conditions`). A `pr_review` / `code_correction_*` gate belongs to a PR,
    not to the request's own decisions, and writes nothing."""
    try:
        if approval["type"] == "pr_review" or approval["type"].startswith("code_correction"):
            return
        dossier = _gate_dossier(conn, approval, org_id)
        if not dossier:
            return
        persona = approval.get("persona") or _gate_owner_persona(conn, approval, org_id)
    except Exception:
        logger.exception("dossier learning lookup failed (approval=%s)", approval.get("id"))
        return
    _record_dossier_learning(
        conn, org_id, dossier["id"],
        origin_kind="gate", origin_type=approval["type"], origin_id=approval["id"],
        event=event, text=text, author_persona=persona, author_user_id=resolved_by,
    )


def resolve_approval_decision(
    conn,
    org_id: str,
    approval_id: str,
    decision: str,
    *,
    reason: Optional[str] = None,
    resolved_by: str,
    identity: Optional["Identity"] = None,
    conditions: Optional[list] = None,
    packet_id: Optional[str] = None,
    ratified_personas: Optional[list] = None,
    answers: Optional[List[str]] = None,
    ratified_repos: Optional[list] = None,
    ratified_stages: Optional[list] = None,
) -> dict:
    """The one entry point for the six ADR 0102 §1 verbs. Shared reason validation for the
    three rejecting verbs (Review Note 3) happens before any of them touches the row."""
    if decision not in LEGAL_DECISIONS:
        raise ValueError(f"Unknown decision {decision!r} (allowed: {list(LEGAL_DECISIONS)})")
    if decision in _REASON_REQUIRED_DECISIONS and not (reason and reason.strip()):
        raise ValueError(f"A reason is required for {decision!r}")

    approval = db.get_approval(conn, org_id, approval_id)
    if not approval:
        raise LookupError(f"Approval {approval_id} not found")
    if approval["status"] != "pending":
        raise ValueError(personas.refusal_text("not_pending", _refused_item_persona(approval)))
    # ADR 0151 §1/§2 (spec phase-d/30 Review Notes 1–2): all six verbs — `hold` included —
    # belong to whoever may resolve the gate, checked before any other validation or write.
    _require_gate_resolver(conn, approval, org_id, identity)

    if decision == "hold":
        db.set_approval_decision(conn, approval_id, decision, reason=reason)
        return db.get_approval(conn, org_id, approval_id)

    if decision in ("approve", "approve_with_conditions"):
        approve_approval(
            conn, org_id, approval_id, resolved_by, identity=identity,
            ratified_personas=ratified_personas, answers=answers,
            ratified_repos=ratified_repos, ratified_stages=ratified_stages,
        )
        conditions_json = json.dumps(conditions) if decision == "approve_with_conditions" and conditions else None
        db.set_approval_decision(conn, approval_id, decision, conditions_json=conditions_json)
        if conditions_json:
            _record_gate_learning(
                conn, org_id, approval, "approved_with_conditions",
                "\n".join(str(c) for c in conditions), resolved_by,
            )
        if decision == "approve_with_conditions" and conditions and packet_id:
            # Nothing verifies a condition (ADR 0102 §1 Consequences, deliberate) — this
            # only makes it visible on the packet for whoever signs next.
            db.attach_conditions_to_packet(conn, org_id, packet_id, conditions)
        return db.get_approval(conn, org_id, approval_id)

    # reject, kill, recycle: all three map to status="rejected" (ADR 0102 §1) and all three
    # require a reason (validated above), so they share the existing reject dispatch. What
    # distinguishes them is recorded only in `decision` — `kill` closes the subject for good
    # and `recycle` additionally regenerates (task 02); neither difference belongs in
    # `reject_approval`, which stays exactly as it was for plain `reject`.
    #
    # `recycle`'s target packet is resolved and validated *before* the row is touched
    # (same pattern as the shared reason check above) — VD10/VD11 refuse `repo_handoff`/
    # `feature_intent` with a 400 and must leave the approval untouched and no packet
    # row changed, not partially resolve it first.
    target_packet = None
    if decision == "recycle":
        # ADR 0230 2026-10-03 correction note: no packet to recycle and no signer to re-open it.
        _refuse_closing_go_no_go_send_back(conn, org_id, approval)
        if approval["type"] == PLANNING_QUESTION_GATE:
            # unit D16 (ADR 0108 §9, VD11): same precedent as `repo_handoff`/
            # `feature_intent` below, but keyed on the *approval* type — a question has no
            # packet to resolve `_resolve_recycle_packet_id` against, so this must run
            # first. A 422 (not the 400 the packet-type check below raises via
            # `ValueError`) — see `_approve_planning_question` for why VD5/VD11 both use
            # `HTTPException` directly.
            raise HTTPException(
                status_code=422,
                detail=(
                    "'planning_question' approvals cannot be recycled — its only "
                    "producer is a live Feature Planning re-run, and re-running it with "
                    "no new input just re-asks the same question (VD11). Use 'approve' "
                    "with answers, or 'kill' to abandon the run."
                ),
            )
        if approval["type"] == UI_REVIEW_GATE:
            # unit D17 (ADR 0109 §4, spec `tasks/03` Step 3): same precedent as
            # `planning_question` above — `ui_review` holds no packet, so there is nothing
            # for `_resolve_recycle_packet_id` to name, and its "producer" (Feature Build)
            # re-run with the same task file just rebuilds the same diff. A reviewer who
            # wants a different diff **rejects** with a reason (that becomes the ADR 0013
            # blocking comment and the author re-runs the build), or **kills** the run.
            raise HTTPException(
                status_code=422,
                detail=(
                    "'ui_review' approvals cannot be recycled — there is no independently "
                    "re-invokable producer for the diff this gate holds. Use 'reject' with "
                    "a reason (it reaches the PR as a blocking comment and the author "
                    "re-runs the build), 'approve' to sign off the diff, or 'kill' to "
                    "abandon the run."
                ),
            )
        target_packet_id = _resolve_recycle_packet_id(approval, packet_id)
        if not target_packet_id:
            raise ValueError("'recycle' requires packet_id naming the packet to regenerate")
        target_packet = db.get_packet(conn, org_id, target_packet_id)
        if target_packet is None:
            raise LookupError(f"No packet {target_packet_id!r} for org {org_id!r}")
        if target_packet["type"] in NOT_RECYCLABLE_PACKET_TYPES:
            reason_detail = (
                "its only producer is a byproduct of approving the level-1 gate — the fix "
                "for a wrong hand-off is revisiting level-1, not recycling (VD10)"
                if target_packet["type"] == "repo_handoff"
                else "its only producer is an inbound ADO webhook ingress, not an "
                "independently re-invokable agent step (VD11)"
            )
            raise ValueError(f"'{target_packet['type']}' packets cannot be recycled — {reason_detail}")

    # Read before the row resolves — the same state `_approve_dossier_gate` sees on approve.
    kill_closes_dossier = False
    if decision == "kill" and approval["type"] == "feature_scope" and approval.get("run_id"):
        scope_dossier = db.get_dossier_by_run_id(conn, org_id, approval["run_id"])
        kill_closes_dossier = bool(scope_dossier) and _is_closing_go_no_go(conn, org_id, approval, scope_dossier)

    reject_approval(conn, org_id, approval_id, reason, resolved_by, identity=identity, decision=decision)
    db.set_approval_decision(conn, approval_id, decision)
    if decision in ("reject", "kill"):
        _record_gate_learning(conn, org_id, approval, "rejected", reason.strip(), resolved_by)

    if decision in ("reject", "kill", "recycle") and approval["type"] == "test_coverage":
        # unit U20 (ADR 0207 §1/§5, VD5): a rejected/killed/recycled `test_coverage` gate
        # closes the 'VyomGrid · QA sign-off' check as `action_required` — enqueue only,
        # never a GitHub call here (ADR 0059). Best-effort: a failure here never fails the
        # decision.
        try:
            qa_check_dossier = (
                db.get_dossier_by_run_id(conn, org_id, approval["run_id"]) if approval.get("run_id") else None
            )
            if qa_check_dossier:
                enqueue_qa_check_job(
                    conn, org_id, qa_check_dossier["id"], "action_required", reason, resolved_by,
                )
        except Exception:
            logger.exception("qa-check enqueue failed for approval %s", approval_id)

    if decision == "kill":
        # unit D18 (ADR 0112 §3, spec `tasks/01` Step 3): a `kill` whose subject is a
        # dossier is terminal and a refusal — the highest-signal entry recordable. Nothing
        # is written when the killed subject is not a dossier (a packet/PR kill), nor for
        # `hold` (Review Note 3 — this branch is keyed on the verb, not on a non-null
        # decision). Best-effort (Review Note 5).
        killed_approval = db.get_approval(conn, org_id, approval_id)
        killed_dossier = (
            db.get_dossier_by_run_id(conn, org_id, killed_approval["run_id"])
            if killed_approval and killed_approval.get("run_id") else None
        )
        if killed_dossier:
            _record_experience_entry(
                conn, org_id, killed_dossier, event="killed",
                decision=decision, reason=reason,
                conditions_json=killed_approval.get("conditions"),
            )
            if kill_closes_dossier:
                # spec phase-b/78 VD3 (ADR 0230 2026-10-03 correction note): a kill at the
                # closing go/no-go still closes the request. Like the admin hand-close — no
                # `close-update` (ADR 0235 §1: a killed request changes nothing), no benchmark.
                db.close_dossier(conn, org_id, killed_dossier["id"])

    if decision == "recycle":
        # unit D18 (ADR 0112 §3, spec Review Note 1): the `recycled` experience entry is
        # written **before** `_regenerate_recycled_packet` — regeneration overwrites the
        # packet the reviewer refused, so the pre-regeneration snapshot must be captured
        # first. Ordering here is load-bearing and checked by the spec's criterion 5.
        recycle_dossier = (
            db.get_dossier_by_run_id(conn, org_id, approval["run_id"])
            if approval.get("run_id") else None
        )
        if recycle_dossier:
            _record_experience_entry(
                conn, org_id, recycle_dossier, event="recycled",
                decision=decision, reason=reason,
                conditions_json=approval.get("conditions"),
                extra={"recycled_packet": {
                    "id": target_packet.get("id"),
                    "type": target_packet.get("type"),
                    "version": target_packet.get("version"),
                    "producer": target_packet.get("producer"),
                    "approval_type": approval.get("type"),
                    "payload_digest": "sha256:" + hashlib.sha256(
                        json.dumps(target_packet.get("payload_json"), sort_keys=True, default=str).encode()
                    ).hexdigest(),
                }},
            )
        _regenerate_recycled_packet(conn, org_id, target_packet, reason, approval_id=approval_id)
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
    """The one auth dependency for every `/api/*` route (phase-b/12). Three extractors —
    a session cookie, an `Authorization: Bearer` human PAT, or (ADR 0191, unit R21) a
    platform-minted internal service credential — the first two resolving to the same
    (user, org) shape; `auth_source` only gates CSRF enforcement. The third resolves to
    `user_id=None` — a token that satisfies no persona or membership check by
    construction, never a decider (ADR 0191 §1, ADR 0151). There is no unauthenticated
    path: a request with none of the three credentials is a 401.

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

        # Third extractor branch (ADR 0191, unit R21): a platform-minted, per-org
        # internal credential — never a person's. `user_id=None` by construction:
        # there is no user to attribute, and every persona/membership/gate check
        # guards on `identity.user_id and ...`, so this identity fails all of them
        # closed rather than silently satisfying one (spec phase-b/62 Review Note 1).
        try:
            conn = db.get_connection(db_path)
            try:
                cred_row = db.get_internal_service_credential_by_hash(conn, token_hash)
            finally:
                conn.close()
        except Exception as exc:  # noqa: BLE001 — fail closed, same posture as the bearer branch
            raise HTTPException(status_code=503, detail="Cannot verify credential") from exc
        if cred_row is not None:
            if request.method != "GET" or not _INTERNAL_CREDENTIAL_ALLOWED_PATH.match(request.url.path):
                # Scoped by construction (ADR 0191 §1): the internal credential
                # reaches only the packet-read GET the hosted worker's own admission
                # call makes — never a decision route, never a list/browse route.
                raise HTTPException(
                    status_code=403,
                    detail="The platform's internal admission credential cannot read this route (ADR 0191 §1)",
                )
            return Identity(
                org_id=cred_row["org_id"],
                user_id=None,
                email=None,
                auth_source="internal",
            )

    raise HTTPException(status_code=401, detail="Authentication required")


# The routes the hosted worker's admission reads call (ADR 0191 §1, amended 2026-09-28 to add
# the ratified required-set fetch; enumerated in map/05-surface-map.md §6.1). Any other path with
# an internal credential is refused above.
_INTERNAL_CREDENTIAL_ALLOWED_PATH = re.compile(
    r"^/api/(packets/[^/]+|dossiers/[^/]+/required-packets)$"
)


def require_csrf_header(request: Request, identity: Identity = Depends(get_identity)) -> Identity:
    _check_csrf(identity, request.headers.get("x-csrf-token"))
    return identity


def require_org_identity(identity: Identity = Depends(get_identity)) -> Identity:
    """For every route that scopes its query or write by `identity.org_id` implicitly
    (no `{org_id}` path segment checked through `_require_org_membership`/`_require_org_admin`)
    — a waiting user with no org (`org_id=None`, ADR 0091) must get a clean 403 here
    rather than the route querying or writing with a null tenant scope. Routes that
    already take an explicit `{org_id}` path segment and check it, or that explicitly
    handle a zero-org identity themselves (`GET /api/me`, `GET /api/orgs`,
    `POST /api/session/switch-org`), keep using `get_identity`/`require_csrf_header` directly."""
    if identity.org_id is None:
        raise HTTPException(status_code=403, detail="No org membership yet")
    return identity


def require_org_csrf_header(identity: Identity = Depends(require_csrf_header)) -> Identity:
    """`require_org_identity`'s CSRF-checked counterpart, for mutating routes with the
    same implicit-org-scope shape."""
    if identity.org_id is None:
        raise HTTPException(status_code=403, detail="No org membership yet")
    return identity


def require_cookie_decider(identity: Identity = Depends(require_org_identity)) -> Identity:
    """ADR 0151 §4 (spec phase-d/30 VD4): a decision — approve, reject, a decision verb,
    sign, mark absent, ratify — needs a signed-in browser session. A bearer (PAT) caller
    is refused. Applied as a route dependency on decision routes only; reads keep
    accepting a PAT (Review Note 3). CSRF stays with each route's own identity dependency."""
    if identity.auth_source != "cookie":
        raise HTTPException(status_code=403, detail=DECISION_TOKEN_REFUSED)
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


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _assemble_decision_record(conn, org_id: str, dossier: dict, closed_by: Optional[str] = None) -> dict:
    """The inputs of the digest's `## The decision record` (ADR 0188 §1), read from rows that
    already exist — no store change. `session_digest.py` stays storage-free, so the caller
    (this function) assembles them, exactly as it does `context_jsons`."""
    members = {}
    for m in db.list_org_members(conn, org_id):
        name = " ".join(x for x in (m.get("first_name"), m.get("last_name")) if x) or m.get("email")
        members[m["user_id"]] = name
        members[m.get("email")] = name

    def who(x):
        return members.get(x, x) if x else None

    approvals = {
        a["id"]: a
        for a in dossier_gate_approvals(conn, org_id, dossier, db.list_approvals(conn, org_id))
        + db.find_level_1_decisions(conn, org_id, dossier["id"])
    }
    # A `hold` gate stays pending (ADR 0179 §2) and is not a decision — only resolved rows.
    resolved = sorted(
        (a for a in approvals.values() if a["status"] != "pending"),
        key=lambda a: a.get("resolved_at") or "",
    )
    gates = []
    for a in resolved:
        try:
            auto = json.loads(a.get("patch_data") or "{}")
        except (TypeError, ValueError):
            auto = {}
        auto = auto if isinstance(auto, dict) else {}
        try:
            conditions = json.loads(a["conditions"]) if a.get("conditions") else None
        except (TypeError, ValueError):
            conditions = [a["conditions"]]
        gates.append({
            "gate": a.get("type"),
            "persona": a.get("persona"),
            "verb": a.get("decision"),
            "resolved_by": who(a.get("resolved_by")),
            "resolved_at": a.get("resolved_at"),
            "standing_in": bool(a.get("resolved_by")) and a.get("resolved_by") != a.get("assigned_to"),
            "agent_decided": auto.get("auto") is True,
            "agent_enabled_by": who(auto.get("enabled_by")) if auto.get("auto") is True else None,
            "reason": a.get("reason"),
            "conditions": conditions if isinstance(conditions, list) else None,
        })

    terminal = None
    for e in db.list_experience_entries(conn, org_id):
        if e["dossier_id"] == dossier["id"] and e["event"] in ("closed", "killed"):
            if terminal is None or e["sequence"] >= terminal["sequence"]:
                terminal = e
    closed = None
    payload: dict = {}
    if terminal:
        try:
            payload = json.loads(terminal.get("payload_json") or "{}")
        except (TypeError, ValueError):
            payload = {}
        reason = terminal.get("reason")
        actor = closed_by
        if terminal["event"] == "closed":
            closing = [a for a in resolved if a.get("type") == "feature_scope" and a["status"] == "approved"]
            if closing:
                reason = reason or closing[-1].get("reason")
                actor = actor or closing[-1].get("resolved_by")
        closed = {
            "event": "shipped" if terminal["event"] == "closed" else "killed by hand",
            "reason": reason,
            "by": who(actor),
            "at": terminal.get("occurred_at"),
        }

    _, meta = split_dossier_claims(dossier.get("claims_json"))
    send_backs = [
        {"section": sec, "reason": v.get("reason"), "by": who(v.get("by")), "at": v.get("at")}
        for sec, v in (meta.get("section_sent_back") or {}).items()
        if isinstance(v, dict)
    ]
    record = {"closed": closed, "gates": gates, "send_backs": send_backs}
    # ADR 0250 §2: what the work did not meet is recorded here, never asked — the
    # planned-vs-actual difference and each finished PR review's criteria not `met`. Only a
    # shipped close writes `actual` touches, so a killed request records none of this.
    if closed and closed["event"] == "shipped":
        from agent_monitoring import benchmark

        _, unpredicted, unreached = benchmark.touch_difference(conn, org_id, dossier["id"])
        review_items = [
            {"pr_url": url, "criterion": c.get("criterion"), "verdict": c.get("verdict")}
            for url, entry in request_pr_reviews(dossier).items()
            if entry.get("status") == "done"
            for c in entry.get("criteria") or []
            if isinstance(c, dict) and c.get("verdict") != "met"
        ]
        record["not_met"] = {
            "unpredicted": [f"{t} {k}" for t, k in unpredicted],
            "unreached": [f"{t} {k}" for t, k in unreached],
            "pr_review": review_items,
        }
    if payload.get("owed_evidence"):
        record["owed_evidence"] = payload["owed_evidence"]
        record["acknowledged_missing_evidence"] = bool(payload.get("acknowledged_missing_evidence"))
    try:
        build_records = _dossier_build_records(conn, org_id, dossier)
    except Exception:  # noqa: BLE001 - a report never blocks the record it sits in
        logger.exception("build records failed for dossier %s; record rendered without them", dossier["id"])
        build_records = []
    if build_records:
        record["build_records"] = build_records
    return record


def _dossier_build_records(conn, org_id: str, dossier: dict) -> List[dict]:
    """spec phase-b/93 VD4: per repo, the latest `succeeded` native build of this dossier
    (`runs.dossier_id`) whose snapshot holds a `build_record` (VD3). Each evidence result
    gains its quote from the signed `feature_spec` evidence page — the run's own packet,
    else the dossier's latest signed one. Read for the digest only: nothing gates on it
    (ADR 0227, Review Note 2)."""
    latest: Dict[str, Tuple[dict, dict]] = {}
    for run in db.list_runs(conn, org_id, status="succeeded", dossier_id=dossier["id"], limit=1000):
        if run.get("dossier_id") != dossier["id"] or run.get("action") not in FEATURE_BUILD_ACTIONS:
            continue
        try:
            raw = db.get_context_snapshot(conn, run["run_id"])
            build_record = ((json.loads(raw) if raw else {}).get("feature_build") or {}).get("build_record")
        except (TypeError, ValueError, AttributeError):
            continue
        if not isinstance(build_record, dict):
            continue
        repo = run.get("repo") or ""
        held = latest.get(repo)
        if held is None or (run.get("completed_at") or "") > (held[0].get("completed_at") or ""):
            latest[repo] = (run, build_record)
    if not latest:
        return []

    signed = {
        p["id"]: p
        for p in db.list_packets(conn, org_id, subject_type="dossier", subject_id=dossier["id"], type="feature_spec")
        if p.get("status") == "signed"
    }

    def items(packet: Optional[dict]) -> Dict[str, dict]:
        evidence = ((packet or {}).get("payload_json") or {}).get("evidence") or {}
        return {i.get("id"): i for i in evidence.get("items") or [] if isinstance(i, dict)}

    fallback = items(list(signed.values())[-1]) if signed else {}
    out = []
    for repo in sorted(latest):
        run, build_record = latest[repo]
        item_of = items(signed[run["packet_id"]]) if run.get("packet_id") in signed else fallback
        out.append({
            "repo": repo,
            "tech_answers": [a for a in build_record.get("tech_answers") or [] if isinstance(a, dict)],
            # spec phase-b/95 VD2: `source` and `ref` say which brain section or repo-docs page the
            # statement came from — the close routes a wrong one by them. The digest renders neither.
            "evidence_results": [
                dict(
                    r,
                    quote=(item_of.get(r.get("id")) or {}).get("quote"),
                    source=(item_of.get(r.get("id")) or {}).get("source"),
                    ref=(item_of.get(r.get("id")) or {}).get("ref"),
                    also_in=(item_of.get(r.get("id")) or {}).get("also_in") or [],
                )
                for r in build_record.get("evidence_results") or []
                if isinstance(r, dict)
            ],
            "changed": [c for c in build_record.get("changed") or [] if isinstance(c, dict)],
        })
    return out


def _write_session_digest_stage1(conn, org_id: str, session_id: str, closed_at: str, closed_by: Optional[str] = None):
    """Stage 1 (spec 09 task 03, D9 / ADR 0049): render the deterministic digest for a
    just-closed session and persist it. Returns `(session_row, sessions_with_digests)`;
    the caller materialises once it has a `repo_root`. Never calls a model."""
    from agent_core.agents import session_digest as session_digest_mod
    from agent_core.context import docs_bridge

    runs = db.list_session_runs(conn, session_id)
    context_jsons = [db.get_context_snapshot(conn, r["run_id"]) for r in runs]
    session = db.get_session(conn, org_id, session_id)
    decision_record = None
    dossier = db.get_dossier(conn, org_id, session["dossier_id"]) if session.get("dossier_id") else None
    if dossier:
        try:
            decision_record = _assemble_decision_record(conn, org_id, dossier, closed_by)
        except Exception:  # noqa: BLE001 - the record never blocks the digest
            logger.exception("decision record failed for dossier %s; digest rendered without it", dossier["id"])
    digest_markdown = session_digest_mod.render_digest(session, runs, context_jsons, decision_record)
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
            conn, org_id, session["id"], closed_at, closed_by=resolved_by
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


SPA_DIST_DIR = Path(__file__).resolve().parent.parent / "frontend" / "dist"


