"""agent-cli proddb: one-shot read-only data-quality digest of the hosted web app's
production SQLite database, downloaded over the App Service Kudu/SCM VFS, so a coding-agent
session can review what the product brain and repo docs actually stored.

The local-diagnostic twin of `logdigest` (unit A12): runs on a developer laptop, reads with
the signed-in person's own Azure RBAC (SCM publishing credentials come from the `az` CLI at
run time, ADR 0126's posture — nothing is stored, nothing is committed), and is read-only by
construction (the DB is downloaded as a point-in-time snapshot and opened `?mode=ro`; nothing
is ever written back). One-shot by construction (ADR 0068): fetch, digest, exit — no follow,
no schedule.

Kudu facts this module encodes (see the 2026-09-18 deployment-ledger entry): the SCM
container cold-starts on the first request after idle (~46 s, hence the long timeout); the
VFS root is already `/home`, so `/api/vfs/data/agent_monitoring.db` is `/home/data/…`; and
`/api/command` runs no shell — which is why this module uses the VFS download + local-SQL
path instead of remote command execution."""
import argparse
import base64
import json
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

# The cold start makes the first request slow; every later one is sub-second.
_HTTP_TIMEOUT_S = 180
_SQLITE_HEADER = b"SQLite format 3\x00"

# Tables the digest warns about when empty, each with the flow that produces its rows —
# an empty row here means that flow has not run yet, NOT that Product Understanding
# failed: understanding's own outputs (product_profiles, answers, baseline_sections,
# doc_mirror_files) populate while the downstream work-object layers stay empty.
_TABLE_PRODUCERS = {
    "dossiers": "`open-dossier` (the Feature Dossier flow)",
    "packets": "a packet producer (`infra-audit --cloud`, a plan submission)",
    "wiki_pages": "`compile-skills` (unit D18)",
    "sessions": "an agent run (change-impact / code-correction / …)",
    "runs": "an agent run",
    "product_blocks": "`import-product` (unit D8)",
    "product_seams": "`import-product` (unit D8)",
    "baseline_sections": "onboarding / understand-product's deriver",
    "doc_mirror_files": "onboarding",
    "product_profiles": "onboarding / understand-product",
    "product_profile_answers": "the interview / understand-product",
    "product_questions": "understand-product's interview",
    "repo_connections": "Settings → Repos",
    "jobs": "any job submission",
    "org_members": "an org admin",
}


def _scm_credentials(resource_group: str, app_name: str) -> tuple:
    """The app's SCM basic-auth pair, read from the `az` CLI at run time — never stored."""
    try:
        proc = subprocess.run(
            ["az", "webapp", "deployment", "list-publishing-credentials",
             "-g", resource_group, "-n", app_name, "-o", "json"],
            capture_output=True, text=True, timeout=60,
        )
    except FileNotFoundError:
        raise RuntimeError(
            "the Azure CLI (`az`) is not installed — install it, then run `az login`"
        )
    if proc.returncode != 0:
        text = (proc.stderr or proc.stdout).strip().splitlines()
        tail = text[-1] if text else proc.returncode
        if "az login" in (proc.stderr or "") or "AADSTS" in (proc.stderr or ""):
            raise RuntimeError(f"the Azure CLI is not signed in — run `az login`. ({tail})")
        raise RuntimeError(f"az could not read the publishing credentials: {tail}")
    try:
        creds = json.loads(proc.stdout)
        return creds["publishingUserName"], creds["publishingPassword"]
    except (ValueError, KeyError) as exc:
        raise RuntimeError(f"unexpected az output reading publishing credentials: {exc}")


def _vfs_get(app_name: str, user: str, password: str, vfs_path: str) -> bytes:
    """GET one file from the app's Kudu VFS (root is /home, so vfs_path is relative to it)."""
    url = f"https://{app_name}.scm.azurewebsites.net/api/vfs/{vfs_path.lstrip('/')}"
    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    request = urllib.request.Request(url, headers={"Authorization": f"Basic {token}"})
    try:
        with urllib.request.urlopen(request, timeout=_HTTP_TIMEOUT_S) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read(200).decode("utf-8", "replace").strip()
        if exc.code == 404:
            raise RuntimeError(
                f"{vfs_path!r} not found on the app's /home mount (HTTP 404: {detail})"
            )
        raise RuntimeError(f"Kudu VFS read failed (HTTP {exc.code}): {detail}")


