"""agent-cli context / plan-context / apply-patch — the deterministic no-LLM steps the claude_plugin skills call."""
import argparse
import json
import os
import sys
from pathlib import Path
from typing import Optional

from agent_core.context.context_bus import ContextBus
from agent_core.agents.product_understanding import ProductUnderstandingAgent
from agent_core.agents.incident_learning import IncidentLearningAgent
from agent_core.agents.code_correction import apply_and_propose_patch
from agent_core.git_context import format_no_diff_help, resolve_impact_diff
from agent_core.cli_config import truncate_diff

from agent_core.cli._common import *  # noqa: F401,F403 - shared helpers (ADR 0088)
from agent_core.hosted_client import resolve_api_url


def _materialize_repo_profile(repo_root: Path, repo_profile_text: str) -> None:
    """ADR 0096 materialization into a developer's own checkout (unit R19, spec
    phase-d/30 `tasks/06`) — the same collision-resolved hidden folder onboarding
    writes into a throwaway clone (`resolve_repo_profile_dir`), but here the tree is
    the developer's real working copy, so it must never show up as a change: the
    folder is appended to `.git/info/exclude` (a local-only ignore, never committed to
    the repo's own `.gitignore`) rather than left for the developer to notice in
    `git status`."""
    from agent_core.agents.onboarding import (
        SDLC_AGENT_SENTINEL,
        SDLC_AGENT_SENTINEL_TEXT,
        resolve_repo_profile_dir,
    )

    profile_dir = resolve_repo_profile_dir(repo_root)
    profile_dir.mkdir(parents=True, exist_ok=True)
    (profile_dir / SDLC_AGENT_SENTINEL).write_text(SDLC_AGENT_SENTINEL_TEXT, encoding="utf-8")
    (profile_dir / "AGENTS.md").write_text(repo_profile_text, encoding="utf-8")

    exclude_path = repo_root / ".git" / "info" / "exclude"
    if exclude_path.parent.is_dir():
        entry = profile_dir.name + "/"
        existing = exclude_path.read_text(encoding="utf-8") if exclude_path.is_file() else ""
        if entry not in existing.splitlines():
            with exclude_path.open("a", encoding="utf-8") as f:
                if existing and not existing.endswith("\n"):
                    f.write("\n")
                f.write(entry + "\n")


def _fetch_runtime_context(args: argparse.Namespace, repo_root: Path) -> Optional[dict]:
    """`GET /api/runtime/context` (unit R19, ADR 0152 §1) when a `--repo-connection-id`
    and a PAT are both present — `None` (no error) otherwise, so `context`/
    `plan-context` behave exactly as before when either is absent. Materializes the
    returned repo profile into the caller's checkout on success."""
    repo_connection_id = getattr(args, "repo_connection_id", None)
    if not repo_connection_id:
        return None
    pat = os.environ.get("AGENT_PLATFORM_PAT")
    if not pat:
        return None

    from agent_core.hosted_client import HostedClientError, get_runtime_context

    try:
        bundle = get_runtime_context(
            repo_connection_id,
            getattr(args, "dossier_id", None),
            api_url=resolve_api_url(),
            pat=pat,
        )
    except HostedClientError as exc:
        print(f"Error: could not read runtime context: {exc}", file=sys.stderr)
        return None

    repo_profile_text = (bundle.get("repo") or {}).get("repo_profile") or ""
    if repo_profile_text:
        _materialize_repo_profile(repo_root, repo_profile_text)
    return bundle


def _run_inputs_output(runtime_context: Optional[dict], code_files=()) -> dict:
    """Spec phase-b/87 (VD9): the bundle's run inputs, sliced by the one loader render — the
    same slicer and caps the hosted planning runs use, so Claude Code reads the same repo
    docs the Design panel counted. Empty with no bundle, so old output is unchanged."""
    if runtime_context is None:
        return {}
    from agent_core.cli.run_inputs import render_run_inputs

    slots, manifest = render_run_inputs(runtime_context, phase="plan-context", source="api", code_files=code_files)
    return {
        "repo_docs": slots.get("REPO_DOCS", ""),
        "repo_docs_pages": slots.get("REPO_DOCS_PAGES", []),
        "feature_brief": slots.get("FEATURE_BRIEF", ""),
        "intake_answers": slots.get("CLARIFYING_ANSWERS", ""),
        "dossier_learnings": slots.get("DOSSIER_LEARNINGS", ""),
        "session_digests": slots.get("SESSION_DIGESTS", ""),
        # ADR 0248 §4: the hosted Design run's other inputs, and the text past each cap —
        # whole, for the Claude Code session to read itself (no reading pass here).
        "build_commands": slots.get("BUILD_COMMANDS", ""),
        "gate_conditions": slots.get("GATE_CONDITIONS", ""),
        "not_in_slots": slots.get("OVERFLOW", []),
        "context_version": manifest["context_version"],
        "context_manifest": manifest,
    }


