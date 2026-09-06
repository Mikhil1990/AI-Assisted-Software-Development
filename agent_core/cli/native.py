"""agent-cli context / plan-context / apply-patch — the deterministic no-LLM steps the claude_plugin skills call."""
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


def cmd_context(args: argparse.Namespace) -> int:
    """Deterministic context gathering (diff + Product Understanding + Incident Learning) —
    no LLM call. Used by the claude_plugin change-impact/code-correction skills so the
    calling Claude Code session can do the actual Change Impact / Code Correction reasoning
    natively (this same conversation, no nested `claude` CLI subprocess) instead of shelling
    out to `agent-cli impact`/`agent-cli correct`, which spawn their own single-shot LLM call.
    """
    repo_root = Path(args.repo_path).resolve()
    diff, modified_files, diff_meta = resolve_impact_diff(
        repo_root,
        base_branch=args.base,
        local_mode=args.local,
        head_branch=args.head,
        pr_number=args.pr,
    )

    if not modified_files:
        print(format_no_diff_help(diff_meta))
        return 0

    diff = truncate_diff(diff)
    context = ContextBus(
        git_diff=diff,
        modified_files=modified_files,
        metadata={"repo_root": str(repo_root), "diff": diff_meta},
    )

    ProductUnderstandingAgent().execute(context)
    IncidentLearningAgent().execute(context)

    output = {
        "git_diff": context.git_diff,
        "modified_files": context.modified_files,
        "product_understanding": context.product_understanding.model_dump() if context.product_understanding else None,
        "past_incidents": [record.model_dump() for record in context.past_incidents],
        "incident_blind_spots": context.metadata.get("incident_blind_spots", []),
        "diff_meta": diff_meta,
    }
    text = json.dumps(output, indent=2)
    if args.output:
        output_path = Path(args.output)
        if not output_path.is_absolute():
            output_path = repo_root / output_path
        output_path.write_text(text, encoding="utf-8")
        print(f"Context written to {output_path}")
    else:
        print(text)
    return 0


def cmd_plan_context(args: argparse.Namespace) -> int:
    """Deterministic context gathering for Feature Planning (no LLM call) — Product
    Understanding context scoped to any files the caller already suspects are related
    (from earlier conversation, if any), plus the full product-rules.md so the planner
    still has something to ground on when no files are known yet. Used by the
    claude_plugin feature-planning skill so the calling Claude Code session can ask
    clarifying questions and write the Spec Plan/Task File itself instead of via an
    `agent-cli plan` subprocess call."""
    repo_root = Path(args.repo_path).resolve()
    context = ContextBus(modified_files=args.files or [], metadata={"repo_root": str(repo_root)})
    ProductUnderstandingAgent().execute(context)

    from agent_core.agents.onboarding import resolve_repo_profile_dir

    rules_file = resolve_repo_profile_dir(repo_root) / "AGENTS.md"
    product_rules_full = rules_file.read_text(encoding="utf-8") if rules_file.is_file() else ""

    output = {
        "product_understanding": context.product_understanding.model_dump() if context.product_understanding else None,
        "product_rules_full": product_rules_full,
    }
    text = json.dumps(output, indent=2)
    if args.output:
        output_path = Path(args.output)
        if not output_path.is_absolute():
            output_path = repo_root / output_path
        output_path.write_text(text, encoding="utf-8")
        print(f"Context written to {output_path}")
    else:
        print(text)
    return 0


def cmd_apply_patch(args: argparse.Namespace) -> int:
    """Deterministic apply/test/push/PR step (no LLM call) — applies a patch produced
    elsewhere (e.g. natively by a Claude Code skill session) on a new branch, runs the
    sandbox test command, and opens a PR only if it passes. Wraps the same
    apply_and_propose_patch() the CodeCorrectionAgent itself uses. --draft/--pr-title/
    --commit-message let feature-build reuse this same step for its own draft PRs
    instead of forking the apply/test/push/PR logic."""
    repo_root = Path(args.repo_path).resolve()
    patch = Path(args.patch_file).read_text(encoding="utf-8")
    explanation = Path(args.explanation_file).read_text(encoding="utf-8") if args.explanation_file else ""
    change_impact_report = (
        Path(args.impact_report_file).read_text(encoding="utf-8") if args.impact_report_file else "(none)"
    )

    result = apply_and_propose_patch(
        repo_root=repo_root,
        patch=patch,
        explanation=explanation,
        test_command=args.test_command,
        incident_titles=args.incident_titles or "",
        draft=getattr(args, "draft", False),
        pr_title=getattr(args, "pr_title", None),
        commit_message=getattr(args, "commit_message", None),
        change_impact_report=change_impact_report,
        branch_prefix=args.branch_prefix,
    )

    print(json.dumps(result.model_dump(), indent=2))
    if result.detail:
        print(f"\n{result.detail}", file=sys.stderr if result.status != "proposed" else sys.stdout)
    return 0 if result.status == "proposed" else 1


