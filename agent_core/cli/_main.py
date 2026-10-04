"""`agent-cli` argparse wiring and dispatch. `main()` is re-exported from
`agent_core.cli` so `agent-cli = "agent_core.cli:main"` (pyproject.toml) is unchanged
(ADR 0088 §2)."""
import argparse
import functools
from typing import List, Optional

from agent_core.cli.review import cmd_review
from agent_core.cli.onboard import cmd_onboard_repo, cmd_onboard_materialize_worker, cmd_import_product, cmd_understand_product
from agent_core.cli.close_update import cmd_close_update
from agent_core.cli.dossier import cmd_open_dossier, cmd_auto_persona_decision, cmd_resign_pick
from agent_core.cli.impact import cmd_impact, cmd_impact_pr, cmd_impact_pr_publish
from agent_core.cli.audit import cmd_audit
from agent_core.cli.qe_draft import cmd_qe_draft
from agent_core.cli.pr_goal_review import cmd_pr_goal_review
from agent_core.cli.qa_check import cmd_qa_check
from agent_core.cli.infra import cmd_infra_audit, cmd_infra_propose, cmd_infra_verify
from agent_core.cli.pipeline import cmd_pipeline_audit, cmd_pipeline_status, cmd_pipeline_rerun_proposal, cmd_pipeline_author, cmd_sre_digest
from agent_core.cli.plan_build import cmd_plan, cmd_build, cmd_level_2
from agent_core.cli.native import (
    cmd_context, cmd_plan_context, cmd_apply_patch, cmd_admit_packet,
    cmd_submit_plan, cmd_ready_work, cmd_ask,
)
from agent_core.cli.reporting import cmd_report_run, cmd_report_baseline, cmd_report_docs_mirror
from agent_core.cli.docs_ops import cmd_propose_guardrail, cmd_sync_docs, cmd_index_docs, cmd_materialize_session_digests, cmd_write_session_digest
from agent_core.cli.jobs import cmd_eval, cmd_enqueue, cmd_reindex_push, cmd_jobs, cmd_schedules, cmd_worker, cmd_serve, cmd_doctor
from agent_core.cli.webhook import cmd_package_webhook
from agent_core.cli.skills import cmd_compile_skills
from agent_core.cli.logdigest import cmd_logdigest
from agent_core.cli.proddb import cmd_proddb


class InvalidJobArgv(ValueError):
    """A job's argv does not parse against this CLI — the job would die on its first run
    (ADR 0224). Carries the action and argparse's own message."""

    def __init__(self, action: str, argv: List[str], message: str):
        self.action = action
        self.argv = argv
        self.message = message
        super().__init__(f"agent-cli {action}: {message}")


class _ParseRefused(Exception):
    pass


def _raise_instead_of_exit(parser: argparse.ArgumentParser) -> None:
    """Make `parser` and every nested subparser raise rather than print and `sys.exit` —
    per instance, so the validator never touches process-wide stderr in the threaded
    server."""
    def error(message, _prog=parser.prog):
        raise _ParseRefused(f"{_prog}: error: {message}")

    def exit(status=0, message=None):
        raise _ParseRefused((message or "argv did not parse").strip())

    parser.error, parser.exit, parser.print_help = error, exit, lambda file=None: None
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for sub in action.choices.values():
                _raise_instead_of_exit(sub)


@functools.lru_cache(maxsize=1)
def _job_parser() -> argparse.ArgumentParser:
    """A private copy of the CLI parser, built once, that raises instead of exiting."""
    parser = build_parser()
    _raise_instead_of_exit(parser)
    return parser


def validate_job_argv(action: str, argv: List[str], initiated_by: Optional[str] = None) -> None:
    """Dry-parse the exact command the job worker will run — `agent-cli <action>
    [--initiated-by X] <argv>`, the shape `orchestrator.JobWorkerPool._run_job` builds —
    and raise `InvalidJobArgv` if argparse would reject it (ADR 0224). Catches unknown
    actions and flags, bad `choices=`, and argparse-declared required/mutually-exclusive
    violations; it cannot see a precondition a command checks in its own body."""
    extra = ["--initiated-by", initiated_by] if initiated_by else []
    try:
        _job_parser().parse_args([action, *extra, *argv])
    except _ParseRefused as exc:
        raise InvalidJobArgv(action, argv, str(exc)) from None