def _download_snapshot(args: argparse.Namespace) -> Path:
    """Download the prod DB to a local file and prove it is SQLite before digesting it."""
    user, password = _scm_credentials(args.resource_group, args.app)
    raw = _vfs_get(args.app, user, password, args.db_path)
    if not raw.startswith(_SQLITE_HEADER):
        raise RuntimeError(
            "the downloaded file is not a SQLite database (wrong path? got "
            f"{len(raw)} bytes starting {raw[:40]!r})"
        )
    keep = Path(args.keep_db) if args.keep_db else Path(
        f"proddb-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.db"
    )
    keep.parent.mkdir(parents=True, exist_ok=True)
    keep.write_bytes(raw)
    return keep


def _scalar(con: Any, sql: str) -> Any:
    return con.execute(sql).fetchone()[0]


def _null_scan(con: Any, table: str) -> Dict[str, int]:
    """Per-column NULL counts for one table, in one aggregate query."""
    columns = [row[1] for row in con.execute(f'PRAGMA table_info("{table}")')]
    if not columns:
        return {}
    sums = ", ".join(f'sum(CASE WHEN "{c}" IS NULL THEN 1 ELSE 0 END) AS c{i}'
                     for i, c in enumerate(columns))
    row = con.execute(f'SELECT {sums} FROM "{table}"').fetchone()
    return {c: row[i] for i, c in enumerate(columns) if row[i]}


def _digest(con: Any) -> List[Dict[str, Any]]:
    """The whole deterministic digest: findings only, one record each. No I/O."""
    findings: List[Dict[str, Any]] = []
    tables = [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
        "ORDER BY name")]

    # 1. Per-table row counts, with a NULL scan for every table (the DB is small).
    for table in tables:
        count = _scalar(con, f'SELECT count(*) FROM "{table}"')
        record: Dict[str, Any] = {"table": table, "check": "row_count", "value": count}
        nulls = _null_scan(con, table) if count else {}
        if nulls:
            record["nulls"] = nulls
        findings.append(record)

    def check(table: str, name: str, sql: str) -> None:
        findings.append({"table": table, "check": name, "value": _scalar(con, sql)})

    # 2. Named brain-quality checks. Each degrades gracefully when a column is absent —
    #    the schema is versioned independently of this tool.
    def has(table: str, column: str) -> bool:
        return any(r[1] == column for r in con.execute(f'PRAGMA table_info("{table}")'))

    if "repo_connections" in tables and has("repo_connections", "default_branch"):
        # Known defect class: connections made from the SPA never stored a default branch.
        check("repo_connections", "default_branch_missing",
              'SELECT sum(CASE WHEN default_branch IS NULL OR default_branch = "" '
              'THEN 1 ELSE 0 END) FROM repo_connections')
    if "product_profiles" in tables and has("product_profiles", "ontology_version"):
        findings.append({
            "table": "product_profiles", "check": "ontology_versions",
            "value": dict(con.execute(
                "SELECT ontology_version, count(*) FROM product_profiles GROUP BY ontology_version")),
        })
    if "product_profile_answers" in tables and has("product_profile_answers", "produced_by"):
        findings.append({
            "table": "product_profile_answers", "check": "answers_by_produced_by_status",
            "value": {f"{p}|{s}": n for p, s, n in con.execute(
                "SELECT produced_by, status, count(*) FROM product_profile_answers "
                "GROUP BY produced_by, status")},
        })
    if "baseline_sections" in tables and has("baseline_sections", "produced_by"):
        findings.append({
            "table": "baseline_sections", "check": "sections_by_produced_by",
            "value": {str(p): n for p, n in con.execute(
                "SELECT produced_by, count(*) FROM baseline_sections GROUP BY produced_by")},
        })
    if "jobs" in tables and has("jobs", "status"):
        kind_col = "kind" if has("jobs", "kind") else "action"
        findings.append({
            "table": "jobs", "check": "jobs_by_kind_status",
            "value": {f"{k}|{s}": n for k, s, n in con.execute(
                f"SELECT {kind_col}, status, count(*) FROM jobs GROUP BY {kind_col}, status")},
        })
        if has("jobs", "error"):
            id_col = "id" if has("jobs", "id") else "job_id"
            row = con.execute(f"SELECT {id_col}, error FROM jobs WHERE status = 'failed' "
                              "ORDER BY completed_at DESC LIMIT 1").fetchone()
            if row:
                findings.append({"table": "jobs", "check": "last_failed_job",
                                 "value": {"id": row[0], "error_tail": (row[1] or "")[:300]}})

    for table in tables:  # 3. Empty-table warnings: named with the flow that would fill them
        if table in _TABLE_PRODUCERS:
            count = _scalar(con, f'SELECT count(*) FROM "{table}"')
            if count == 0:
                findings.append({"table": table, "check": "empty_table", "value": 0})

    # 4. Answered questions whose answer was never persisted — an interview/store defect.
    if "product_questions" in tables and has("product_questions", "status"):
        lost = _scalar(
            con,
            "SELECT count(*) FROM product_questions WHERE status = 'answered' "
            "AND (answer_option IS NULL OR answer_option = '') "
            "AND (answer_text IS NULL OR answer_text = '')",
        )
        if lost:
            findings.append({"table": "product_questions",
                             "check": "answered_without_answer", "value": lost})
    return findings