def cmd_context(args: argparse.Namespace) -> int:
    """Deterministic context gathering (diff + Product Understanding + Incident Learning) —
    no LLM call. Used by the claude_plugin change-impact/code-correction skills so the
    calling Claude Code session can do the actual Change Impact / Code Correction reasoning
    natively (this same conversation, no nested `claude` CLI subprocess) instead of shelling
    out to `agent-cli impact`, which spawns its own single-shot LLM call.
    """
    repo_root = Path(args.repo_path).resolve()
    runtime_context = _fetch_runtime_context(args, repo_root)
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
        "product_sections": (runtime_context or {}).get("product", {}).get("sections", []),
        "blocks": (runtime_context or {}).get("blocks", []),
        **_run_inputs_output(runtime_context),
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
    runtime_context = _fetch_runtime_context(args, repo_root)
    context = ContextBus(modified_files=args.files or [], metadata={"repo_root": str(repo_root)})
    ProductUnderstandingAgent().execute(context)
    # G1.1 (ADR 0122 §5): the native half of the same fix. `cmd_context` has always emitted
    # `past_incidents`; this path did not, so the planning skill's rules — rendered from the
    # one authored source (ADR 0106) — would have named a section the native caller never
    # received. Deterministic, no client. `--files` may be empty, in which case Incident
    # Learning correlates against PU's `related_files` alone.
    IncidentLearningAgent().execute(context)

    from agent_core.agents.onboarding import resolve_repo_profile_dir

    rules_file = resolve_repo_profile_dir(repo_root) / "AGENTS.md"
    product_rules_full = rules_file.read_text(encoding="utf-8") if rules_file.is_file() else ""

    output = {
        "product_understanding": context.product_understanding.model_dump() if context.product_understanding else None,
        "product_rules_full": product_rules_full,
        "past_incidents": [record.model_dump() for record in context.past_incidents],
        "incident_blind_spots": context.metadata.get("incident_blind_spots", []),
        "product_sections": (runtime_context or {}).get("product", {}).get("sections", []),
        "blocks": (runtime_context or {}).get("blocks", []),
        **_run_inputs_output(runtime_context, args.files or ()),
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
    apply_and_propose_patch() that feature-build and the code-correction skill use. --draft/--pr-title/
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
        default_branch_base=getattr(args, "default_branch_base", False),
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
    return _write_work_file(args, admitted.packet)


_WORK_FILE_MODE_A_HEADING = "## Mode A results"


def _nested(markdown: str) -> str:
    """Push an embedded document's headings two levels down (outside code fences), so the
    work file's four `## ` headings stay the only ones at that level."""
    lines, fenced = [], False
    for line in markdown.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif not fenced and line.startswith("#"):
            line = "##" + line
        lines.append(line)
    return "\n".join(lines)


def _evidence_lines(payload: dict) -> str:
    """VD5/VD6: the evidence page as work-file lines, or why there are no claims to check."""
    evidence = payload.get("evidence")
    if not isinstance(evidence, dict):
        return "No claims to check for this request — its design has no evidence page."
    status = evidence.get("status")
    items = [i for i in evidence.get("items") or [] if isinstance(i, dict)]
    # ADR 0259: the batches not read, so Mode A says which parts it could not check
    failed = [f for f in evidence.get("failed_batches") or [] if isinstance(f, dict)]
    numbers = ", ".join(str(f.get("batch")) for f in failed)
    reasons = "; ".join(dict.fromkeys(str(f.get("error") or "no reason given") for f in failed))
    sources = ", ".join(dict.fromkeys(str(s) for f in failed for s in f.get("sources") or []))
    not_read = f"batch{'es' if len(failed) > 1 else ''} {numbers} could not be read ({reasons}): {sources}"
    if status == "failed":
        line = f"No claims to check for this request — the evidence page could not be written: {evidence.get('error') or 'no reason given'}."
        return line + (f"\nNot checked — {not_read}." if failed else "")
    if status == "partial" and not items:
        return (f"No claims to check for this request — {not_read}, and the parts that were read "
                "touch no brain or repo-docs statement.")
    if status == "empty" or not items:
        return "No claims to check for this request — no brain or repo-docs statement is touched by this design."
    def where(i: dict) -> str:
        also = [f"{w.get('source')} {w.get('ref')}" for w in i.get("also_in") or [] if isinstance(w, dict)]
        return f"{i.get('source')} {i.get('ref')}" + (f" (also in {', '.join(also)})" if also else "")

    return "\n".join(
        f"- **{i.get('id')}** — \"{i.get('quote')}\" — {where(i)} — "
        f"{i.get('check') or 'not checked against code'} — {i.get('why') or ''}".rstrip(" —")
        for i in items
    ) + (f"\nNot checked — {not_read}." if status == "partial" else "")


def _write_work_file(args: argparse.Namespace, packet: dict) -> int:
    """spec phase-b/93 VD5: after a successful admission, write `.sdlc-agent/work/<packet_id>.md`
    in the current directory — the spec, the evidence page, the task file, and an empty
    Mode A results heading the skill fills. An existing file is kept as is, so Mode A
    results survive a stop (Review Note 5). Admission itself is already done and unchanged.
    Only a `feature_spec` admission writes it (the feature-build skill's); a failed write is a
    warning, never a failed admission (VD5 note 2026-10-04)."""
    if args.expected_type != "feature_spec":
        return 0
    path = Path(".sdlc-agent") / "work" / f"{args.packet_id}.md"
    if path.exists():
        print(f"work file kept: {path}")
    else:
        task_file = "Not fetched — pass --approval-id to include it."
        if getattr(args, "approval_id", None):
            from agent_core.hosted_client import HostedClientError, get_approval

            try:
                approval = get_approval(
                    args.approval_id, api_url=resolve_api_url(), pat=os.environ.get("AGENT_PLATFORM_PAT") or ""
                )
                data = json.loads(approval.get("patch_data") or "{}")
            except (HostedClientError, TypeError, ValueError) as exc:
                print(f"admitted, but the work file was not written: approval {args.approval_id}: {exc}", file=sys.stderr)
                return 1
            if data.get("feature_spec_packet_id") != args.packet_id:
                print(
                    f"admitted, but the work file was not written: approval {args.approval_id} "
                    f"is not the approval of packet {args.packet_id}.",
                    file=sys.stderr,
                )
                return 1
            task_file = data.get("task_file_content") or "The approval carries no task file."
        payload = packet.get("payload_json") if isinstance(packet.get("payload_json"), dict) else {}
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                f"# Work file — packet {args.packet_id}\n\n"
                f"## Spec plan\n\n{_nested(payload.get('spec_markdown') or 'The packet carries no spec.')}\n\n"
                f"## Evidence page\n\n{_evidence_lines(payload)}\n\n"
                f"## Task file\n\n{_nested(task_file)}\n\n"
                f"{_WORK_FILE_MODE_A_HEADING}\n\n",
                encoding="utf-8",
            )
        except OSError as exc:
            print(f"admitted, but the work file was not written: {exc}", file=sys.stderr)
            return 0
        print(f"work file written: {path}")
    if getattr(args, "print", False):
        print(path.resolve())
    return 0