def _installed_version() -> str:
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("agent-platform")
    except PackageNotFoundError:  # running from a bare checkout
        return "unknown"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agent-cli",
        description="Central Agent Platform CLI",
        epilog=(
            "Phase 0 entry points:\n"
            "  review  — offline PR review from a PR link\n"
            "  onboard-repo — onboard a connected org's repo from a GitHub URL\n"
            "  impact  — change impact on a local checkout (CI mode)"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"agent-cli {_installed_version()}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    review_parser = subparsers.add_parser("review", help="Offline PR review from a GitHub PR link")
    review_parser.add_argument("--pr-url", required=True, help="GitHub PR URL, e.g. https://github.com/org/repo/pull/42")
    review_parser.add_argument("--repo-path", help="Local clone path (for codebase-map.json and the repo profile)")
    review_parser.add_argument("--output", default="pr-review-report.md", help="Output report file path")
    review_parser.add_argument("--dry-run", action="store_true", help="Fetch PR and build context only; no LLM call")
    review_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator; falls back to git user.email when absent)"
    )
    review_parser.set_defaults(func=cmd_review)

    onboard_repo_parser = subparsers.add_parser(
        "onboard-repo",
        aliases=["onboard"],
        help="Onboard a repo: clone-or-local-checkout, ambient-store index (dropped after), no durable copy (phase-d/06, unit X3)",
    )
    onboard_repo_parser.add_argument("--repo-url", help="Repository URL, e.g. https://github.com/org/repo (one of --repo-url / --repo-path)")
    onboard_repo_parser.add_argument(
        "--repo-path", help="Path to an existing local checkout — skips the clone step entirely (unit X3 / ADR 0070 §4)"
    )
    onboard_repo_parser.add_argument("--scan-root", default="src", help="Scan root inside the repository")
    onboard_repo_parser.add_argument(
        "--reindex", action="store_true",
        help="This is a re-index of a connection that already onboarded successfully once — "
             "a zero-file map warns instead of hard-failing (G6)",
    )
    onboard_repo_parser.add_argument(
        "--org-id", help="Org owning the repo connection (job-queue invocation only — persists per-step checklist state)"
    )
    onboard_repo_parser.add_argument(
        "--connection-id", help="repo_connections.id to persist checklist state onto (job-queue invocation only)"
    )
    onboard_repo_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator)"
    )
    onboard_repo_parser.add_argument(
        "--trigger", choices=["first_read", "reread", "webhook", "new_repo"],
        help="Which of the four occasions this run is (unit U3, ADR 0141 §3, VD12); "
             "omitted, it is derived from this connection's and the product's history. "
             "`webhook`/`reread` never run the interview or the product derivation.",
    )
    onboard_repo_parser.set_defaults(func=cmd_onboard_repo)

    import_product_parser = subparsers.add_parser(
        "import-product",
        help="The ordered, conflict-stopping first import that populates the product roster from the repositories ontology answer (unit D8, spec phase-d/17 tasks/04)",
    )
    import_product_parser.add_argument("--org-id", required=True, help="Org whose product profile is being imported (org ≡ product, ADR 0077/0067)")
    import_product_parser.add_argument(
        "--order", help="Comma-separated repository URLs, overriding the role-derived suggested order verbatim (ADR 0095 §2)"
    )
    import_product_parser.add_argument(
        "--resolutions", help='JSON object resuming past a conflict: {"<block_key>": {"action": "keep_existing|take_proposed|merge|new_block", "target_block_key": "..."}}'
    )
    import_product_parser.add_argument("--initiated-by", default=None, help="Set by the orchestrator; unused")
    import_product_parser.set_defaults(func=cmd_import_product)

    understand_product_parser = subparsers.add_parser(
        "understand-product",
        help="Re-run the cross-repo understanding pass + product derivation on demand, no read (unit U3, ADR 0141 §3, VD12)",
    )
    understand_product_parser.add_argument("--org-id", required=True, help="Org owning the product (org ≡ tenant, ADR 0067)")
    understand_product_parser.add_argument("--product-id", required=True, help="product_profiles.id to re-understand")
    understand_product_parser.add_argument("--initiated-by", default=None, help="Set by the orchestrator; unused")
    understand_product_parser.add_argument(
        "--fresh", action="store_true",
        help="Start fresh (spec phase-b/91 VD10): empty the roster (blocks, seams, callers), full-write every repo's docs, then understand")
    understand_product_parser.set_defaults(func=cmd_understand_product)

    close_update_parser = subparsers.add_parser(
        "close-update",
        help="After a shipped close, re-read the repos whose PRs merged and rewrite only the repo-docs pages they changed (unit U43, ADR 0235)",
    )
    close_update_parser.add_argument("--org-id", required=True, help="Org owning the request (org ≡ tenant, ADR 0067)")
    close_update_parser.add_argument("--dossier-id", required=True, help="The closed request's dossier id")
    close_update_parser.add_argument("--initiated-by", default=None, help="Set by the orchestrator; unused")
    close_update_parser.set_defaults(func=cmd_close_update)

    # Internal — not a documented agent-cli surface (help=SUPPRESS). Invoked only by
    # `_run_materialize_sandboxed` as the command run inside `agent_core/sandbox.py` for a
    # `hosted` onboard (unit X3 / ADR 0070 §5, tasks/03 Step 8).
    onboard_materialize_worker_parser = subparsers.add_parser(
        "_onboard-materialize", help=argparse.SUPPRESS
    )
    onboard_materialize_worker_parser.add_argument("--repo-url", required=True)
    onboard_materialize_worker_parser.add_argument("--scan-root", default="src")
    onboard_materialize_worker_parser.add_argument("--reindex", action="store_true")
    onboard_materialize_worker_parser.add_argument("--clone-dir", required=True)
    onboard_materialize_worker_parser.add_argument("--progress-file", required=True)
    onboard_materialize_worker_parser.add_argument("--result-file", required=True)
    onboard_materialize_worker_parser.add_argument("--repo-profile-file")
    onboard_materialize_worker_parser.add_argument(
        "--credential-username", help="Never a secret — the literal git username (e.g. x-access-token)"
    )
    onboard_materialize_worker_parser.add_argument(
        "--credential-env-var", help="Name of the env var holding the credential secret — never the secret itself"
    )
    onboard_materialize_worker_parser.set_defaults(func=cmd_onboard_materialize_worker)

    open_dossier_parser = subparsers.add_parser(
        "open-dossier",
        help="Open a Feature Dossier product-scoped; with --pr-url, add Incident Learning / Change Impact on that PR's own connection (phase-b/49)",
    )
    open_dossier_parser.add_argument("--org-id", required=True, help="Org owning the dossier")
    open_dossier_parser.add_argument("--dossier-id", required=True, help="dossiers.id to persist section state onto")
    open_dossier_parser.add_argument("--pr-url", help="GitHub PR URL to evidence sections 11/10 against (optional)")
    open_dossier_parser.add_argument(
        "--pr-connection-id",
        help="repo_connections.id of the PR's own repository (resolved by the intake route); "
        "the only repo this job ever clones",
    )
    open_dossier_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator)"
    )
    open_dossier_parser.set_defaults(func=cmd_open_dossier)

    impact_parser = subparsers.add_parser("impact", help="Change impact analysis on a local checkout (CI mode)")
    impact_parser.add_argument("--local", action="store_true", help="Local mode (diff vs HEAD)")
    impact_parser.add_argument("--base", default="main", help="Base branch on your fork (PR target)")
    impact_parser.add_argument(
        "--head",
        help="Head branch to analyze vs --base (e.g. test/breaking-change). Use when still on main.",
    )
    impact_parser.add_argument(
        "--pr",
        type=int,
        metavar="NUMBER",
        help="Analyze an open PR on this fork via gh (e.g. --pr 3)",
    )
    impact_parser.add_argument("--dry-run", action="store_true", help="Dry run mode (no LLM call)")
    impact_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    impact_parser.add_argument("--output", default="impact-report.md", help="Output report file path")
    impact_parser.add_argument(
        "--detection-mode",
        choices=["coverage", "precision"],
        help="Prefer Coverage (flag borderline cases) or Prefer Precision (only flag clear-evidence "
        "breaking changes). Omit for the default balanced behavior.",
    )
    impact_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator; falls back to git user.email when absent)"
    )
    impact_parser.set_defaults(func=cmd_impact)

    impact_pr_parser = subparsers.add_parser(
        "impact-pr",
        help="Model B hosted-webhook Change Impact Analysis for one PR (job-queue subprocess, ADR 0026)",
    )
    impact_pr_parser.add_argument("--repo-full-name", required=True, help="owner/repo")
    impact_pr_parser.add_argument("--pr", type=int, required=True, metavar="NUMBER", help="PR number")
    impact_pr_parser.add_argument("--action", default="opened", help="GitHub PR action that triggered this run")
    impact_pr_parser.add_argument("--tenant-id", required=True, help="Model B tenant registry tenant_id")
    impact_pr_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator)"
    )
    impact_pr_parser.set_defaults(func=cmd_impact_pr)

    impact_pr_publish_parser = subparsers.add_parser(
        "impact-pr-publish",
        help="Post the sticky PR comment after a human resolves a pr_review gate (worker-facing, unit R11 / ADR 0064)",
    )
    impact_pr_publish_parser.add_argument("--approval-id", required=True, help="The pr_review approvals row id")
    impact_pr_publish_parser.add_argument(
        "--decision", required=True, choices=["approve", "reject"], help="The human decision to reflect on the PR"
    )
    impact_pr_publish_parser.add_argument("--tenant-id", required=True, help="Model B tenant registry tenant_id")
    impact_pr_publish_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator)"
    )
    impact_pr_publish_parser.set_defaults(func=cmd_impact_pr_publish)

    audit_parser = subparsers.add_parser(
        "audit", help="Whole-repo critical-promise audit: documented promises the code does not keep (phase-b/46, ADR 0171)"
    )
    audit_parser.add_argument("--repo-path", default=None, help="Path to target repository (local use); omit with --repo-connection-id to read the connection's per-run clone")
    audit_parser.add_argument("--org-id", default="local", help="Org whose brain and connection are read")
    audit_parser.add_argument("--repo-connection-id", default=None, help="Repo connection whose per-run clone and mirrored documents are read")
    audit_parser.add_argument("--product-id", default=None, help="Product whose baseline sections are read")
    audit_parser.add_argument("--dry-run", action="store_true", help="Deterministic pass over cached promises only (no LLM call, no persistence)")
    audit_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator; falls back to git user.email when absent)"
    )
    audit_parser.set_defaults(func=cmd_audit)

    qe_draft_parser = subparsers.add_parser(
        "qe-draft",
        help="Hosted QE draft job: draft a dossier's test_plan from its reported build (unit U18, ADR 0202)",
    )
    qe_draft_parser.add_argument("--org-id", required=True, help="Org whose brain, dossier and connections are read")
    qe_draft_parser.add_argument("--dossier-id", required=True, help="Dossier whose test_plan is drafted")
    qe_draft_parser.add_argument("--run-id", required=True, help="The reported build run this draft is triggered from")
    qe_draft_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator; falls back to git user.email when absent)"
    )
    qe_draft_parser.add_argument(
        "--recycle-of",
        help="Unit D12 tasks/02 (ADR 0102 §2): id of the 'test_plan' packet this run supersedes "
        "on a recycle. Set by the recycle job enqueue, not by hand.",
    )
    qe_draft_parser.add_argument(
        "--recycle-reason",
        help="The QA reviewer's reason for the recycle (unit D12 tasks/02), recorded but not yet "
        "folded into the draft's own input (unit U18 leaves that open).",
    )
    qe_draft_parser.set_defaults(func=cmd_qe_draft)

    pr_goal_review_parser = subparsers.add_parser(
        "pr-goal-review",
        help="Hosted job: review one PR link against its request's goal and post it on the PR (ADR 0230)",
    )
    pr_goal_review_parser.add_argument("--org-id", required=True, help="Org whose request and connections are read")
    pr_goal_review_parser.add_argument("--dossier-id", required=True, help="Request whose PR link is reviewed")
    pr_goal_review_parser.add_argument("--pr-url", required=True, help="The PR link to review (must still be on the request)")
    pr_goal_review_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator; falls back to git user.email when absent)"
    )
    pr_goal_review_parser.set_defaults(func=cmd_pr_goal_review)

    qa_check_parser = subparsers.add_parser(
        "qa-check",
        help="Hosted job: close the 'VyomGrid · QA sign-off' GitHub check (unit U20, ADR 0207)",
    )
    qa_check_parser.add_argument("--org-id", required=True, help="Org whose dossier and connections are read")
    qa_check_parser.add_argument("--dossier-id", required=True, help="Dossier whose qa_check_runs are closed")
    qa_check_parser.add_argument(
        "--outcome", required=True, choices=["success", "action_required"],
        help="success on a signed test_plan; action_required on a rejected/killed/recycled test_coverage gate",
    )
    qa_check_parser.add_argument("--reason", default=None, help="The send-back reason, when outcome is action_required")
    qa_check_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator)"
    )
    qa_check_parser.set_defaults(func=cmd_qa_check)

    infra_audit_parser = subparsers.add_parser(
        "infra-audit",
        help="Infra & Messaging Digest, template-only slice: parse Bicep templates into declared resources (Phase 4 spec 02)",
    )
    infra_audit_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    infra_audit_parser.add_argument("--dry-run", action="store_true", help="Print findings only, no persistence")
    infra_audit_parser.add_argument(
        "--live",
        action="store_true",
        help="Also query live Azure resources and report presence/absence drift (Task 02; needs "
        "--subscription-id/--resource-group and Azure credentials — crosses the credential boundary)",
    )
    infra_audit_parser.add_argument("--subscription-id", help="Azure subscription id (required with --live)")
    infra_audit_parser.add_argument("--resource-group", help="Azure resource group (required with --live)")
    infra_audit_parser.add_argument(
        "--cloud",
        choices=["azure", "gcp", "aws"],
        help="Read a live resource inventory for this cloud and narrate it via the Infrastructure "
        "agent (spec phase-b/21 unit R6). Read-only. Combine with --question to ask about it.",
    )
    infra_audit_parser.add_argument(
        "--question",
        help="A question about the live infrastructure for the Infrastructure agent to answer, "
        "grounded only in the structured read (implies the --cloud inventory flow)",
    )
    infra_audit_parser.add_argument("--region", help="Cloud region for --cloud aws|gcp (optional)")
    infra_audit_parser.add_argument(
        "--key-vault-uri", help="Azure Key Vault URI to resolve azure-client-secret from (optional with --live)"
    )
    infra_audit_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator; falls back to git user.email when absent)"
    )
    infra_audit_parser.add_argument(
        "--report-baseline",
        action="store_true",
        help="Also post the --cloud narrative as arc42 section 07 via report-baseline, gated by a "
        "deterministic input digest over the inventory/drift findings so re-running on an "
        "unchanged cloud doesn't bump the section's version (unit D4). Opt-in; requires --cloud "
        "and --repo-connection-id.",
    )
    infra_audit_parser.add_argument(
        "--repo-connection-id", help="Hosted repo connection id to attach audit reports / --report-baseline's §07 post to (optional)"
    )
    infra_audit_parser.add_argument(
        "--recycle-of",
        help="Unit D12 tasks/02 (ADR 0102 §2): id of the 'deployment_view' packet this run supersedes "
        "on a recycle. Set by the recycle job enqueue, not by hand.",
    )
    infra_audit_parser.add_argument(
        "--recycle-reason",
        help="The SRE reviewer's reason for the recycle (unit D12 tasks/02) — folded into the "
        "narration question Infrastructure actually sees, not just recorded.",
    )
    infra_audit_parser.add_argument(
        "--org-id",
        help="Unit R20 (ADR 0173 §2): the hosted §07 run — bind every cloud and pipeline read from "
        "this org's stored grants and repo connections (no cloud args), post one product-scoped §07. "
        "Set by the Product tab's Read the cloud job, not by hand.",
    )
    infra_audit_parser.add_argument(
        "--product-id", help="The product the hosted §07 run was started from (provenance; one product per org)"
    )
    infra_audit_parser.set_defaults(func=cmd_infra_audit)

    infra_propose_parser = subparsers.add_parser(
        "infra-propose",
        help="Track C: propose a cloud config change as a reviewable ChangeProposal + SRE/Ops "
        "gate (spec phase-b/22 unit R7). Propose-only — the platform never runs a command.",
    )
    infra_propose_parser.add_argument(
        "--cloud", choices=["azure", "gcp", "aws"], required=True, help="Target cloud"
    )
    infra_propose_parser.add_argument(
        "--change", required=True, help="The config change intent, in plain text"
    )
    infra_propose_parser.add_argument(
        "--packet-id",
        help=(
            "BREAKING (unit D13, ADR 0103 §6, VD11): REQUIRED — the id of a signed "
            "'deployment_view' packet (produced by 'agent-cli infra-audit --cloud ...' "
            "and signed by a human with the sre_ops slot) that admits this proposal. "
            "Fails closed without a valid one — no proposal is posted, no cloud_change "
            "approval opens, and there is no override flag."
        ),
    )
    infra_propose_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    infra_propose_parser.add_argument(
        "--open-pr", action="store_true", help="If the target resource is IaC-declared, open a DRAFT PR with the template edit"
    )
    infra_propose_parser.add_argument(
        "--dry-run", action="store_true", help="Print the proposal only — no hosted call, no PR"
    )
    infra_propose_parser.add_argument("--subscription-id", help="Azure subscription id (optional pre-read binding)")
    infra_propose_parser.add_argument("--resource-group", help="Azure resource group (optional pre-read binding)")
    infra_propose_parser.add_argument("--region", help="Cloud region for aws|gcp (optional)")
    infra_propose_parser.add_argument("--key-vault-uri", help="Azure Key Vault URI (optional)")
    infra_propose_parser.set_defaults(func=cmd_infra_propose)

    infra_verify_parser = subparsers.add_parser(
        "infra-verify",
        help="Track C: run a proposal's read-only expected_check entries and post the result "
        "onto its gate (spec phase-b/22 tasks/02). Run AFTER a human applies the commands.",
    )
    infra_verify_parser.add_argument("--proposal", required=True, help="The proposal / approval id")
    infra_verify_parser.set_defaults(func=cmd_infra_verify)

    pipeline_audit_parser = subparsers.add_parser(
        "pipeline-audit",
        help="Track C: read an org's CI pipelines + recent runs and narrate them via the "
        "DevOps agent (spec phase-b/23 unit R8). Read-only — triggers nothing.",
    )
    pipeline_audit_parser.add_argument(
        "--system", choices=["github", "azure", "aws"], required=True, help="CI system to read"
    )
    pipeline_audit_parser.add_argument(
        "--question", help="A question about the pipelines for the DevOps agent to answer, "
        "grounded only in the structured read"
    )
    pipeline_audit_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    pipeline_audit_parser.add_argument("--repo-slug", help="owner/repo for GitHub Actions (else parsed from git remote)")
    pipeline_audit_parser.add_argument("--region", help="Cloud region for --system aws (optional)")
    pipeline_audit_parser.add_argument("--dry-run", action="store_true", help="Print only — no Activity report")
    pipeline_audit_parser.add_argument("--initiated-by", help="Actor who started this run (set by the job orchestrator)")
    pipeline_audit_parser.add_argument(
        "--repo-connection-id", help="Hosted repo connection id to attach this audit report to (optional)"
    )
    pipeline_audit_parser.set_defaults(func=cmd_pipeline_audit)

    pipeline_status_parser = subparsers.add_parser(
        "pipeline-status",
        help="Unit R20 (ADR 0173 §4): the Check deployment read — has this build's merged PR's pipeline "
        "run passed? Read-only; stores an audit_reports kind=pipeline_status row. Enqueued by the "
        "Activity page's Check deployment button, not by hand.",
    )
    pipeline_status_parser.add_argument("--org-id", required=True)
    pipeline_status_parser.add_argument("--run-id", required=True, help="The succeeded Feature Build run whose PR is checked")
    pipeline_status_parser.add_argument("--initiated-by", help="Who pressed the button (set by the worker)")
    pipeline_status_parser.set_defaults(func=cmd_pipeline_status)

    pipeline_rerun_parser = subparsers.add_parser(
        "pipeline-rerun-proposal",
        help="Track C: propose (never trigger) a re-run of a failed pipeline run as a "
        "reviewable ChangeProposal + SRE/Ops gate (spec phase-b/23 unit R8).",
    )
    pipeline_rerun_parser.add_argument(
        "--system", choices=["github", "azure", "aws"], required=True, help="CI system"
    )
    pipeline_rerun_parser.add_argument("--run", required=True, help="The run id to propose a re-run for")
    pipeline_rerun_parser.add_argument(
        "--packet-id",
        help=(
            "BREAKING (unit D13, ADR 0103 §6, VD11): REQUIRED — the id of a signed "
            "'deployment_view' packet that admits this proposal. Fails closed without "
            "a valid one — no proposal is posted, no cloud_change approval opens, and "
            "there is no override flag."
        ),
    )
    pipeline_rerun_parser.add_argument("--pipeline", help="The run's pipeline/workflow id (speeds the read)")
    pipeline_rerun_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    pipeline_rerun_parser.add_argument("--repo-slug", help="owner/repo for GitHub Actions (else parsed from git remote)")
    pipeline_rerun_parser.add_argument("--region", help="Cloud region for --system aws (optional)")
    pipeline_rerun_parser.add_argument("--dry-run", action="store_true", help="Print the proposal only — no hosted call")
    pipeline_rerun_parser.set_defaults(func=cmd_pipeline_rerun_proposal)

    pipeline_author_parser = subparsers.add_parser(
        "pipeline-author",
        help="Track C: author a CI pipeline file for a repo that has none, grounded in the "
        "repo's real build, as a draft PR + SRE/Ops gate (spec phase-b/24 unit R9). "
        "Authoring only — never triggers a run.",
    )
    pipeline_author_parser.add_argument(
        "--system", choices=["github", "azure", "aws"], required=True, help="CI system to author for"
    )
    pipeline_author_parser.add_argument(
        "--packet-id",
        help=(
            "BREAKING (unit D13, ADR 0103 §6, VD11): REQUIRED — the id of a signed "
            "'deployment_view' packet that admits this proposal. Fails closed without "
            "a valid one — no proposal is posted, no cloud_change approval opens, and "
            "there is no override flag."
        ),
    )
    pipeline_author_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    pipeline_author_parser.add_argument("--repo-slug", help="owner/repo for GitHub Actions (else parsed from git remote)")
    pipeline_author_parser.add_argument("--section-07", help="Path to a §07 Deployment View section to use as deploy-intent context")
    pipeline_author_parser.add_argument("--region", help="Cloud region for --system aws (optional)")
    pipeline_author_parser.add_argument("--open-pr", action="store_true", help="Open a DRAFT PR with the authored pipeline file")
    pipeline_author_parser.add_argument("--dry-run", action="store_true", help="Print the proposal only — no hosted call, no PR")
    pipeline_author_parser.set_defaults(func=cmd_pipeline_author)

    sre_digest_parser = subparsers.add_parser(
        "sre-digest",
        help="Track C: assemble a read-only reliability-posture digest (cloud drift + "
        "pipeline health + architecture audit + incidents) via the SRE agent (spec "
        "phase-b/25 unit R10). Problem-finder — no gate, no proposal, no command.",
    )
    sre_digest_parser.add_argument("--cloud", choices=["azure", "gcp", "aws"], help="Cloud to read (optional)")
    sre_digest_parser.add_argument("--system", choices=["github", "azure", "aws"], help="CI system to read (optional)")
    sre_digest_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    sre_digest_parser.add_argument("--subscription-id", help="Azure subscription id (with --cloud azure)")
    sre_digest_parser.add_argument("--resource-group", help="Azure resource group (with --cloud azure)")
    sre_digest_parser.add_argument("--key-vault-uri", help="Azure Key Vault URI (optional)")
    sre_digest_parser.add_argument("--region", help="Cloud region for aws/gcp (optional)")
    sre_digest_parser.add_argument("--dry-run", action="store_true", help="Print only — no Activity report")
    sre_digest_parser.add_argument("--initiated-by", help="Actor who started this run (set by the job orchestrator)")
    sre_digest_parser.add_argument(
        "--repo-connection-id",
        help="Hosted repo connection id to attach this reliability digest to — read by unit D4's "
        "§11 release-sign-off attach lookup (optional)",
    )
    sre_digest_parser.set_defaults(func=cmd_sre_digest)

    plan_parser = subparsers.add_parser(
        "plan", help="Feature Planning: turn a plain-language request into a spec + task file"
    )
    plan_request_group = plan_parser.add_mutually_exclusive_group(required=False)
    plan_request_group.add_argument("--request", help="Plain-language feature request, given inline")
    plan_request_group.add_argument(
        "--request-file",
        help="Path to a feature request document (e.g. a PBI/ticket export or a written-out "
        "spec draft) to read as the feature request instead of a short --request string",
    )
    plan_parser.add_argument(
        "--packet-id",
        help=(
            "BREAKING (unit D13, ADR 0103 §2/VD5): REQUIRED on the human-invoked path "
            "(--request / --request-file) — the id of a signed 'feature_intent' packet "
            "that admits this plan. Fails closed without a valid one; no override flag."
        ),
    )
    plan_parser.add_argument(
        "--dossier-id",
        help=(
            "Optional (unit D13, ADR 0103 §2/VD4). Given ⇒ the packets this run writes "
            "are dossier-subjected, the dossier's whole ratified required set is also "
            "admission-checked, and yellow / the Required Inputs panel see them. Absent "
            "⇒ run-subjected packets and the single unconditional type only."
        ),
    )
    plan_parser.add_argument(
        "--phase",
        choices=["analysis", "design", "full"],
        default="full",
        help=(
            "Unit U34 (ADR 0217 §3, spec phase-b/77): 'full' (default) is today's single-run "
            "behaviour, unchanged. 'analysis' drafts requirements/acceptance-criteria only, "
            "opening no 'feature_spec_build' gate. 'design' admits a signed Analysis "
            "'feature_spec' packet (--analysis-packet-id) and drafts only the Spec Plan/Task "
            "File against it, superseding it and opening 'feature_spec_build' as today."
        ),
    )
    plan_parser.add_argument(
        "--analysis-packet-id",
        help=(
            "Required with --phase design: the signed 'feature_spec' packet from the "
            "Analysis run this Design run supersedes."
        ),
    )
    plan_parser.add_argument(
        "--files", nargs="*", default=[], help="Repo-relative files likely related to this feature (optional, scopes PU context)"
    )
    plan_parser.add_argument(
        "--clarifying-answers", help="Path to a text file with answers to previously asked clarifying questions"
    )
    plan_parser.add_argument(
        "--dossier-learnings", help="Path to a markdown file of the request's learning ledger (added by a planning replay; ADR 0189)"
    )
    plan_parser.add_argument(
        "--repo-path", help="Path to target repository (omit with --repo-connection-id — a job-queue invocation clones through the per-run helper, unit R19)"
    )
    plan_parser.add_argument(
        "--repo-connection-id",
        help="Unit R19 (VD11): hosted repo connection to clone through per_run_checkout when --repo-path is not given",
    )
    plan_parser.add_argument(
        "--org-id", help="Org owning --repo-connection-id (required with it; also stamps the run's tenant_id)",
    )
    plan_parser.add_argument(
        "--output-dir", default="feature-plans", help="Directory to write spec.md/task.md into (relative to --repo-path unless absolute)"
    )
    plan_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator; falls back to git user.email when absent)"
    )
    plan_parser.add_argument(
        "--ticket-key", help="Optional ticket key/id this work relates to — carried in the task file to the build's PR title"
    )
    plan_parser.add_argument(
        "--ticket-url", help="Optional ticket URL, linked from the build's PR alongside --ticket-key"
    )
    plan_parser.add_argument(
        "--recycle-of",
        help="Unit D12 tasks/02 (ADR 0102 §2): id of the 'feature_spec' packet this run supersedes "
        "on a recycle — the new packet's 'supersedes' names it and it becomes 'superseded'. Set by "
        "the recycle job enqueue, not by hand.",
    )
    plan_parser.add_argument(
        "--recycle-reason",
        help="The reviewer's reason for the recycle (unit D12 tasks/02) — folded into the request "
        "text Feature Planning actually sees, not just recorded.",
    )
    plan_parser.add_argument(
        "--supersedes-packet-id",
        help="Unit R19 tasks/07 (ADR 0152 §6, VD15): id of the 'feature_spec' packet this "
        "submission supersedes — a developer manually resubmitting a plan the Tech Lead "
        "sent back (see 'agent-cli ready-work' for the reason). The new packet supersedes "
        "it and its still-pending 'feature_spec_build' approval is withdrawn.",
    )
    plan_parser.set_defaults(func=cmd_plan)

    build_cmd_parser = subparsers.add_parser(
        "build", help="Feature Build: implement an approved task file as code+tests and open a draft PR"
    )
    build_cmd_parser.add_argument("--task-file", required=True, help="Path to an approved task file (e.g. feature-plans/task.md)")
    build_cmd_parser.add_argument(
        "--packet-id",
        required=True,
        help=(
            "Id of the signed 'feature_spec' packet that admits this build (unit D11, ADR 0101). "
            "The build fails closed without a valid one — there is no override flag."
        ),
    )
    build_cmd_parser.add_argument(
        "--dossier-id",
        help=(
            "Optional (unit D13, ADR 0103 §2/VD4). Given ⇒ the dossier's whole ratified "
            "required set is admission-checked in addition to the unconditional "
            "'feature_spec' check. Absent ⇒ D11's behaviour, unchanged — 'feature_spec' "
            "is still required (Review Note 5)."
        ),
    )
    build_cmd_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    build_cmd_parser.add_argument(
        "--test-command", nargs="+", help="Sandbox test command to run on the implementation before opening a draft PR"
    )
    build_cmd_parser.add_argument(
        "--dry-run", action="store_true", help="Generate and print the proposed patch + self-check only; no branch/apply/tests/PR"
    )
    build_cmd_parser.add_argument(
        "--no-self-check", action="store_true", help="Skip the Change Impact self-check on the generated diff"
    )
    build_cmd_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator; falls back to git user.email when absent)"
    )
    build_cmd_parser.add_argument(
        "--recycle-of",
        help="Unit D12 tasks/02 (ADR 0102 §2): id of the 'test_plan' packet this run supersedes "
        "on a recycle. Set by the recycle job enqueue, not by hand.",
    )
    build_cmd_parser.add_argument(
        "--recycle-reason",
        help="The QA reviewer's reason for the recycle (unit D12 tasks/02) — folded into the task "
        "file content Feature Build actually sees, not just recorded.",
    )
    build_cmd_parser.set_defaults(func=cmd_build)

    level_2_parser = subparsers.add_parser(
        "level-2",
        help=(
            "Level-2 session (unit D13, ADR 0103 §5): admit a signed 'repo_handoff' "
            "keyed on this repo's connection, plan against its slice, and produce this "
            "repo's own 'feature_spec'. Enqueued once per repo by a level-1 approval; "
            "also runnable directly (ADR 0031)."
        ),
    )
    level_2_parser.add_argument(
        "--handoff-packet-id",
        required=True,
        help="Id of the signed 'repo_handoff' packet this repo's level-2 session consumes.",
    )
    level_2_parser.add_argument(
        "--repo-connection-id",
        required=True,
        help=(
            "This repo's connection id — checked against the hand-off's "
            "repo_connection_ids (a two-repo feature refuses the other repo's packet, "
            "'wrong_addressee')."
        ),
    )
    level_2_parser.add_argument(
        "--repo-path", help="Path to target repository (omit for a job-queue invocation — clones through the per-run helper, unit R19)"
    )
    level_2_parser.add_argument(
        "--output-dir", default="feature-plans",
        help="Directory to write spec.md/task.md into (relative to --repo-path unless absolute)",
    )
    level_2_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator)"
    )
    level_2_parser.add_argument(
        "--recycle-of",
        help="Unit D12 tasks/02 (ADR 0102 §2): id of the 'feature_spec' packet this run supersedes "
        "on a recycle. Set by the recycle job enqueue, not by hand.",
    )
    level_2_parser.add_argument(
        "--recycle-reason",
        help="The reviewer's reason for the recycle (unit D12 tasks/02) — folded into the request "
        "text Feature Planning actually sees, not just recorded.",
    )
    level_2_parser.set_defaults(func=cmd_level_2)

    plan_context_parser = subparsers.add_parser(
        "plan-context",
        help="Deterministic Product Understanding context for Feature Planning, as JSON (no LLM call)",
    )
    plan_context_parser.add_argument(
        "--files", nargs="*", default=[], help="Repo-relative files likely related to the feature (optional)"
    )
    plan_context_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    plan_context_parser.add_argument(
        "--output", help="Write JSON context to this file instead of stdout (relative to --repo-path unless absolute)"
    )
    plan_context_parser.add_argument(
        "--repo-connection-id",
        help="Read GET /api/runtime/context for this connection (unit R19, ADR 0152 §1) when "
        "AGENT_PLATFORM_PAT is set — materializes the repo profile to .sdlc-agent/AGENTS.md "
        "and folds product sections + blocks into the output. Omit, or omit the PAT, and this "
        "behaves exactly as before.",
    )
    plan_context_parser.add_argument(
        "--dossier-id", help="Also fold this dossier's sections/required-packets/hand-off into the runtime context read"
    )
    plan_context_parser.set_defaults(func=cmd_plan_context)

    context_parser = subparsers.add_parser(
        "context",
        help="Deterministic diff + Product Understanding + Incident Learning context, as JSON (no LLM call)",
    )
    context_parser.add_argument("--local", action="store_true", help="Local mode (diff vs HEAD)")
    context_parser.add_argument("--base", default="main", help="Base branch on your fork (PR target)")
    context_parser.add_argument(
        "--head",
        help="Head branch to analyze vs --base (e.g. test/breaking-change). Use when still on main.",
    )
    context_parser.add_argument(
        "--pr",
        type=int,
        metavar="NUMBER",
        help="Analyze an open PR on this fork via gh (e.g. --pr 3)",
    )
    context_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    context_parser.add_argument(
        "--output", help="Write JSON context to this file instead of stdout (relative to --repo-path unless absolute)"
    )
    context_parser.add_argument(
        "--repo-connection-id",
        help="Read GET /api/runtime/context for this connection (unit R19, ADR 0152 §1) when "
        "AGENT_PLATFORM_PAT is set — materializes the repo profile to .sdlc-agent/AGENTS.md "
        "and folds product sections + blocks into the output. Omit, or omit the PAT, and this "
        "behaves exactly as before.",
    )
    context_parser.add_argument(
        "--dossier-id", help="Also fold this dossier's sections/required-packets/hand-off into the runtime context read"
    )
    context_parser.set_defaults(func=cmd_context)

    apply_patch_parser = subparsers.add_parser(
        "apply-patch",
        help="Apply a patch on a new branch, run a test command, and open a PR if it passes (no LLM call)",
    )
    apply_patch_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    apply_patch_parser.add_argument("--patch-file", required=True, help="Path to a unified diff file to apply")
    apply_patch_parser.add_argument(
        "--test-command", nargs="+", required=True, help="Sandbox test command to run before opening a PR"
    )
    apply_patch_parser.add_argument(
        "--explanation-file", help="Path to a text file explaining the patch (used in the PR body)"
    )
    apply_patch_parser.add_argument(
        "--impact-report-file", help="Path to the Change Impact report text (used in the PR body)"
    )
    apply_patch_parser.add_argument(
        "--incident-titles", help="Comma/semicolon-separated titles of the past incident(s) this patch addresses"
    )
    apply_patch_parser.add_argument(
        "--branch-prefix", default="code-correction", help="Prefix for the generated branch name"
    )
    apply_patch_parser.add_argument(
        "--draft", action="store_true", help="Open the PR as a draft (feature-build uses this; code-correction does not)"
    )
    apply_patch_parser.add_argument("--pr-title", help="Override the PR title (default derives from --incident-titles)")
    apply_patch_parser.add_argument(
        "--commit-message", help="Override the commit message (default derives from --incident-titles)"
    )
    apply_patch_parser.set_defaults(func=cmd_apply_patch)

    from agent_monitoring.packet_types import PACKET_TYPES

    admit_packet_parser = subparsers.add_parser(
        "admit-packet",
        help=(
            "Admission-check a signed input packet before a gated agent runs (unit D11, "
            "ADR 0101 §3). Deterministic, no LLM call. The shared entry point the "
            "claude_plugin native skills reach so both execution paths run the one "
            "validation function. Fails closed — no skip/force/offline flag."
        ),
    )
    admit_packet_parser.add_argument(
        "--packet-id",
        help="Id of the signed packet that admits this run (single-type door; needs --expected-type)",
    )
    admit_packet_parser.add_argument(
        "--expected-type",
        choices=sorted(PACKET_TYPES),
        help="The packet type this agent consumes (ADR 0099 §3); paired with --packet-id",
    )
    admit_packet_parser.add_argument(
        "--dossier-id",
        help=(
            "Admit the dossier's WHOLE ratified required set in one call (unit D13, "
            "ADR 0103 §1). Mutually exclusive with --packet-id/--expected-type. Refuses "
            "on the first type that fails; no ratified set ⇒ refuse, empty set ⇒ proceed."
        ),
    )
    admit_packet_parser.add_argument(
        "--org-id", help="This run's org id — checked against the packet's tenant_id when given"
    )
    admit_packet_parser.add_argument(
        "--repo-connection-id",
        help="This run's repo connection id — checked against the packet's repo_connection_ids when given",
    )
    admit_packet_parser.add_argument(
        "--approval-id",
        help="The feature_spec_build approval of this packet (from ready-work); its task file goes into "
        "the work file (spec phase-b/93 VD5). Without it the task-file heading says 'not fetched'.",
    )
    admit_packet_parser.add_argument(
        "--print", action="store_true",
        help="Print the work file's path (.sdlc-agent/work/<packet_id>.md) on its own line",
    )
    admit_packet_parser.set_defaults(func=cmd_admit_packet)

    submit_plan_parser = subparsers.add_parser(
        "submit-plan",
        help=(
            "Submit a natively-drafted plan (feature-planning skill's Spec Plan/Task "
            "File) to the hosted app (unit R19, ADR 0152 §3). Requires "
            "AGENT_PLATFORM_PAT — there is no local-database fallback for this path."
        ),
    )
    submit_plan_parser.add_argument("--spec-file", required=True, help="Path to the drafted spec.md")
    submit_plan_parser.add_argument("--task-file", required=True, help="Path to the drafted task.md")
    submit_plan_parser.add_argument("--summary", required=True, help="One-line summary of the feature")
    submit_plan_parser.add_argument(
        "--submission-key", required=True,
        help="Caller-chosen idempotency key — a repeat with the same key returns the same ids",
    )
    submit_plan_parser.add_argument(
        "--dossier-id",
        help=(
            "This plan's Feature Dossier — required: a natively-drafted plan has no run "
            "record of its own, so the dossier is the only subject this path can name"
        ),
    )
    submit_plan_parser.add_argument("--repo-connection-id", help="This plan's hosted repo connection, if any")
    submit_plan_parser.add_argument(
        "--supersedes-packet-id",
        help="Id of the 'feature_spec' packet this resubmission supersedes (a plan the Tech Lead sent back)",
    )
    submit_plan_parser.set_defaults(func=cmd_submit_plan)

    ready_work_parser = subparsers.add_parser(
        "ready-work",
        help=(
            "Print the work ready for the calling person — signed plans, sent-back "
            "plans, approved fixes, and questions awaiting an answer (unit R19, "
            "ADR 0152 §5). Requires AGENT_PLATFORM_PAT."
        ),
    )
    ready_work_parser.set_defaults(func=cmd_ready_work)

    ask_parser = subparsers.add_parser(
        "ask",
        help=(
            "Ask a product or business question mid-build (unit U19, ADR 0204 §3). "
            "The question blocks that piece of work until a person answers; the answer "
            "shows up in 'ready-work' under answered_questions. Requires AGENT_PLATFORM_PAT."
        ),
    )
    ask_parser.add_argument("--dossier-id", required=True, help="The feature dossier the question is about")
    ask_parser.add_argument("--stage", default="build", help="The asking stage (default: build)")
    ask_parser.add_argument(
        "--question", action="append", required=True,
        help='"[persona|kind] question text" — repeat for several questions',
    )
    ask_parser.set_defaults(func=cmd_ask)

    report_run_parser = subparsers.add_parser(
        "report-run",
        help="Report an already-completed native-skill run to the hosted backend "
        "(phase-b/13; fail-open + local spool; needs AGENT_PLATFORM_API_URL + AGENT_PLATFORM_PAT)",
    )
    report_run_parser.add_argument(
        "--action",
        help="change-impact | code-correction | feature-build | incident-learning "
        "(required unless --flush-only)",
    )
    report_run_parser.add_argument(
        "--repo", help="Repo name (not a path/URL); defaults to the --repo-path directory name"
    )
    report_run_parser.add_argument(
        "--repo-path", default=".",
        help="Only used to default --repo to the checkout's directory name (no identity is resolved from it)",
    )
    report_run_parser.add_argument("--pr", type=int, default=0, help="PR number the run produced (0 if none)")
    report_run_parser.add_argument(
        "--status", choices=["succeeded", "failed", "pending_approval"],
        help="Terminal state only (required unless --flush-only)",
    )
    report_run_parser.add_argument(
        "--started-at",
        help="ISO 8601 timestamp captured when the skill began (required unless --flush-only)",
    )
    report_run_parser.add_argument("--completed-at", help="ISO 8601 timestamp (default: now, UTC)")
    report_run_parser.add_argument("--report-file", help="Path to the Markdown report the skill wrote")
    report_run_parser.add_argument("--error", help="Failure detail (present iff --status failed)")
    report_run_parser.add_argument(
        "--context-file",
        help="Path to the agent-cli context / plan-context JSON — sent as context_snapshot",
    )
    report_run_parser.add_argument(
        "--dossier-id",
        help="The Feature Dossier this run was admitted against at Step 0 (unit D14, ADR 0107 §1). Optional.",
    )
    report_run_parser.add_argument(
        "--packet-id",
        help="The packet this run was admitted against at Step 0 (unit D14, ADR 0107 §1). Optional.",
    )
    report_run_parser.add_argument(
        "--build-record",
        help="Path to the build record JSON object (spec phase-b/93 VD3/VD7) — the developer's tech "
        "answers, each evidence result and what changed. Sent as build_record; feature-build only.",
    )
    report_run_parser.add_argument(
        "--flush-only", action="store_true",
        help="Attempt a spool flush and post nothing (manual recovery)",
    )
    report_run_parser.set_defaults(func=cmd_report_run)

    report_baseline_parser = subparsers.add_parser(
        "report-baseline",
        help="Report one derived arc42 baseline section to the hosted backend "
        "(unit D1, ADR 0047; fail-open + local spool; needs AGENT_PLATFORM_API_URL + AGENT_PLATFORM_PAT)",
    )
    report_baseline_parser.add_argument(
        "--repo-connection-id", help="The hosted repo connection this baseline belongs to (required unless --flush-only)"
    )
    report_baseline_parser.add_argument(
        "--arc42-section", help='arc42 section number, e.g. "01" (required unless --flush-only)'
    )
    report_baseline_parser.add_argument("--text", help="The derived section prose (or use --text-file)")
    report_baseline_parser.add_argument("--text-file", help="Path to a file holding the derived section prose")
    report_baseline_parser.add_argument("--produced-by", help="Drafting agent(s), e.g. product-understanding")
    report_baseline_parser.add_argument(
        "--input-digest",
        help="sha256(canonical_json(input_document) + prompt_version) — the input-gate (ADR 0048); "
        "a stored-digest match makes the upsert a no-op",
    )
    report_baseline_parser.add_argument(
        "--flush-only", action="store_true",
        help="Attempt a spool flush and post nothing (manual recovery)",
    )
    report_baseline_parser.set_defaults(func=cmd_report_baseline)

    report_docs_mirror_parser = subparsers.add_parser(
        "report-docs-mirror",
        help="Report the current documentation file set for one repo connection to the hosted "
        "backend (unit D7, ADR 0075; fail-open + local spool; needs AGENT_PLATFORM_API_URL + AGENT_PLATFORM_PAT)",
    )
    report_docs_mirror_parser.add_argument(
        "--repo-connection-id", help="The hosted repo connection this mirror belongs to (required unless --flush-only)"
    )
    report_docs_mirror_parser.add_argument(
        "--files-json",
        help='Path to a JSON file: [{"path": ..., "text": ...}, ...] — the complete current '
        "file set (required unless --flush-only)",
    )
    report_docs_mirror_parser.add_argument(
        "--flush-only", action="store_true",
        help="Attempt a spool flush and post nothing (manual recovery)",
    )
    report_docs_mirror_parser.set_defaults(func=cmd_report_docs_mirror)

    propose_guardrail_parser = subparsers.add_parser(
        "propose-guardrail",
        help="Persist a candidate constitution rule (authored natively by the calling "
        "session) as a policy_guardrail approval (no LLM call)",
    )
    propose_guardrail_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    propose_guardrail_parser.add_argument(
        "--category", required=True, choices=["always_do", "ask_first", "never_do"], help="Rule category"
    )
    propose_guardrail_parser.add_argument("--rule-text", required=True, help="The rule text itself")
    propose_guardrail_parser.add_argument(
        "--source-incident", required=True, help="Path or identifier of the postmortem this rule came from"
    )
    propose_guardrail_parser.add_argument(
        "--implicated-files", nargs="*", default=[], help="Repo-relative files the incident implicated"
    )
    propose_guardrail_parser.add_argument("--rationale", help="Why this rule follows from the incident")
    propose_guardrail_parser.add_argument(
        "--rules-path",
        default="",
        help="Unused since ADR 0097 §1 (the writer no longer touches the working tree); "
        "kept for compatibility with older invocations",
    )
    propose_guardrail_parser.add_argument(
        "--org-id", help="Org this candidate's run is scoped to (unit D9, ADR 0097 §1) — omit for local/standalone use"
    )
    propose_guardrail_parser.add_argument(
        "--connection-id",
        help="repo_connection this incident came from — required for the approval to be "
        "writable (ADR 0097 §1 appends to that connection's hosted repo profile); omit "
        "only for standalone/local use where the approval will resolve write_failed",
    )
    propose_guardrail_parser.set_defaults(func=cmd_propose_guardrail)

    sync_docs_parser = subparsers.add_parser(
        "sync-docs",
        help="Sync Confluence/Notion pages into local markdown (constitution/docs/) for Product Understanding to read",
    )
    sync_docs_parser.add_argument("--source", required=True, choices=["confluence", "notion"])
    sync_docs_parser.add_argument("--page-id", nargs="+", help="Page ID(s) to sync")
    sync_docs_parser.add_argument(
        "--space-key", help="Confluence space key to sync all pages from (confluence only, ignored for notion)"
    )
    sync_docs_parser.add_argument("--limit", type=int, default=50, help="Max pages when using --space-key")
    sync_docs_parser.add_argument("--repo-path", default=".", help="Repo root --output-dir is relative to")
    sync_docs_parser.add_argument(
        "--output-dir", default="constitution/docs", help="Where to write synced markdown files"
    )
    sync_docs_parser.set_defaults(func=cmd_sync_docs)

    index_docs_parser = subparsers.add_parser(
        "index-docs",
        help="Build the Docs<->Code Bridge Index (Phase C) linking doc sections to the files they discuss",
    )
    index_docs_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    index_docs_parser.add_argument(
        "--db-path", help="Path to the bridge SQLite file (default: <repo-path>/.agent-docs-bridge.db)"
    )
    index_docs_parser.set_defaults(func=cmd_index_docs)

    materialize_digests_parser = subparsers.add_parser(
        "materialize-session-digests",
        help="Project an org's closed-session digests (Phase D spec 09) onto session-digests/ and re-index the bridge",
    )
    materialize_digests_parser.add_argument("--repo-path", default=".", help="Path to target repository")
    materialize_digests_parser.add_argument("--org-id", required=True, help="Org whose session digests to materialize")
    materialize_digests_parser.add_argument(
        "--db-path", help="Path to the bridge SQLite file (default: <repo-path>/.agent-docs-bridge.db)"
    )
    materialize_digests_parser.set_defaults(func=cmd_materialize_session_digests)

    write_session_digest_parser = subparsers.add_parser(
        "write-session-digest",
        help="Stage 2 of the session digest (Phase D spec 09 task 03): input-gated LLM re-draft for one closed session",
    )
    write_session_digest_parser.add_argument("--session-id", required=True, help="sessions.id to re-draft")
    write_session_digest_parser.add_argument("--org-id", required=True, help="Org owning the session")
    write_session_digest_parser.add_argument(
        "--repo-path", help="Repo root for re-indexing (default: $AGENT_REPO_ROOT)"
    )
    write_session_digest_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator; unused here)"
    )
    write_session_digest_parser.set_defaults(func=cmd_write_session_digest)

    auto_persona_parser = subparsers.add_parser(
        "auto-persona-decision",
        help="unit S6: resolve a covered dossier gate from a model recommendation under an admin's standing auto delegation (ADR 0053)",
    )
    auto_persona_parser.add_argument("--dossier-id", required=True, help="Feature Dossier the gate belongs to")
    auto_persona_parser.add_argument(
        "--persona", required=True,
        choices=["business_stakeholder", "product_manager", "qa_test_owner"],
        help="The persona slot on auto",
    )
    auto_persona_parser.add_argument("--org-id", required=True, help="Org owning the dossier")
    auto_persona_parser.add_argument("--approval-id", required=True, help="The pending approvals row to resolve")
    auto_persona_parser.add_argument("--initiated-by", default=None, help="Set by the orchestrator; unused")
    auto_persona_parser.set_defaults(func=cmd_auto_persona_decision)

    resign_pick_parser = subparsers.add_parser(
        "resign-pick",
        help="spec phase-b/82: after an answered question about an already-signed stage, name who signs again (ADR 0220 §3)",
    )
    resign_pick_parser.add_argument("--dossier-id", required=True, help="Feature Dossier the question belongs to")
    resign_pick_parser.add_argument("--org-id", required=True, help="Org owning the dossier")
    resign_pick_parser.add_argument(
        "--stage", required=True, choices=["analysis", "design", "verification"], help="The stage to re-sign",
    )
    resign_pick_parser.add_argument("--question-approval-id", required=True, help="The answered planning_question")
    resign_pick_parser.add_argument("--initiated-by", default=None, help="Set by the orchestrator; unused")
    resign_pick_parser.set_defaults(func=cmd_resign_pick)

    eval_parser = subparsers.add_parser(
        "eval", help="Replay fixture diffs through Change Impact Analysis; diff vs. saved-good output"
    )
    eval_parser.add_argument(
        "--cases-dir", default="tests/fixtures/eval_cases", help="Directory of eval fixture cases"
    )
    eval_parser.set_defaults(func=cmd_eval)

    enqueue_parser = subparsers.add_parser(
        "enqueue",
        help="Submit a job to the Orchestrator v1 queue (Orchestrator v1: agent_core/orchestrator.py)",
    )
    enqueue_parser.add_argument("action", help="agent-cli subcommand to run, e.g. impact, plan, build, review")
    enqueue_parser.add_argument(
        "argv",
        nargs=argparse.REMAINDER,
        help="Everything after ACTION is passed through verbatim to `agent-cli ACTION` when the job runs, "
        "e.g. `agent-cli enqueue impact --local --repo-path /path/to/repo`",
    )
    enqueue_parser.add_argument("--tenant-id", default="local", help="Tenant id for concurrency-limit grouping (default: local)")
    enqueue_parser.add_argument("--priority", type=int, default=0, help="Higher runs first among eligible queued jobs (default: 0)")
    enqueue_parser.add_argument("--timeout-seconds", type=int, default=1800, help="Hard wall-clock budget before the job is killed (default: 1800)")
    enqueue_parser.set_defaults(func=cmd_enqueue)

    reindex_push_parser = subparsers.add_parser(
        "reindex-push",
        help="Worker command: fan a GitHub push out to per-connection onboard-repo reindex jobs (unit R3 / ADR 0059)",
    )
    reindex_push_parser.add_argument("--repo-full-name", required=True, help="owner/repo of the pushed repository")
    reindex_push_parser.add_argument("--initiated-by", default=None, help="Set by the orchestrator; unused")
    reindex_push_parser.set_defaults(func=cmd_reindex_push)

    compile_skills_parser = subparsers.add_parser(
        "compile-skills",
        help="Job entry point: distil a terminal close into wiki page 6 + the per-agent skills (unit D18 / ADR 0112 §4)",
    )
    compile_skills_parser.add_argument("--tenant", required=True, help="org_id ≡ tenant_id whose wiki to compile")
    compile_skills_parser.add_argument("--work-kind", required=True, help="the ADR 0104 work kind whose learned page to refresh")
    compile_skills_parser.add_argument(
        "--initiated-by", help="Actor who started this run (set by the job orchestrator)"
    )
    compile_skills_parser.set_defaults(func=cmd_compile_skills)

    jobs_parser = subparsers.add_parser("jobs", help="List/inspect/pause/resume/cancel jobs in the Orchestrator v1 queue")
    jobs_subparsers = jobs_parser.add_subparsers(dest="jobs_action", required=True)

    jobs_list_parser = jobs_subparsers.add_parser("list", help="List jobs")
    jobs_list_parser.add_argument("--status", help="Filter by status (queued/running/paused/succeeded/failed/timed_out/cancelled)")
    jobs_list_parser.add_argument("--tenant-id", default="local", help="Tenant id to list jobs for (default: local)")

    jobs_show_parser = jobs_subparsers.add_parser("show", help="Show full job details as JSON")
    jobs_show_parser.add_argument("job_id")
    jobs_show_parser.add_argument("--tenant-id", default="local", help="Tenant id the job belongs to (default: local)")

    jobs_pause_parser = jobs_subparsers.add_parser("pause", help="Pause a still-queued job")
    jobs_pause_parser.add_argument("job_id")
    jobs_pause_parser.add_argument("--tenant-id", default="local", help="Tenant id the job belongs to (default: local)")

    jobs_resume_parser = jobs_subparsers.add_parser("resume", help="Resume a paused job")
    jobs_resume_parser.add_argument("job_id")
    jobs_resume_parser.add_argument("--tenant-id", default="local", help="Tenant id the job belongs to (default: local)")

    jobs_cancel_parser = jobs_subparsers.add_parser("cancel", help="Cancel a queued/paused job, or terminate a running one")
    jobs_cancel_parser.add_argument("job_id")
    jobs_cancel_parser.add_argument("--tenant-id", default="local", help="Tenant id the job belongs to (default: local)")

    jobs_parser.set_defaults(func=cmd_jobs)

    schedules_parser = subparsers.add_parser(
        "schedules", help="List/inspect/add/remove/enable/disable schedules for the Scheduled Audit Runner"
    )
    schedules_subparsers = schedules_parser.add_subparsers(dest="schedules_action", required=True)

    schedules_list_parser = schedules_subparsers.add_parser("list", help="List schedules")
    schedules_list_parser.add_argument("--tenant-id", default="local", help="Tenant id to list schedules for (default: local)")
    schedules_list_parser.add_argument("--enabled-only", action="store_true", help="Only show enabled schedules")

    schedules_show_parser = schedules_subparsers.add_parser("show", help="Show full schedule details as JSON")
    schedules_show_parser.add_argument("schedule_id")

    schedules_add_parser = schedules_subparsers.add_parser("add", help="Create a schedule")
    schedules_add_parser.add_argument("name", help="Human-readable schedule name")
    schedules_add_parser.add_argument("cron", help="Cron expression, e.g. '0 6 * * *'")
    schedules_add_parser.add_argument("action", help="agent-cli subcommand to run, e.g. impact, plan, build, review")
    schedules_add_parser.add_argument(
        "argv",
        nargs=argparse.REMAINDER,
        help="Everything after ACTION is passed through verbatim to `agent-cli ACTION` when the schedule fires, "
        "e.g. `agent-cli schedules add nightly-impact '0 6 * * *' impact --local --repo-path /path/to/repo`",
    )
    schedules_add_parser.add_argument("--tenant-id", default="local", help="Tenant id for concurrency-limit grouping (default: local)")
    schedules_add_parser.add_argument("--overlap-policy", default="skip", choices=["skip", "queue", "cancel_previous"], help="Behavior when the previous run is still queued/running (default: skip)")
    schedules_add_parser.add_argument("--timeout-seconds", type=int, default=1800, help="Hard wall-clock budget before a fired job is killed (default: 1800)")
    schedules_add_parser.add_argument("--disabled", action="store_true", help="Create the schedule disabled")

    schedules_remove_parser = schedules_subparsers.add_parser("remove", help="Delete a schedule")
    schedules_remove_parser.add_argument("schedule_id")

    schedules_enable_parser = schedules_subparsers.add_parser("enable", help="Enable a schedule")
    schedules_enable_parser.add_argument("schedule_id")

    schedules_disable_parser = schedules_subparsers.add_parser("disable", help="Disable a schedule")
    schedules_disable_parser.add_argument("schedule_id")

    schedules_parser.set_defaults(func=cmd_schedules)

    worker_parser = subparsers.add_parser(
        "worker", help="Run the Orchestrator v1 job dispatcher headlessly (no HTTP API — see also `agent-cli serve`)"
    )
    worker_parser.add_argument("--max-workers", type=int, default=2, help="Global concurrency limit (default: 2)")
    worker_parser.add_argument("--max-per-tenant", type=int, default=1, help="Per-tenant concurrency cap (default: 1)")
    worker_parser.add_argument(
        "--agent-cli-command", default="agent-cli", help="Command used to invoke agent-cli for each job (default: agent-cli)"
    )
    worker_parser.add_argument(
        "--no-scheduler", action="store_true",
        help="Don't also start the Scheduled Audit Runner's SchedulerLoop (Phase 4 spec 03) alongside the job worker",
    )
    worker_parser.set_defaults(func=cmd_worker)

    serve_parser = subparsers.add_parser(
        "serve", help="Launch the local Agent Monitoring Platform UI/API (needs `uv sync --extra monitoring`)"
    )
    serve_parser.add_argument("--port", type=int, default=8000, help="Port to bind (default: 8000)")
    serve_parser.set_defaults(func=cmd_serve)

    doctor_parser = subparsers.add_parser(
        "doctor",
        help="Preflight-check a runtime install: report missing prerequisites (codebase-memory-mcp, AGENT_PLATFORM_* env, onboarded repo) — unit R2 / ADR 0052",
    )
    doctor_parser.add_argument(
        "--repo-path",
        help="Target repo to check for onboarding (codebase-map.json present); omit to skip that check",
    )
    doctor_parser.set_defaults(func=cmd_doctor)

    package_webhook_parser = subparsers.add_parser(
        "package-webhook",
        help="Emit a per-cloud deploy bundle for the inbound webhook catcher from "
        "cloud_deployment/webhook-bundle.json (unit R1 / spec phase-b/19; deterministic, no LLM/network)",
    )
    package_webhook_parser.add_argument(
        "--cloud", required=True, choices=["azure", "gcp", "aws"], help="Target cloud"
    )
    package_webhook_parser.add_argument("--out", required=True, help="Output directory for the bundle")
    package_webhook_parser.add_argument(
        "--ref", help="agent-platform release tag to pin (default: the manifest's agent_platform_ref)"
    )
    package_webhook_parser.add_argument(
        "--manifest", help="Path to webhook-bundle.json (default: located from the repo layout)"
    )
    package_webhook_parser.set_defaults(func=cmd_package_webhook)

    logdigest_parser = subparsers.add_parser(
        "logdigest",
        help="One-shot: merge live log file(s) and an App Insights window into one timestamp-sorted "
        "JSONL digest (unit A12 / spec phase-3/10; read-only, never polls)",
    )
    logdigest_parser.add_argument("--file", action="append", help="Log file to read (repeatable)")
    logdigest_parser.add_argument(
        "--since", help="ISO window start; file records are filtered only when --since and --until are both given"
    )
    logdigest_parser.add_argument("--until", help="ISO window end (default for the cloud query: now)")
    logdigest_parser.add_argument(
        "--window", default="30m",
        help="Cloud query window ending at --until/now when --since is absent, e.g. 30m, 2h (default: 30m); never filters files",
    )
    logdigest_parser.add_argument(
        "--provider", help="Cloud half: azure (App Insights, or --platform-logs), aws (--log-group) or gcp; runs on your own cloud sign-in; omit for a file-only digest"
    )
    logdigest_parser.add_argument("--workspace-id", help="Log Analytics workspace id (App Insights) for --provider azure")
    logdigest_parser.add_argument("--correlation-id", help="Keep only App Insights rows whose OperationId contains this")
    logdigest_parser.add_argument("--platform-logs", action="store_true", help="With --provider azure: read the workspace's platform log tables instead of App Insights")
    logdigest_parser.add_argument("--log-group", help="CloudWatch Logs log group for --provider aws")
    logdigest_parser.add_argument("--region", help="AWS region for --provider aws (default: your AWS configuration)")
    logdigest_parser.add_argument("--project", help="Google Cloud project for --provider gcp (default: your gcloud default)")
    logdigest_parser.add_argument("--org-id", default="local", help="Org owning the product's signal memory (with --product-id)")
    logdigest_parser.add_argument("--product-id", help="Product whose known-noise memory and log profile this digest reads and updates; omit for the plain digest")
    logdigest_parser.add_argument("--max-rows", type=int, default=200, help="App Insights row cap (default: 200, max 1000)")
    logdigest_parser.add_argument("--out", help="Output JSONL path (default: ./logdigest-<UTCtimestamp>.jsonl)")
    logdigest_parser.add_argument(
        "--all", action="store_true",
        help="Keep every level (default: warning, error, critical and unparseable lines only; App Insights "
        "returns exceptions, failed requests and warning+ traces). A <out>.md summary is always written",
    )
    logdigest_parser.set_defaults(func=cmd_logdigest)

    proddb_parser = subparsers.add_parser(
        "proddb",
        help="One-shot: download a read-only snapshot of the hosted app's production SQLite "
        "database over Kudu and write a data-quality digest (row counts, NULLs, brain checks) "
        "as one JSONL file plus an always-written `.md` summary. Reads with your own `az login` "
        "(nothing stored, nothing written back); cold starts can make the fetch take a minute",
    )
    proddb_parser.add_argument(
        "--app", default="vyomgrid-dashboard", help="App Service name (default: vyomgrid-dashboard)"
    )
    proddb_parser.add_argument(
        "--resource-group", default="rg-vyomgrid-prod", help="App Service resource group (default: rg-vyomgrid-prod)"
    )
    proddb_parser.add_argument(
        "--db-path", default="data/agent_monitoring.db",
        help="DB file path relative to the app's /home mount (default: data/agent_monitoring.db)"
    )
    proddb_parser.add_argument(
        "--keep-db", help="Where to keep the downloaded read-only snapshot (default: ./proddb-<UTCtimestamp>.db)"
    )
    proddb_parser.add_argument(
        "--out", help="Output JSONL path (default: ./proddb-<UTCtimestamp>.jsonl); the `.md` summary sits beside it"
    )
    proddb_parser.set_defaults(func=cmd_proddb)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    return args.func(args)