def cmd_admit_packet(args: argparse.Namespace) -> int:
    """Deterministic packet-admission check (no LLM call) — unit D11, ADR 0101 §3.

    This is the convergence point the plugin's native skills reach so both execution
    paths run the **same** one validation function, never a second copy: headless
    `agent-cli build` calls `agent_core.packet_admission.require_admitted_packet`
    inline, and every gated `claude_plugin` skill shells to this command, which calls
    the identical function. Same typed `PacketAdmissionError`, same four-part
    `format_refusal` diagnostic, same non-zero exit from either door.

    Fails closed (ADR 0101 §2): a missing, unsigned, wrong-type, wrong-org,
    wrong-addressee or hosted-unreachable packet prints the diagnostic to stderr and
    returns 1. There is **no** skip / force / offline flag (VD3). A human-declared
    `absent` packet is a valid, signed resolution — it passes, and the confirmation
    line notes the feature reads yellow (ADR 0099 §4), a visibly separate outcome from
    "no packet".
    """
    from agent_core.packet_admission import (
        PacketAdmissionError,
        format_refusal,
        require_admitted_packet,
    )

    dossier_id = getattr(args, "dossier_id", None)

    # Mode exclusivity, before any I/O (Evaluation Criterion — no HTTP call on a usage
    # error). `--dossier-id` admits the whole ratified set; `--packet-id`/`--expected-type`
    # is the single-type door D11 shipped, unchanged.
    if dossier_id and (args.packet_id or args.expected_type):
        print(
            "Error: pass either --dossier-id (admits the whole ratified set) or "
            "--packet-id with --expected-type (one packet), not both.",
            file=sys.stderr,
        )
        return 2
    if not dossier_id and not (args.packet_id and args.expected_type):
        print(
            "Error: --dossier-id, or --packet-id together with --expected-type, is required.",
            file=sys.stderr,
        )
        return 2

    if dossier_id:
        return _admit_ratified_set(dossier_id)

    try:
        admitted = require_admitted_packet(
            args.packet_id,
            expected_type=args.expected_type,
            org_id=args.org_id,
            repo_connection_id=args.repo_connection_id,
        )
    except PacketAdmissionError as err:
        print(format_refusal(err), file=sys.stderr)
        return 1

    if admitted.declared_absent:
        print(
            f"admitted: packet {args.packet_id} is a human-declared 'absent' "
            f"{args.expected_type} — proceed; this feature reads yellow (ADR 0099 §4)."
        )
    else:
        print(
            f"admitted: signed {args.expected_type} packet {args.packet_id} "
            f"(version {admitted.packet.get('version')})."
        )
    return 0


# unit D13, ADR 0103 §4 / VD8 / spec Review Note 4: `test_plan`'s consumer is the QA
# **merge gate** (`feature_build_merge_gate`), not an agent that runs at invocation. The
# build is what *produces* the plan, so demanding it in the Step-0 whole-set loop is
# circular — it is admitted separately, immediately before `feature_build_pr` opens, by
# `cmd_build` calling `_admit_ratified_set(..., only_types=("test_plan",))`.
_MERGE_GATE_ONLY_TYPES = ("test_plan",)


def _load_required_set(dossier_id: str):
    """`(doc, refusal_text)` — exactly one is non-``None``. The one path that reads
    `GET /api/dossiers/{id}/required-packets`, shared by `_admit_ratified_set` and
    `cmd_build`'s merge gate so the ratified set is fetched through a single door and
    the same fail-closed diagnostic (ADR 0101 §2, VD3 — no offline override) covers
    both."""
    from agent_core.hosted_client import HostedClientError, get_dossier_required_packets
    from agent_core.packet_admission import (
        PacketAdmissionError,
        REFUSAL_UNREACHABLE,
        format_refusal,
    )

    api_url = os.environ.get("AGENT_PLATFORM_API_URL")
    pat = os.environ.get("AGENT_PLATFORM_PAT")
    if not (api_url and pat):
        return None, format_refusal(
            PacketAdmissionError(
                reason=REFUSAL_UNREACHABLE,
                expected_type="feature_intent",
                detail=(
                    "AGENT_PLATFORM_API_URL / AGENT_PLATFORM_PAT are not set, so the "
                    f"ratified set for dossier {dossier_id} cannot be read. There is "
                    "no offline override (ADR 0101 §2)."
                ),
                subject_id=dossier_id,
            )
        )
    try:
        return get_dossier_required_packets(dossier_id, api_url=api_url, pat=pat), None
    except HostedClientError as exc:
        return None, (
            f"REFUSED: could not read the ratified required set for dossier "
            f"{dossier_id!r} from the hosted app: {exc}. The admission check fails "
            f"closed (ADR 0101 §2) — nothing was admitted."
        )


