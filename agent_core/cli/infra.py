"""agent-cli infra-audit / infra-propose / infra-verify (Track C units R6, R7)."""
import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Optional, Tuple

from agent_core.context.context_bus import ContextBus
from agent_core.agents.infra_audit import InfraDigestAgent
from agent_core.agents.infrastructure import InfrastructureAgent
from agent_core.infra_audit import (
    discover_bicep_files,
    run_live_drift_check,
    run_live_inventory,
    run_template_parsing,
)
from agent_core.models.tenant import (
    AzureEnvironment,
    TenantEnvironment,
)
from agent_core.cli_config import build_llm_client, config_has_credentials, load_config
from agent_core.hosted_client import resolve_api_url
from agent_monitoring import db as monitoring_db
from agent_monitoring.instrumentation import finish_run_record, start_run_record
from agent_monitoring.packet_types import get_packet_type_spec

from agent_core.cli._common import *  # noqa: F401,F403 - shared helpers (ADR 0088)
from agent_core.cli.reporting import _post_or_spool_baseline

# unit A7 (ADR 0114 §2, VD2): a small deterministic extraction, not a summarizer — the
# `## Summary` section body Infrastructure's narration already produces, bounded by the
# next `##` heading. No LLM call, no prompt change.
_NARRATION_SUMMARY_RE = re.compile(r"##\s*Summary\s*\n(.*?)(?=\n##\s|\Z)", re.DOTALL)


def _extract_narration_summary(narrative: Optional[str]) -> str:
    """The `## Summary` body of an Infrastructure narration, stripped — never the whole
    report. Returns "" for no narration (fail-open: no credentials, or a failed call) and
    for a narration with no recognisable `## Summary` heading; both mean no key at all on
    the payload (VD7 — task 04 renders the absence)."""
    if not narrative:
        return ""
    match = _NARRATION_SUMMARY_RE.search(narrative)
    return match.group(1).strip() if match else ""


def _narrate_inventory(repo_root: Path, findings: dict, question: Optional[str]):
    """`InfrastructureAgent`'s narration over one cloud's inventory `findings` —
    `(context, narrative)`, narrative `None` when no LLM is configured or the pass fails
    (degrade, don't lose — same pattern as cmd_audit). Shared by the CLI inventory path and
    the hosted §07 run (unit R20)."""
    context = ContextBus(
        infra_inventory=findings["inventory"],
        infra_drift=findings.get("drift"),
        infra_question=question,
        metadata={"repo_root": str(repo_root), "cloud": findings["cloud"]},
    )
    config = load_config(repo_root, agent="infrastructure")
    narrative = None
    if config_has_credentials(config):
        try:
            InfrastructureAgent(build_llm_client(config)).execute(context)
            narrative = context.audit_narrative
        except Exception as exc:
            logger.warning(f"LLM narration failed; persisting inventory-only report: {exc}")
    else:
        logger.warning("LLM API key not found; persisting inventory-only report (no narration).")
    return context, narrative