def _write_markdown(path: Path, findings: List[Dict[str, Any]], db_path: Path) -> None:
    counts = {f["table"]: f["value"] for f in findings if f["check"] == "row_count"}
    problems = [f for f in findings if f["check"] == "empty_table"
                or (f["check"] == "default_branch_missing" and f["value"])
                or f["check"] == "answered_without_answer"]
    lines = [f"# Prod DB digest — {db_path.name}", ""]
    lines += [f"**Tables:** {len(counts)} · **Rows:** {sum(counts.values())}", ""]
    if problems:
        lines.append("## Problems")
        for f in problems:
            if f["check"] == "empty_table":
                producer = _TABLE_PRODUCERS.get(f["table"])
                suffix = f" — its producer, {producer}, has not run yet" if producer else ""
                lines.append(f"- `{f['table']}` is empty{suffix}")
            elif f["check"] == "answered_without_answer":
                lines.append(f"- `{f['table']}`: {f['value']} question(s) marked answered "
                             "with no answer recorded")
            else:
                lines.append(f"- `{f['table']}`: {f['value']} connection(s) with no default branch")
        lines.append("")
    else:
        lines += ["No empty tables, missing default branches, or lost answers.", ""]
    lines.append("## Row counts")
    for table in sorted(counts, key=lambda t: -counts[t]):
        detail = [f for f in findings if f["table"] == table and f["check"] != "row_count"]
        suffix = f" — {len(detail)} extra check(s) in the JSONL" if detail else ""
        lines.append(f"- `{table}`: {counts[table]}{suffix}")
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def cmd_proddb(args: argparse.Namespace) -> int:
    try:
        db_path = _download_snapshot(args)
    except RuntimeError as exc:
        print(f"Error: prod DB was NOT read: {exc}", file=sys.stderr)
        return 1
    import sqlite3  # stdlib; imported here so --help and argument errors need nothing

    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        findings = _digest(con)
    finally:
        con.close()

    out = Path(args.out or f"proddb-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.jsonl")
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fh:
        for record in findings:
            fh.write(json.dumps(record, default=str) + "\n")
    md_path = out.with_suffix(".md")
    _write_markdown(md_path, findings, db_path)

    print(f"Read first: {md_path}")
    print(f"Full findings: {out} ({len(findings)} records)")
    print(f"Snapshot: {db_path} (read-only copy; delete it when done)")
    return 0
