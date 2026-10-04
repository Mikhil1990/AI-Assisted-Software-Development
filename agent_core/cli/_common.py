"""Shared helpers for the `agent-cli` command modules.

`agent_core.cli` became a package on 2026-09-04 (ADR 0088) — the import path is the
seam, so `agent_core.cli:main` and `from agent_core.cli import <name>` are unchanged.
Everything here was lifted verbatim from the former single-file `agent_core/cli.py`;
a split moves lines, it does not rewrite them (ADR 0088 §4)."""
import argparse
import json
import logging
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import List, Optional, Tuple

from agent_core.models.tenant import (
    AwsEnvironment,
    AzureEnvironment,
    GcpEnvironment,
    TenantEnvironment,
)
from agent_monitoring import db as monitoring_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger("agent_core.cli")


# `agent-cli plan --ticket-key ...` appends this marker to the task file it writes so a
# later `agent-cli build --task-file ...` can carry the ticket key/url through to the PR
# without a second manual flag (phase-2/03 task 03, Verified Decision D6).
TICKET_MARKER_PREFIX = "<!-- agent-platform:ticket "
_TICKET_MARKER_RE = re.compile(r"<!-- agent-platform:ticket key=(?P<key>\S*) url=(?P<url>\S*) -->")


def _extract_ticket_marker(task_file_content: str) -> Tuple[str, str]:
    """Pull the (ticket_key, ticket_url) `agent-cli plan` embedded in a task file, if
    any. Returns ("", "") when the task file wasn't produced from a ticket-triggered
    plan run."""
    match = _TICKET_MARKER_RE.search(task_file_content)
    if not match:
        return "", ""
    return match.group("key"), match.group("url")


def _resolve_initiated_by(args: argparse.Namespace, repo_root: Path) -> str:
    """The actor who started this run. `--initiated-by` (set by the job orchestrator from
    `jobs.initiated_by`, itself captured once at `POST /api/jobs`) wins verbatim when
    present — a direct CLI invocation with no orchestrator behind it never had that flag
    set, so it resolves the local git identity itself (D1), falling back to the literal
    "unknown". This must never look up "the current user" mid-run for any other reason —
    that would give a different answer on a resumed run and couple this module to the
    hosted platform (spec-plan.md's boundary-capture invariant)."""
    given = getattr(args, "initiated_by", None)
    if given:
        return given
    code, out, _err = run_command(["git", "config", "user.email"], cwd=repo_root)
    email = out.strip() if code == 0 else ""
    return email or "unknown"


def run_command(cmd: List[str], cwd: Path) -> Tuple[int, str, str]:
    try:
        res = subprocess.run(
            cmd, cwd=str(cwd), capture_output=True, text=True, check=False
        )
        return res.returncode, res.stdout, res.stderr
    except Exception as e:
        return -1, "", str(e)


def _write_report(report: str, output_path: Path, repo_root: Path) -> None:
    if not output_path.is_absolute():
        output_path = repo_root / output_path
    output_path.write_text(report, encoding="utf-8")
    print(f"\nReport successfully saved to {output_path}")


def _tenant_env_for_cloud(cloud: str, args: argparse.Namespace) -> TenantEnvironment:
    """Build a `TenantEnvironment` for a `--cloud` inventory read. Credentials still resolve
    only through `SecretResolver` + `TenantEnvironment` inside the adapter (spec phase-b/21
    VD3) — this only carries the binding (subscription/region/project)."""
    region = getattr(args, "region", None)
    if cloud == "azure":
        return TenantEnvironment(
            tenant_id="local",
            cloud_provider="azure",
            azure=AzureEnvironment(
                subscription_id=args.subscription_id,
                resource_group=args.resource_group,
                key_vault_uri=args.key_vault_uri,
                region=region,
            ),
        )
    if cloud == "aws":
        return TenantEnvironment(
            tenant_id="local", cloud_provider="aws", aws=AwsEnvironment(region=region)
        )
    return TenantEnvironment(
        tenant_id="local", cloud_provider="gcp", gcp=GcpEnvironment(region=region)
    )


def _tenant_env_from_grant(org_id: str, grant: dict) -> TenantEnvironment:
    """The hosted counterpart of `_tenant_env_for_cloud` (unit R20, ADR 0173 §2, Review
    Note 2): the binding comes from the org's **stored** grant row, never CLI args.
    `tenant_id=org_id` is what the per-cloud read passes to `resolve_cloud_credential`, so
    the federated credential resolves through the ADR 0079 seam for this org. Azure takes
    the grant's subscription + resource group; AWS its regions resolve inside the adapter
    from the same grant; GCP its project from the grant's service account
    (`gcp_project_hint`)."""
    cloud = grant["cloud"]
    if cloud == "azure":
        return TenantEnvironment(
            tenant_id=org_id,
            cloud_provider="azure",
            azure=AzureEnvironment(
                subscription_id=(grant.get("azure_subscription_id") or "").strip() or None,
                resource_group=(grant.get("azure_resource_group") or "").strip() or None,
            ),
        )
    if cloud == "aws":
        return TenantEnvironment(tenant_id=org_id, cloud_provider="aws", aws=AwsEnvironment())
    from agent_core.cloud_credentials.gcp import gcp_project_hint

    return TenantEnvironment(
        tenant_id=org_id,
        cloud_provider="gcp",
        gcp=GcpEnvironment(secret_manager_project=gcp_project_hint(grant) or None),
    )