def _admit_ratified_set(dossier_id: str, *, only_types=None, doc=None) -> int:
    """`agent-cli admit-packet --dossier-id <id>` — admit a dossier's **whole ratified
    required set in one call** (unit D13, ADR 0103 §1, VD1).

    Fetches the ratified set from `GET /api/dossiers/{id}/required-packets`, then for
    each owed type calls the **one** `require_admitted_packet` — never a second copy of
    the validation (spec Review Note 6). This is a loop *around* it in the runtime, not
    a loop in `SKILL.md` prose (VD2): a skill runs exactly one Step 0 command however
    many personas were ratified.

    `test_plan` is **never** admitted in the default whole-set loop — it is the QA merge
    gate's input, admitted at PR-gate-open by `cmd_build` (`only_types=("test_plan",)`),
    not here where the build has not run (VD8, Review Note 4). `only_types`, when given,
    restricts the loop to exactly those types (the merge-gate call).

    Fails closed identically to the single-type door:

    - **no ratified set** (level 1 not approved) ⇒ refuse, exit 1 — nobody has decided
      what this feature requires;
    - **empty ratified set** ⇒ admit nothing, exit 0 (ADR 0100 §3's dependency-bump path);
    - **first failing type** ⇒ `format_refusal`'s unmodified four-part diagnostic for
      **that** type, exit 1, no further types considered;
    - **a required type with no packet** ⇒ the `missing` refusal, not a skip;
    - **all admitted** ⇒ exit 0, one line per type, noting any human-declared `absent`
      (that feature reads yellow — never a refusal).
    """
    from agent_core.packet_admission import (
        PacketAdmissionError,
        format_refusal,
        require_admitted_packet,
    )

    api_url = os.environ.get("AGENT_PLATFORM_API_URL")
    pat = os.environ.get("AGENT_PLATFORM_PAT")
    if doc is None:
        doc, refusal = _load_required_set(dossier_id)
        if refusal is not None:
            print(refusal, file=sys.stderr)
            return 1

    state = doc.get("required_set_state")
    if state == "no_ratified_set":
        print(
            f"REFUSED: dossier {dossier_id} has no ratified required set — its level-1 "
            f"decision gate ('level_1_decision') has not been approved, so nobody has "
            f"decided which personas must sign for this feature. Approve level 1 first, "
            f"then re-run.",
            file=sys.stderr,
        )
        return 1

    all_entries = doc.get("entries") or []
    if state == "empty_ratified_set" or not all_entries:
        print(
            f"admitted: dossier {dossier_id} ratified an empty required set — no packets "
            f"to admit; proceed (ADR 0100 §3, the dependency-bump path)."
        )
        return 0

    if only_types is not None:
        entries = [e for e in all_entries if e["type"] in only_types]
    else:
        entries = [e for e in all_entries if e["type"] not in _MERGE_GATE_ONLY_TYPES]
    if not entries:
        # only_types given but that persona was not ratified (e.g. the merge gate on a
        # dossier without qa_test_owner) — nothing to admit at this checkpoint.
        print(
            f"admitted: dossier {dossier_id}'s ratified set owes nothing at this "
            f"checkpoint; proceed."
        )
        return 0

    for entry in entries:  # PACKET_TYPES declaration order — a stable loop order
        ptype = entry["type"]
        packet = entry.get("packet")
        # The one validation function — fed the packet the route already returned,
        # through its existing injectable-source seam, so there is no second HTTP fetch
        # and, crucially, no second copy of any check (Review Note 6). A `None` packet
        # flows straight into its own `missing` refusal branch — not skipped, not
        # re-implemented here.
        packet_ref = packet["id"] if packet else f"(no {ptype} packet on dossier {dossier_id})"
        try:
            admitted = require_admitted_packet(
                packet_ref,
                expected_type=ptype,
                _get_packet=lambda _pid, _p=packet, **_kw: _p,
            )
        except PacketAdmissionError as err:
            err.subject_id = err.subject_id or dossier_id
            print(format_refusal(err, api_url=api_url, pat=pat), file=sys.stderr)
            return 1

        if admitted.declared_absent:
            print(
                f"admitted: {ptype} is a human-declared 'absent' — proceed; this feature "
                f"reads yellow (ADR 0099 §4)."
            )
        else:
            print(
                f"admitted: signed {ptype} packet {packet['id']} "
                f"(version {packet.get('version')})."
            )

    print(
        f"admitted: all {len(entries)} packet(s) in dossier {dossier_id}'s ratified "
        f"required set."
    )
    return 0