# unit D13 VD8 / spec Review Note 4: `test_plan` is not a Step-0 input — it is drafted from
# the build's PR and signed by QA at Verification's `test_coverage` gate, so demanding it
# before the build is circular. ADR 0230 §7: the merge-gate admission that once read it
# (ADR 0103 §4) is gone; Verification carries QA's guarantee. (The registry's
# `feature_build_merge_gate` consumer label is frozen packet data, ADR 0099.)
_MERGE_GATE_ONLY_TYPES = ("test_plan",)


def _load_required_set(dossier_id: str):
    """`(doc, refusal_text)` — exactly one is non-``None``. The one path that reads
    `GET /api/dossiers/{id}/required-packets`, shared by `_admit_ratified_set` and
    `cmd_build` so the ratified set is fetched through a single door and
    the same fail-closed diagnostic (ADR 0101 §2, VD3 — no offline override) covers
    both."""
    from agent_core.hosted_client import HostedClientError, get_dossier_required_packets
    from agent_core.packet_admission import (
        PacketAdmissionError,
        REFUSAL_UNREACHABLE,
        format_refusal,
    )

    api_url = resolve_api_url()
    pat = os.environ.get("AGENT_PLATFORM_PAT")
    if not pat:
        return None, format_refusal(
            PacketAdmissionError(
                reason=REFUSAL_UNREACHABLE,
                expected_type="feature_intent",
                detail=(
                    "AGENT_PLATFORM_PAT is not set, so the "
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


def _admit_ratified_set(dossier_id: str, *, doc=None) -> int:
    """`agent-cli admit-packet --dossier-id <id>` — admit a dossier's **whole ratified
    required set in one call** (unit D13, ADR 0103 §1, VD1).

    Fetches the ratified set from `GET /api/dossiers/{id}/required-packets`, then for
    each owed type calls the **one** `require_admitted_packet` — never a second copy of
    the validation (spec Review Note 6). This is a loop *around* it in the runtime, not
    a loop in `SKILL.md` prose (VD2): a skill runs exactly one Step 0 command however
    many personas were ratified.

    `test_plan` is **never** admitted here — the build has not run yet (VD8, Review Note
    4); QA signs it at Verification (ADR 0230 §7).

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

    api_url = resolve_api_url()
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
    if state == "ratified" and not all_entries:
        # ADR 0225: every ratified persona contributes through a sign-off step, not a packet.
        print(
            f"admitted: dossier {dossier_id}'s ratified personas owe no packets — their "
            f"contribution is a sign-off step (ADR 0225); proceed."
        )
        return 0
    if state == "empty_ratified_set" or not all_entries:
        print(
            f"admitted: dossier {dossier_id} ratified an empty required set — no packets "
            f"to admit; proceed (ADR 0100 §3, the dependency-bump path)."
        )
        return 0

    entries = [e for e in all_entries if e["type"] not in _MERGE_GATE_ONLY_TYPES]
    if not entries:
        # every owed type is one that is not a Step-0 input — nothing to admit here.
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


def cmd_submit_plan(args: argparse.Namespace) -> int:
    """Submit a plan drafted **natively** — this conversation's own reasoning, not the
    `agent-cli plan` subprocess — to the hosted app (unit R19, ADR 0152 §3, spec
    phase-d/30 `tasks/07`). Used by the `feature-planning` skill's Output step: the
    in-chat confirmation of the drafted Spec Plan / Task File stops being the approval
    (ADR 0107 §3) — this call is what actually creates the `feature_spec` packet and the
    `feature_spec_build` gate the Tech Lead marks ready in the app.

    Requires `AGENT_PLATFORM_PAT` — there is no local-database fallback for this path
    (unlike `agent-cli plan`'s DB-direct branch): a plan drafted in chat has never
    written anywhere but this call, so without a PAT the result cannot reach the app at
    all (ADR 0152 consequences)."""
    pat = os.environ.get("AGENT_PLATFORM_PAT")
    if not pat:
        print(
            "Error: AGENT_PLATFORM_PAT is not set — a plan drafted in Claude Code can "
            "only reach the app over a PAT (Settings screen); there is no local fallback.",
            file=sys.stderr,
        )
        return 1

    if not args.dossier_id:
        # A natively drafted plan has no run record of its own to be the subject, so the
        # dossier is the only subject this path can name. Say so here rather than letting
        # the route refuse a subject-less body.
        print(
            "Error: --dossier-id is required — a plan drafted in Claude Code is submitted "
            "against the Feature Dossier whose ratified set Step 0 admitted, and that "
            "dossier is the only subject this path can name.",
            file=sys.stderr,
        )
        return 1

    from agent_core.hosted_client import HostedClientError, post_plan_submission
    from agent_core.agents.feature_planning import parse_criteria_and_risks

    # unit U46 (spec phase-b/89 VD1, D6): the spec's own `## Acceptance Criteria` list, `[]`
    # without it, and its `## Risks` (each may name its criterion) — the hosted reply's parser.
    spec_text = Path(args.spec_file).read_text(encoding="utf-8")
    criteria, risks = parse_criteria_and_risks(spec_text)
    feature_spec = {"summary": args.summary, "spec_markdown": spec_text, "acceptance_criteria": criteria}
    if risks:
        feature_spec["risks"] = risks
    body = {
        "submission_key": args.submission_key,
        "feature_spec": feature_spec,
        "task_file": Path(args.task_file).read_text(encoding="utf-8"),
    }
    if args.dossier_id:
        body["dossier_id"] = args.dossier_id
    if args.repo_connection_id:
        body["repo_connection_id"] = args.repo_connection_id
    if args.supersedes_packet_id:
        body["supersedes_packet_id"] = args.supersedes_packet_id

    try:
        result = post_plan_submission(body, api_url=resolve_api_url(), pat=pat)
    except HostedClientError as exc:
        print(f"Error: could not submit the plan to the hosted app: {exc}", file=sys.stderr)
        print(f"The drafted task file is kept at {args.task_file}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    return 0


def cmd_ready_work(args: argparse.Namespace) -> int:
    """`GET /api/runtime/ready-work` (unit R19, ADR 0152 §5, spec phase-d/30 `tasks/07`)
    — the work ready for the calling person, printed as JSON. Called by `feature-build`
    at the start of a session to pick up a signed plan, and by `feature-planning` to
    check for a sent-back plan to revise."""
    pat = os.environ.get("AGENT_PLATFORM_PAT")
    if not pat:
        print("Error: AGENT_PLATFORM_PAT is not set.", file=sys.stderr)
        return 1

    from agent_core.hosted_client import HostedClientError, get_ready_work

    try:
        result = get_ready_work(api_url=resolve_api_url(), pat=pat)
    except HostedClientError as exc:
        print(f"Error: could not read ready work: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    return 0


def _read_questions_file(path: str, personas, kind_owners) -> Optional[list]:
    """spec phase-b/98 VD1: the questions of `--questions-file`, sent as read. Each question is
    checked for persona and kind as `--question` is; each option needs `text`, a string `flow` /
    `users` / `trade_off` when given, and at most one `recommended`. A refusal prints the
    question it names and returns None (exit 1)."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        print(f"Error: could not read --questions-file {path!r}: {exc}", file=sys.stderr)
        return None
    questions = data.get("questions") if isinstance(data, dict) else None
    if not isinstance(questions, list) or not questions:
        print('Error: --questions-file must hold {"questions": [ ... ]} with at least one question', file=sys.stderr)
        return None
    for q in questions:
        text = q.get("question") if isinstance(q, dict) else None
        if not isinstance(text, str) or not text.strip():
            print(f"Error: a question in --questions-file has no question text: {q!r}", file=sys.stderr)
            return None
        persona, kind = q.get("persona"), q.get("kind")
        if not isinstance(persona, str) or not isinstance(kind, str) or persona not in personas or kind not in kind_owners:
            print(f"Error: unknown persona or kind on question {text!r}", file=sys.stderr)
            return None
        options = q.get("options", [])
        if not isinstance(options, list):
            print(f"Error: options must be a list on question {text!r}", file=sys.stderr)
            return None
        for o in options:
            if not isinstance(o, dict) or not isinstance(o.get("text"), str) or not o["text"].strip():
                print(f"Error: an option without text on question {text!r}", file=sys.stderr)
                return None
            for key in ("flow", "users", "trade_off"):
                if key in o and not isinstance(o[key], str):
                    print(f"Error: option {o['text']!r} has a non-string {key!r} on question {text!r}", file=sys.stderr)
                    return None
        if sum(1 for o in options if o.get("recommended") is True) > 1:
            print(f"Error: more than one recommended option on question {text!r}", file=sys.stderr)
            return None
    return questions


def cmd_ask(args: argparse.Namespace) -> int:
    """`POST /api/runtime/questions` (unit U19, ADR 0204 §3, VD8) — a Claude Code session
    asks questions mid-build. Each `--question` is `"[persona|kind] text"`; persona and
    kind are checked against the same vocabulary the planning parser uses. `--questions-file`
    (spec phase-b/98 VD1) sends questions with options instead. Every question
    blocks (ADR 0218 §6); the answer arrives through `ready-work`'s `answered_questions`."""
    import re

    from agent_monitoring.personas import GATE_QUESTION_PERSONAS, QUESTION_KIND_OWNERS

    pat = os.environ.get("AGENT_PLATFORM_PAT")
    if not pat:
        print("Error: AGENT_PLATFORM_PAT is not set.", file=sys.stderr)
        return 1

    if getattr(args, "questions_file", None):
        questions = _read_questions_file(args.questions_file, GATE_QUESTION_PERSONAS, QUESTION_KIND_OWNERS)
        if questions is None:
            return 1
    else:
        questions = []
    for raw in args.question or []:
        match = re.match(r"^\s*\[([^\]|]+)\|([^\]]+)\]\s*(.+)$", raw, re.DOTALL)
        if not match:
            print(f"Error: --question must read \"[persona|kind] text\", got: {raw!r}", file=sys.stderr)
            return 1
        persona, kind, text = match.group(1).strip().lower(), match.group(2).strip().lower(), match.group(3).strip()
        if persona not in GATE_QUESTION_PERSONAS or kind not in QUESTION_KIND_OWNERS:
            print(f"Error: unknown persona or kind in {raw!r}", file=sys.stderr)
            return 1
        questions.append({"question": text, "persona": persona, "kind": kind})

    from agent_core.hosted_client import HostedClientError, post_questions

    body = {"dossier_id": args.dossier_id, "stage": args.stage, "questions": questions}
    try:
        result = post_questions(body, api_url=resolve_api_url(), pat=pat)
    except HostedClientError as exc:
        print(f"Error: could not ask: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    return 0