def _git_repo_slug(repo_root: Path) -> Optional[str]:
    """`owner/repo` parsed from `remote.origin.url`, or None."""
    code, out, _ = run_command(["git", "config", "--get", "remote.origin.url"], cwd=repo_root)
    if code != 0 or not out.strip():
        return None
    url = out.strip().removesuffix(".git")
    m = re.search(r"[:/]([^/:]+/[^/:]+)$", url)
    return m.group(1) if m else None


SPOOL_PATH = Path.home() / ".agent-platform" / "spool" / "runs.jsonl"
# Sibling spool for `agent-cli report-baseline` (unit D1, ADR 0047) — same directory and
# same fail-open discipline as the runs spool, a separate file so the two flushers stay
# independent (each posts to its own endpoint).
BASELINE_SPOOL_PATH = Path.home() / ".agent-platform" / "spool" / "baseline.jsonl"
# Sibling spool for the onboarding interview (unit D6, ADR 0071, tasks/02) — same
# fail-open discipline, its own file, no second spool mechanism.
PROFILE_ANSWER_SPOOL_PATH = Path.home() / ".agent-platform" / "spool" / "profile-answers.jsonl"
# Sibling spool for `agent-cli report-docs-mirror` (unit D7, ADR 0075) — same discipline,
# its own file so the three flushers stay independent.
DOC_MIRROR_SPOOL_PATH = Path.home() / ".agent-platform" / "spool" / "docs-mirror.jsonl"
# A run record the server refused with 422 (ADR 0044 note 2026-10-04): never retried, so it
# can never block the spool; kept here for a person to read.
REJECTED_SPOOL_PATH = Path.home() / ".agent-platform" / "spool" / "runs.rejected.jsonl"
# A docs-mirror batch the server refused with 404/422 (unknown connection, bad body): never
# retried, so one stale connection id cannot block every later batch; kept for a person to read.
DOC_MIRROR_REJECTED_SPOOL_PATH = Path.home() / ".agent-platform" / "spool" / "docs-mirror.rejected.jsonl"
_SPOOL_MAX_LINES = 500
_SPOOL_MAX_BYTES = 5 * 1024 * 1024


def _spool_lines(path: Path = SPOOL_PATH) -> List[str]:
    if not path.is_file():
        return []
    return [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def _write_spool(lines: List[str], path: Path = SPOOL_PATH) -> None:
    """Replace the spool file atomically with exactly `lines` (one JSON object per line)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text("".join(ln + "\n" for ln in lines), encoding="utf-8")
    os.replace(tmp, path)


def _append_spool(body: dict, path: Path = SPOOL_PATH) -> int:
    """Append one record; if the spool exceeds the cap, drop the oldest lines to fit.
    Returns the number of records dropped."""
    lines = _spool_lines(path)
    lines.append(json.dumps(body))
    dropped = 0
    while len(lines) > 1 and (
        len(lines) > _SPOOL_MAX_LINES
        or sum(len(ln) + 1 for ln in lines) > _SPOOL_MAX_BYTES
    ):
        lines.pop(0)
        dropped += 1
    _write_spool(lines, path)
    return dropped


def _flush_spool(api_url: str, pat: str) -> Tuple[int, int, str]:
    """POST every spooled record oldest-first. Stop at the first failure, keeping that
    record and all after it. Rewrite the spool with exactly the un-sent remainder.
    A 422 is not a failure to retry: that one record moves to REJECTED_SPOOL_PATH and the
    flush continues. Returns (flushed, still_pending, error_or_empty)."""
    from agent_core.hosted_client import HostedClientError, post_run

    lines = _spool_lines()
    if not lines:
        return 0, 0, ""

    flushed = 0
    error = ""
    for line in lines:
        try:
            body = json.loads(line)
        except ValueError:
            flushed += 1  # drop an unparseable line rather than wedge the spool forever
            continue
        try:
            post_run(body, api_url=api_url, pat=pat)
        except HostedClientError as exc:
            if exc.status == 422:
                _append_spool(body, REJECTED_SPOOL_PATH)
                print(f"spooled run rejected by the server ({exc}); moved to {REJECTED_SPOOL_PATH}", file=sys.stderr)
                flushed += 1
                continue
            error = str(exc)
            break
        flushed += 1

    remainder = lines[flushed:]
    _write_spool(remainder)
    return flushed, len(remainder), error


__all__ = [
    "logger", "monitoring_db",
    "AwsEnvironment", "AzureEnvironment", "GcpEnvironment", "TenantEnvironment",
    "TICKET_MARKER_PREFIX", "_TICKET_MARKER_RE", "_extract_ticket_marker",
    "_resolve_initiated_by", "run_command", "_write_report",
    "_tenant_env_for_cloud", "_tenant_env_from_grant", "_git_repo_slug",
    "SPOOL_PATH", "REJECTED_SPOOL_PATH", "BASELINE_SPOOL_PATH", "PROFILE_ANSWER_SPOOL_PATH", "DOC_MIRROR_SPOOL_PATH", "DOC_MIRROR_REJECTED_SPOOL_PATH",
    "_SPOOL_MAX_LINES", "_SPOOL_MAX_BYTES",
    "_spool_lines", "_write_spool", "_append_spool", "_flush_spool",
]