def _cmd_infra_audit_inventory(args: argparse.Namespace, repo_root: Path, kind: str) -> int:
    """`agent-cli infra-audit --cloud <c> [--question <t>] [--live]` (spec phase-b/21 unit
    R6): a read-only live inventory of the cloud, plus an `InfrastructureAgent` narration
    that answers `--question` grounded only in the structured read. Read-only — the platform
    issues one `list` call and nothing that can mutate a resource. The digest lands in
    Activity via `create_audit_report(kind="infra")` (VD5), not the Inbox."""
    cloud = args.cloud or "azure"
    tenant_env = _tenant_env_for_cloud(cloud, args)

    # Unit D12 tasks/02 (ADR 0102 §2): a recycle re-runs Infrastructure's read with the
    # SRE reviewer's reason folded into the narration question — the reason must reach
    # the agent's actual input. `infra_recycle_argv` is always stashed onto the
    # `deployment_view` packet this run produces, recycle or not, so a future recycle has
    # something to replay.
    recycle_of = getattr(args, "recycle_of", None)
    recycle_reason = getattr(args, "recycle_reason", None)
    infra_recycle_argv = ["--repo-path", str(repo_root), "--cloud", cloud]
    if args.live:
        infra_recycle_argv.append("--live")
    if args.question:
        infra_recycle_argv += ["--question", args.question]
    if getattr(args, "repo_connection_id", None):
        infra_recycle_argv += ["--repo-connection-id", args.repo_connection_id]
    effective_question = args.question
    if recycle_reason:
        effective_question = (
            (args.question + "\n\n") if args.question else ""
        ) + f"[Recycle] SRE reviewer's reason for regenerating this deployment view: {recycle_reason}"

    try:
        inventory_report = run_live_inventory(tenant_env)
    except (ValueError, ImportError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    inventory = [
        {"symbolic_name": r.symbolic_name, "resource_type": r.resource_type}
        for r in inventory_report.resources
    ]

    drift_payload = None
    if args.live and cloud == "azure" and discover_bicep_files(repo_root):
        drift_report = run_live_drift_check(repo_root, tenant_env)
        drift_payload = {
            "missing": [
                {"symbolic_name": d.symbolic_name, "resource_type": d.resource_type, "file": d.file}
                for d in drift_report.missing
            ],
            "undeclared": [
                {"symbolic_name": d.symbolic_name, "resource_type": d.resource_type}
                for d in drift_report.undeclared
            ],
        }

    findings = {"cloud": cloud, "inventory": inventory, "drift": drift_payload}
    context, narrative = _narrate_inventory(repo_root, findings, effective_question)

    if args.dry_run:
        print("=== DRY RUN — INFRA AUDIT (inventory) ===")
        print(f"Cloud: {cloud}   Fingerprint: {inventory_report.fingerprint}")
        print(f"Live resources ({len(inventory)}):")
        for r in inventory:
            print(f"  - {r['symbolic_name']} ({r['resource_type']})")
        if narrative:
            print("\n" + narrative)
        return 0

    run_record = start_run_record(
        tenant_id="local",
        repo=repo_root.name,
        pr_number=0,
        action="infra-audit",
        initiated_by=_resolve_initiated_by(args, repo_root),
    )
    try:
        conn = monitoring_db.get_connection()
        try:
            monitoring_db.create_audit_report(
                conn,
                kind=kind,
                findings_json=json.dumps(findings),
                fingerprint=inventory_report.fingerprint,
                run_id=run_record.run_id,
                narrative=narrative,
                repo_connection_id=getattr(args, "repo_connection_id", None),
            )
        finally:
            conn.close()
    except Exception as exc:
        finish_run_record(run_record.run_id, status="failed", context=context, error=str(exc))
        raise

    # unit D13 (ADR 0103 §6, VD11): Infrastructure PRODUCES the `deployment_view` from
    # this read-only read — `resources` (required) plus `drift` when a Bicep diff ran.
    # It gets no admission check of its own (it consumes nothing, proposes nothing); a
    # human with the `sre_ops` slot signs it through D10's existing sign route before
    # `agent-cli infra-propose` (the consumer) can admit it.
    deployment_view_payload = {"resources": inventory}
    if drift_payload is not None:
        deployment_view_payload["drift"] = drift_payload
    narration_summary = _extract_narration_summary(narrative)
    if narration_summary:
        deployment_view_payload["plain_summary"] = narration_summary
    # Unit D12 tasks/02: stashed regardless of path, so a future recycle has something
    # to replay.
    deployment_view_payload["_recycle_action"] = "infra-audit"
    deployment_view_payload["_recycle_argv"] = infra_recycle_argv
    conn = monitoring_db.get_connection()
    try:
        if recycle_of:
            deployment_view_packet = monitoring_db.supersede_packet(
                conn, run_record.tenant_id, recycle_of,
                payload_json=deployment_view_payload, producer="agent", produced_by="infrastructure",
            )
        else:
            deployment_view_packet = monitoring_db.create_packet(
                conn,
                run_record.tenant_id,
                type="deployment_view",
                producer="agent",
                produced_by="infrastructure",
                subject_type=get_packet_type_spec("deployment_view").subject_type,
                subject_id=f"cloud:{cloud}",
                payload_json=deployment_view_payload,
                repo_connection_ids=(
                    [args.repo_connection_id] if getattr(args, "repo_connection_id", None) else None
                ),
                status="draft",
            )
    finally:
        conn.close()

    if getattr(args, "report_baseline", False):
        _report_infra_audit_baseline(args, findings=findings, narrative=narrative)

    report_text = narrative or "(no narrative — LLM pass unavailable; inventory findings only)"
    print("\n=== INFRA AUDIT REPORT (inventory) ===\n")
    print(report_text)
    print(f"\nLive resources ({len(inventory)}) on {cloud}")
    print(
        f"\ndeployment_view packet {deployment_view_packet['id']} recorded (draft) — a human "
        "with the sre_ops slot must sign it (POST /api/packets/{id}/sign) before "
        "'agent-cli infra-propose --packet-id ...' can admit it."
    )
    finish_run_record(run_record.run_id, status="succeeded", context=context, report=report_text)
    return 0


def _report_infra_audit_baseline(args: argparse.Namespace, *, findings: dict, narrative: Optional[str]) -> None:
    """`agent-cli infra-audit --report-baseline` (unit D4, VD1/VD2/VD7): post the existing
    §07 narrative to `report-baseline` directly — no second LLM pass, no `BaselineDeriver`
    prompt. `input_digest` is computed by hand from `findings` (never `narrative`, which
    differs in wording every run) so an unchanged cloud doesn't churn §07's version. A
    failed/absent LLM pass (`narrative` falsy) no-ops with a warning rather than posting an
    empty section."""
    if not narrative:
        logger.warning(
            "--report-baseline: no narrative produced (no LLM credentials configured, or "
            "narration failed) — skipping the §07 post"
        )
        return
    repo_connection_id = getattr(args, "repo_connection_id", None)
    if not repo_connection_id:
        print(
            "--report-baseline: --repo-connection-id is required to post section 07",
            file=sys.stderr,
        )
        return

    import hashlib

    from agent_core.baseline_deriver import canonical_json

    input_digest = "sha256:" + hashlib.sha256(canonical_json(findings).encode("utf-8")).hexdigest()
    body = {
        "repo_connection_id": repo_connection_id,
        "arc42_section": "07",
        "text": narrative,
        "produced_by": "track-c:infrastructure",
        "input_digest": input_digest,
    }
    result = _post_or_spool_baseline(
        body,
        api_url=resolve_api_url(),
        pat=os.environ.get("AGENT_PLATFORM_PAT"),
    )
    if result is not None:
        print(
            f"baseline section {result.get('arc42_section')} "
            f"v{result.get('version')} ({result.get('status')})"
        )


CLOUD_PROPOSAL_SPOOL_PATH = Path.home() / ".agent-platform" / "spool" / "cloud-proposals.jsonl"


def _cloud_proposal_creds() -> Tuple[Optional[str], Optional[str]]:
    return (
        resolve_api_url(),
        os.environ.get("AGENT_PLATFORM_PAT"),
    )


def cmd_infra_propose(args: argparse.Namespace) -> int:
    """`agent-cli infra-propose --cloud <c> --change "<intent>" --packet-id <id>
    [--repo-path .] [--open-pr] [--dry-run]` (spec phase-b/22 unit R7; **BREAKING**
    `--packet-id`, unit D13 / [ADR 0103](../../../docs/decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md)
    §6, spec phase-d/22 `tasks/05`).

    DevOps **consumes** the `deployment_view` Infrastructure produces (`agent-cli
    infra-audit --cloud ...`): `require_admitted_packet` is called first, before any
    read or any proposal is built — missing / unsigned / wrong / unreachable ⇒ exit 1,
    the four-part diagnostic, **no HTTP POST, no `cloud_change` approval** (VD11). There
    is no override flag. Infrastructure itself gets no such check — it produces and
    proposes nothing.

    Reads the live inventory (read-only), asks `InfrastructureAgent.propose_change` for a
    `ChangeProposal` (VD1), checks whether the target resource is IaC-declared (VD3), and —
    unless `--dry-run` — posts it to the hosted API, which opens one `cloud_change`
    approval assigned to the org's SRE/Ops slot (ADR 0063). **The platform never runs a
    `commands[]` entry** (ADR 0057): it prints the Markdown block and stops."""
    from agent_core.cloud_ops.iac import find_declaring_template
    from agent_core.integrations.github_pr import open_draft_pr
    from agent_core.packet_admission import (
        PacketAdmissionError,
        REFUSAL_MISSING,
        format_refusal,
        require_admitted_packet,
    )

    packet_id = getattr(args, "packet_id", None)
    if not packet_id:
        print(
            format_refusal(
                PacketAdmissionError(
                    reason=REFUSAL_MISSING,
                    expected_type="deployment_view",
                    detail=(
                        "agent-cli infra-propose requires --packet-id naming a signed "
                        "'deployment_view' packet before it may post a cloud_change "
                        "proposal (unit D13, ADR 0103 §6, VD11). There is no override "
                        "flag."
                    ),
                )
            ),
            file=sys.stderr,
        )
        return 1
    try:
        require_admitted_packet(packet_id, expected_type="deployment_view")
    except PacketAdmissionError as err:
        print(format_refusal(err), file=sys.stderr)
        return 1

    repo_root = Path(args.repo_path).resolve()
    cloud = args.cloud
    intent = args.change

    inventory: list = []
    try:
        tenant_env = _tenant_env_for_cloud(cloud, args)
        inventory_report = run_live_inventory(tenant_env)
        inventory = [
            {"symbolic_name": r.symbolic_name, "resource_type": r.resource_type}
            for r in inventory_report.resources
        ]
    except (ValueError, ImportError) as exc:
        logger.warning("No live inventory (%s); proposing from the intent alone.", exc)

    template = find_declaring_template(repo_root, intent)
    context = ContextBus(
        infra_inventory=inventory,
        infra_change_intent=intent,
        infra_iac_declared=template is not None,
        metadata={"repo_root": str(repo_root), "cloud": cloud},
    )

    config = load_config(repo_root, agent="infrastructure_propose")
    try:
        proposal = InfrastructureAgent(build_llm_client(config)).propose_change(context)
    except Exception as exc:
        print(f"Error: could not produce a proposal: {exc}", file=sys.stderr)
        return 1

    # VD3: IaC-declared → iac_patch + (with --open-pr) a draft PR; click-ops → commands only.
    pr_result = None
    if template is not None:
        import dataclasses

        rel = template.relative_to(repo_root)
        note = (
            f"# --- proposed edit to {rel} (unit R7, ADR 0061 §3) ---\n"
            f"# {proposal.summary}\n"
        )
        proposal = dataclasses.replace(proposal, iac_patch=proposal.iac_patch or note)
        if args.open_pr and not args.dry_run:
            pr_result = open_draft_pr(
                repo_root,
                file_edits={str(rel): template.read_text(encoding="utf-8") + "\n" + note},
                title=f"Track C proposal: {proposal.summary}",
                body=proposal.to_markdown(),
                branch_prefix="cloud-ops-infra",
            )

    print(proposal.to_markdown())

    if args.dry_run:
        print("\n(dry run — nothing posted, no PR opened)")
        return 0

    api_url, pat = _cloud_proposal_creds()
    body = {
        "repo": repo_root.name,
        "action": "infra-propose",
        "summary": proposal.summary,
        "proposal": proposal.to_dict(),
        "pr_url": (pr_result or {}).get("pr_url"),
    }
    if not pat:
        _append_spool(body, path=CLOUD_PROPOSAL_SPOOL_PATH)
        print("\n(AGENT_PLATFORM_PAT not set — proposal spooled; run infra-propose again once configured)")
        return 0
    from agent_core.hosted_client import HostedClientError, post_cloud_proposal

    try:
        proposal_id = post_cloud_proposal(body, api_url=api_url, pat=pat)
    except HostedClientError as exc:
        _append_spool(body, path=CLOUD_PROPOSAL_SPOOL_PATH)
        print(f"\n(hosted API unreachable: {exc} — proposal spooled)")
        return 0
    print(f"\nProposal {proposal_id} opened — assigned to the org's SRE/Ops approver.")
    print(f"Run the commands above in your terminal, then: agent-cli infra-verify --proposal {proposal_id}")
    return 0


def cmd_infra_verify(args: argparse.Namespace) -> int:
    """`agent-cli infra-verify --proposal <id>` (spec phase-b/22 tasks/02). Pulls the
    proposal from the hosted API, runs its **read-only** `expected_check` entries through
    the R6 adapters, and posts the `CheckResult` back onto the gate. Run this *after* a
    human has applied the `commands[]`. Never runs a `commands[]` entry."""
    from agent_core.cloud_ops.proposal import ChangeProposal
    from agent_core.cloud_ops.verify import run_expected_checks
    from agent_core.hosted_client import (
        HostedClientError,
        get_cloud_proposal,
        post_cloud_verification,
    )

    api_url, pat = _cloud_proposal_creds()
    if not pat:
        print("Error: AGENT_PLATFORM_PAT must be set.", file=sys.stderr)
        return 1
    try:
        approval = get_cloud_proposal(args.proposal, api_url=api_url, pat=pat)
    except HostedClientError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    payload = json.loads(approval.get("patch_data") or "{}")
    proposal = ChangeProposal.from_dict(payload.get("proposal") or {})
    result = run_expected_checks(proposal, tenant_env=None)
    print(result.to_markdown())
    try:
        post_cloud_verification(
            args.proposal, result.to_dict(), api_url=api_url, pat=pat
        )
    except HostedClientError as exc:
        print(f"\n(could not post verification to the gate: {exc})", file=sys.stderr)
        return 1
    return 0 if result.ok else 2


def _hosted_pipeline_reads(org_id: str, grants: list, repos: list, runtime_config: Optional[dict]) -> list:
    """The pipeline reads the hosted §07 run makes, each bound from stored org state only
    (Review Note 2): `(system, repo_connection_id, PipelineQueryContext, default_branch)`.
    GitHub Actions per GitHub repo connection (the App installation token resolves from
    `org_id` + slug inside the adapter, ADR 0153 §2); AWS CodePipeline when an active grant
    carries `pipeline_read`; Azure Pipelines when the org's runtime config names an ADO
    organization and project (its PAT resolves inside the adapter)."""
    from agent_core.git_credentials import repo_full_name_from_url
    from agent_core.integrations.pipeline_query import PipelineQueryContext

    reads = []
    for repo in repos:
        slug = repo_full_name_from_url(repo.get("remote_url"))
        if (repo.get("provider") or "github") == "github" and slug:
            reads.append(("github", repo["id"], PipelineQueryContext(org_id=org_id, repo_slug=slug),
                          repo.get("default_branch")))
    aws = next((g for g in grants if g["cloud"] == "aws" and "pipeline_read" in (g.get("feature_scopes") or "").split(",")), None)
    if aws is not None:
        reads.append(("aws", None, PipelineQueryContext(tenant_env=_tenant_env_from_grant(org_id, aws)), None))
    ado_org = (runtime_config or {}).get("ado_organization")
    ado_project = (runtime_config or {}).get("ado_project")
    if ado_org and ado_project:
        ado_url = ado_org if ado_org.startswith("http") else f"https://dev.azure.com/{ado_org}"
        reads.append(("azure", None, PipelineQueryContext(ado_org_url=ado_url, ado_project=ado_project), None))
    return reads


def _cmd_infra_audit_hosted(args: argparse.Namespace) -> int:
    """`agent-cli infra-audit --org-id <org> [--product-id <p>] --report-baseline` — the
    hosted §07 run behind the Product tab's **Read the cloud** button (unit R20, spec
    phase-b/47 tasks/01, ADR 0173 §2).

    Every binding comes from the org's stored state, never CLI args (Review Note 2): each
    active `org_cloud_grants` row carrying `infra_read` is read through the ADR 0079 seam
    (`_tenant_env_from_grant`), and the pipeline reads bind from the stored repo
    connections, the AWS grant and the org runtime config. Both reads are stored as
    `audit_reports` (`infra` per cloud, `pipeline` per system) under this org and one
    shared `run_id`, then ONE §07 is posted for the org's product (ADR 0092 — the
    `repo_connection_id` is provenance only) with `input_digest` over
    `section_07_source` — findings, never narrative (Review Note 3). A read that fails
    posts nothing: a partial §07 would read as the whole deployment. Read-only; nothing
    is triggered."""
    from agent_core.cli.pipeline import _narrate_pipelines, _read_pipeline_findings
    from agent_core.infra_audit import section_07_digest, section_07_source

    org_id = args.org_id
    conn = monitoring_db.get_connection()
    try:
        grants = [
            g for g in monitoring_db.list_org_cloud_grants(conn, org_id)
            if g.get("status") == "active"
        ]
        repos = sorted(monitoring_db.list_repo_connections(conn, org_id), key=lambda r: r["id"])
        runtime_config = monitoring_db.get_org_runtime_config(conn, org_id)
    finally:
        conn.close()
    if not repos:
        print("Error: the org has no repository connection — connect one before reading the cloud.",
              file=sys.stderr)
        return 1

    repo_root = Path.cwd()
    provenance = repos[0]["id"]
    run_record = start_run_record(
        tenant_id=org_id,
        repo=_repo_label(repos[0]),
        pr_number=0,
        action="infra-audit",
        initiated_by=getattr(args, "initiated_by", None),
    )
    infra_findings: list = []
    pipeline_reports: list = []
    narratives: list = []
    failures: list = []
    context = ContextBus()
    try:
        for grant in grants:
            if "infra_read" not in (grant.get("feature_scopes") or "").split(","):
                continue
            cloud = grant["cloud"]
            try:
                inventory_report = run_live_inventory(_tenant_env_from_grant(org_id, grant))
            except (ValueError, ImportError) as exc:
                failures.append(f"{cloud} inventory: {exc}")
                continue
            findings = {
                "cloud": cloud,
                "inventory": [
                    {"symbolic_name": r.symbolic_name, "resource_type": r.resource_type}
                    for r in inventory_report.resources
                ],
                "drift": None,
            }
            context, narrative = _narrate_inventory(repo_root, findings, None)
            _store_audit_report(org_id, "infra", findings, inventory_report.fingerprint,
                                run_record.run_id, narrative, provenance)
            infra_findings.append(findings)
            if narrative:
                narratives.append(f"## Cloud: {cloud}\n\n{narrative}")

        for system, repo_connection_id, ctx, default_branch in _hosted_pipeline_reads(
            org_id, grants, repos, runtime_config
        ):
            try:
                findings = _read_pipeline_findings(system, ctx, default_branch)
            except (ValueError, ImportError) as exc:
                failures.append(f"{system} pipelines: {exc}")
                continue
            context, narrative = _narrate_pipelines(repo_root, findings, None)
            _store_audit_report(org_id, "pipeline", findings, "", run_record.run_id, narrative,
                                repo_connection_id)
            pipeline_reports.append((repo_connection_id, findings))
            if narrative:
                narratives.append(f"## Pipelines: {system}\n\n{narrative}")
    except Exception as exc:
        finish_run_record(run_record.run_id, status="failed", context=context, error=str(exc))
        raise

    if failures:
        error = "; ".join(failures)
        print(f"Error: a read failed, §07 not posted — {error}", file=sys.stderr)
        finish_run_record(run_record.run_id, status="failed", context=context, error=error)
        return 1
    if not infra_findings and not pipeline_reports:
        error = "nothing to read: no active cloud grant with infra_read and no readable pipeline system"
        print(f"Error: {error}", file=sys.stderr)
        finish_run_record(run_record.run_id, status="failed", context=context, error=error)
        return 1

    report_text = "\n\n".join(narratives)
    if getattr(args, "report_baseline", False) and not narratives:
        logger.warning(
            "--report-baseline: no narrative produced (no LLM credentials configured, or "
            "narration failed) — skipping the §07 post"
        )
    elif getattr(args, "report_baseline", False):
        result = _post_or_spool_baseline(
            {
                "repo_connection_id": provenance,
                "arc42_section": "07",
                "text": report_text,
                "produced_by": "track-c:infrastructure",
                "input_digest": section_07_digest(section_07_source(infra_findings, pipeline_reports)),
            },
            api_url=None,
            pat=None,
            org_id=org_id,
        )
        if result is not None:
            print(f"baseline section {result.get('arc42_section')} v{result.get('version')} ({result.get('status')})")
    finish_run_record(run_record.run_id, status="succeeded", context=context,
                      report=report_text or "(no narrative — findings only)")
    return 0


def _repo_label(repo: dict) -> str:
    from agent_core.git_credentials import repo_full_name_from_url

    return repo_full_name_from_url(repo.get("remote_url")) or repo["id"]


def _store_audit_report(org_id: str, kind: str, findings: dict, fingerprint: str, run_id: str,
                        narrative: Optional[str], repo_connection_id: Optional[str]) -> None:
    conn = monitoring_db.get_connection()
    try:
        monitoring_db.create_audit_report(
            conn,
            kind=kind,
            findings_json=json.dumps(findings),
            fingerprint=fingerprint,
            tenant_id=org_id,
            run_id=run_id,
            narrative=narrative,
            repo_connection_id=repo_connection_id,
        )
    finally:
        conn.close()


def cmd_infra_audit(args: argparse.Namespace) -> int:
    """Run the Infra & Messaging Digest. Without --live (Phase 4 spec 02, Task 01): discover
    and parse Bicep templates into a normalized declared-resource set, no cloud SDK import, no
    cloud credentials required — unchanged from before Task 02. With --live (Task 02): also
    query live Azure resources (Verified Decision 4), diff for presence/absence drift only
    (Verified Decision 5), and narrate via the LLM — crosses the credential boundary, needs
    Azure read credentials configured."""
    if getattr(args, "org_id", None):
        return _cmd_infra_audit_hosted(args)

    repo_root = Path(args.repo_path).resolve()
    kind = "infra"

    if getattr(args, "cloud", None) or getattr(args, "question", None):
        return _cmd_infra_audit_inventory(args, repo_root, kind)

    if not args.live:
        report = run_template_parsing(repo_root)
        findings = [
            {
                "file": r.file,
                "symbolic_name": r.symbolic_name,
                "resource_type": r.resource_type,
                "api_version": r.api_version,
            }
            for r in report.resources
        ]
        fingerprint = report.fingerprint

        if args.dry_run:
            print("=== DRY RUN — INFRA AUDIT ===")
            print(f"Fingerprint: {fingerprint}")
            print(f"Declared resources ({len(findings)}):")
            for f in findings:
                print(f"  - {f['file']}: {f['symbolic_name']} ({f['resource_type']}@{f['api_version']})")
            return 0

        logger.info("Running Infra Audit (template-only)...")
        run_record = start_run_record(
            tenant_id="local",
            repo=repo_root.name,
            pr_number=0,
            action="infra-audit",
            initiated_by=_resolve_initiated_by(args, repo_root),
        )
        context = ContextBus(audit_findings=findings, metadata={"repo_root": str(repo_root)})
        try:
            conn = monitoring_db.get_connection()
            try:
                monitoring_db.create_audit_report(
                    conn,
                    kind=kind,
                    findings_json=json.dumps(findings),
                    fingerprint=fingerprint,
                    run_id=run_record.run_id,
                    narrative=None,
                    repo_connection_id=getattr(args, "repo_connection_id", None),
                )
            finally:
                conn.close()
        except Exception as exc:
            finish_run_record(run_record.run_id, status="failed", context=context, error=str(exc))
            raise

        report_text = "(no narrative — template-only slice; pass --live for drift narration)"
        print("\n=== INFRA AUDIT REPORT (template-only) ===\n")
        print(f"Declared resources ({len(findings)}):")
        for f in findings:
            print(f"  - {f['file']}: {f['symbolic_name']} ({f['resource_type']}@{f['api_version']})")

        finish_run_record(run_record.run_id, status="succeeded", context=context, report=report_text)
        return 0

    # --live: crosses the credential boundary (Task 02).
    if not args.subscription_id or not args.resource_group:
        print("Error: --live requires --subscription-id and --resource-group.", file=sys.stderr)
        return 1

    tenant_env = TenantEnvironment(
        tenant_id="local",
        cloud_provider="azure",
        azure=AzureEnvironment(
            subscription_id=args.subscription_id,
            resource_group=args.resource_group,
            key_vault_uri=args.key_vault_uri,
        ),
    )

    if args.dry_run:
        drift_report = run_live_drift_check(repo_root, tenant_env)
        print("=== DRY RUN — INFRA AUDIT (live) ===")
        print(f"Fingerprint: {drift_report.fingerprint}")
        print(f"Missing ({len(drift_report.missing)}):")
        for d in drift_report.missing:
            print(f"  - {d.symbolic_name} ({d.resource_type}) declared in {d.file}")
        print(f"Undeclared ({len(drift_report.undeclared)}):")
        for d in drift_report.undeclared:
            print(f"  - {d.symbolic_name} ({d.resource_type})")
        return 0

    logger.info("Running Infra Audit (live drift)...")
    run_record = start_run_record(
        tenant_id="local",
        repo=repo_root.name,
        pr_number=0,
        action="infra-audit-live",
        initiated_by=_resolve_initiated_by(args, repo_root),
    )
    drift_report = run_live_drift_check(repo_root, tenant_env)
    findings = [
        {
            "drift_kind": d.drift_kind,
            "resource_type": d.resource_type,
            "symbolic_name": d.symbolic_name,
            "file": d.file,
        }
        for d in [*drift_report.missing, *drift_report.undeclared]
    ]
    context = ContextBus(audit_findings=findings, metadata={"repo_root": str(repo_root)})
    narrative = None
    try:
        config = load_config(repo_root, agent="infra_audit")
        if config_has_credentials(config):
            try:
                digest_client = build_llm_client(config)
                digest_agent = InfraDigestAgent(digest_client)
                digest_agent.execute(context)
                narrative = context.audit_narrative
            except Exception as exc:
                # Same degrade-not-lose pattern as cmd_audit: a failed LLM pass still
                # persists the deterministic drift.
                logger.warning(f"LLM narration failed; persisting drift-only report: {exc}")
        else:
            logger.warning("LLM API key not found; persisting drift-only report (no narration).")

        conn = monitoring_db.get_connection()
        try:
            monitoring_db.create_audit_report(
                conn,
                kind=kind,
                findings_json=json.dumps(findings),
                fingerprint=drift_report.fingerprint,
                run_id=run_record.run_id,
                narrative=narrative,
                repo_connection_id=getattr(args, "repo_connection_id", None),
            )
        finally:
            conn.close()
    except Exception as exc:
        finish_run_record(run_record.run_id, status="failed", context=context, error=str(exc))
        raise

    report_text = narrative or "(no narrative — LLM pass unavailable; drift findings only)"
    print("\n=== INFRA AUDIT REPORT (live drift) ===\n")
    print(report_text)
    print(f"\nMissing ({len(drift_report.missing)}), Undeclared ({len(drift_report.undeclared)})")

    finish_run_record(run_record.run_id, status="succeeded", context=context, report=report_text)
    return 0
