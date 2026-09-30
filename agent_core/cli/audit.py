"""agent-cli audit — whole-repo critical-promise audit (phase-b/46, ADR 0171)."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from agent_core.context.context_bus import ContextBus
from agent_core.agents.audit import (
    ArchitectureAuditAgent,
    PromiseExtractionAgent,
    load_extraction_prompt,
)
from agent_core.audit import (
    MAX_FINDINGS,
    CheckoutIndex,
    Promise,
    document_path,
    parse_promises,
    run_deterministic_pass,
)
from agent_core.baseline_deriver import BASELINE_SECTIONS
from agent_core.context.codebase_map import CodebaseMap
from agent_core.cli_config import build_llm_client, config_has_credentials, load_config
from agent_monitoring import db as monitoring_db
from agent_monitoring.instrumentation import finish_run_record, start_run_record

from agent_core.cli._common import *  # noqa: F401,F403 - shared helpers (ADR 0088)

KIND = "critical_promises"
CACHE_SCOPE, CACHE_KEY = "audit", "critical_promises"

_STATUS_RE = re.compile(r"^\*\*Status:\*\*\s*(.+)$", re.MULTILINE)


def _format_audit_delta(findings: List[dict], previous: object) -> str:
    """Delta view: lead with new / still broken / resolved against the previous
    `audit_reports` row of the same kind, not a full listing every time. Findings are keyed
    on their promise `id`."""
    current = {f["id"]: f for f in findings}
    if previous is None:
        return f"\n=== DELTA ===\n\nNo previous report of this kind — {len(current)} finding(s), all new."
    before = {f["id"]: f for f in json.loads(previous["findings_json"])}
    new = sorted(set(current) - set(before))
    still = sorted(set(current) & set(before))
    resolved = sorted(set(before) - set(current))
    if not new and not resolved:
        return "\n=== DELTA ===\n\nNo change since the previous report of this kind."
    lines = ["\n=== DELTA ==="]
    for title, ids, source in (("New", new, current), ("Still broken", still, current), ("Resolved", resolved, before)):
        lines.append(f"\n{title} ({len(ids)}):")
        lines.extend(f"  - {i}: {source[i]['claim']}" for i in ids) if ids else lines.append("  (none)")
    return "\n".join(lines)


def _select_documents(files: Dict[str, str]) -> List[dict]:
    """The v1 document scope (ADR 0171 §2) out of `{path: text}`: Accepted ADRs (the
    `**Status:**` line is parsed — superseded ones drop out deterministically), spec-plan
    Verified Decisions sections, and product-rules.md."""
    docs: List[dict] = []
    for path, text in sorted(files.items()):
        name = Path(path).name
        parts = Path(path).parts
        if "decisions" in parts and name.endswith(".md") and name != "README.md":
            status = _STATUS_RE.search(text)
            first = status.group(1).strip().lower() if status else ""
            if first.startswith("accepted") and "supersed" not in first:
                docs.append({"path": path, "text": text})
        elif name == "spec-plan.md":
            match = re.search(r"^## [^\n]*Verified Decisions[^\n]*\n(.*?)(?=^## |\Z)", text, re.DOTALL | re.MULTILINE)
            if match:
                docs.append({"path": path, "text": match.group(1).strip()})
        elif name == "product-rules.md":
            docs.append({"path": path, "text": text})
    return docs


def _local_files(repo_root: Path) -> Dict[str, str]:
    files: Dict[str, str] = {}
    for pattern in ("docs/decisions/*.md", "docs/constitution/specs/**/spec-plan.md", "docs/constitution/product/product-rules.md"):
        for p in repo_root.glob(pattern):
            files[p.relative_to(repo_root).as_posix()] = p.read_text(encoding="utf-8")
    return files


def _gather_documents(conn, args, repo_root: Path) -> Tuple[List[dict], List[str]]:
    """`(documents, empty_baseline_sections)`. Stored documents come from the doc mirror
    (the brain's verbatim copy), baseline text from `baseline_sections`; with no connection
    (a local `--repo-path` run) the same scope is read from the repo's own files."""
    if args.repo_connection_id:
        rows = monitoring_db.get_doc_mirror_files(conn, args.org_id, args.repo_connection_id)
        docs = _select_documents({r["file_path"]: r["text"] for r in rows})
    else:
        docs = _select_documents(_local_files(repo_root))
    stored = {}
    if args.product_id:
        stored = {
            s["arc42_section"]: (s.get("text") or "")
            for s in monitoring_db.get_baseline_sections(conn, args.org_id, args.product_id)
        }
    empty = []
    for section in sorted(BASELINE_SECTIONS):
        if stored.get(section, "").strip():
            docs.append({"path": f"baseline/{section}", "text": stored[section]})
        else:
            empty.append(section)
    return sorted(docs, key=lambda d: d["path"]), empty


def _document_digest(docs: List[dict], prompt_version: str) -> str:
    payload = json.dumps([[d["path"], d["text"]] for d in docs] + [prompt_version])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _load_promises(conn, args, docs: List[dict], repo_root: Path) -> List[Promise]:
    """Cached by the document set's content hash (VD1): unchanged documents → no
    extraction call, identical promises."""
    _, _, version = load_extraction_prompt()
    digest = _document_digest(docs, version)
    cached = monitoring_db.get_wiki_page(conn, args.org_id, CACHE_SCOPE, CACHE_KEY)
    if cached and cached.get("input_digest") == digest:
        return [Promise(**p) for p in json.loads(cached["body_md"])]
    if not docs:
        return []
    if args.dry_run:
        raise RuntimeError("no cached promise list for these documents; run without --dry-run to extract")

    config = load_config(repo_root, agent="audit_promises")
    if not config_has_credentials(config):
        raise RuntimeError("LLM API key not found in environment or config files.")
    context = ContextBus(audit_findings=docs)
    PromiseExtractionAgent(build_llm_client(config)).execute(context)
    promises, dropped = parse_promises(context.audit_narrative or "", [d["path"] for d in docs])
    logger.info(f"Extracted {len(promises)} promise(s); dropped {dropped} uncited or untyped")
    monitoring_db.upsert_wiki_page(
        conn, args.org_id, scope=CACHE_SCOPE, page_key=CACHE_KEY, origin="compiled",
        body_md=json.dumps([p.__dict__ for p in promises]), input_digest=digest,
    )
    return promises


def _resolve_findings(raw: str, result, doc_paths: set, index: CheckoutIndex) -> List[dict]:
    """Evidence rule in code (VD4): a narrated finding survives only if it names a real
    candidate, cites that candidate's document (present in the brain), and its code anchor
    is the checked anchor or a file that exists in the checkout. Everything else is dropped,
    then the cap applies."""
    try:
        items = json.loads(re.sub(r"^```(?:json)?\s*\n|```\s*$", "", raw.strip()))
    except ValueError as exc:
        raise ValueError(f"narration reply is not JSON: {exc}") from exc
    if not isinstance(items, list):
        raise ValueError("narration reply is not a JSON list")
    candidates = {v.promise.id: v for v in result.candidates}
    findings: List[dict] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        verdict = candidates.get(item.get("id"))
        anchor = str(item.get("code_anchor") or "")
        why = str(item.get("why_critical") or "").strip()
        if (
            verdict is None
            or not why
            or item.get("document") != verdict.promise.document
            or document_path(verdict.promise.document) not in doc_paths
            or not (anchor == verdict.anchor or index.has_file(anchor))
            or any(f["id"] == verdict.promise.id for f in findings)
        ):
            logger.debug("dropping finding with unresolved citation: %r", item)
            continue
        findings.append({
            "id": verdict.promise.id, "document": verdict.promise.document, "code_anchor": anchor,
            "claim": verdict.promise.claim, "why_critical": why,
        })
    return findings[:MAX_FINDINGS]


def _limits_line(empty_sections: List[str], unchecked: int) -> str:
    empty = ", ".join(empty_sections) if empty_sections else "none"
    return f"Limits: empty baseline sections: {empty} · unchecked promises: {unchecked}"


def _render_report(limits: str, findings: List[dict]) -> str:
    lines = [limits, "", "## Broken promises", ""]
    if not findings:
        lines.append("No broken promises found.")
    for n, f in enumerate(findings, 1):
        lines.append(f"{n}. **{f['claim']}** — {f['why_critical']}")
        lines.append(f"   - document: `{f['document']}` · code: `{f['code_anchor']}`")
    return "\n".join(lines)


def cmd_audit(args: argparse.Namespace) -> int:
    """Whole-repo critical-promise audit. Given `--repo-connection-id` and no `--repo-path`
    it reads the connection's own per-run clone — never `/app` (VD6, ADR 0149 §1); a bare
    `--repo-path` run (local/CI) reads that path. Standalone `agent-cli` action — no trigger,
    no schedule, nothing queued from the report (ADR 0171 §9). Its checker's method is reused on
    drafted brain sections by `agent_core/brain_claims.py` (ADR 0234, ADR 0236); that reuse is a
    separate step of setup and Re-run understanding, not a trigger for this audit."""
    if args.repo_connection_id and not args.repo_path:
        from agent_core.cli._clone import per_run_checkout

        with per_run_checkout(args.org_id, args.repo_connection_id) as clone_dir:
            return _cmd_audit_against(args, clone_dir, hosted=True)
    return _cmd_audit_against(args, Path(args.repo_path or ".").resolve(), hosted=False)


def _cmd_audit_against(args: argparse.Namespace, repo_root: Path, hosted: bool) -> int:
    repo_root = repo_root.resolve()
    map_path = repo_root / "codebase-map.json"
    if not map_path.is_file() and hosted:
        from agent_core.agents.onboarding import RepoOnboarder

        RepoOnboarder()._generate_map(repo_root, getattr(args, "scan_root", None) or "src", throwaway=True)
    if not map_path.is_file():
        print(f"Error: {map_path} not found. Generate the codebase map first.", file=sys.stderr)
        return 1

    codebase_map = CodebaseMap(map_path)
    index = CheckoutIndex(repo_root)
    org_id = args.org_id
    run_record = start_run_record(
        tenant_id=org_id, repo=repo_root.name, pr_number=0, action="audit",
        initiated_by=_resolve_initiated_by(args, repo_root),
    )
    try:
        conn = monitoring_db.get_connection()
        try:
            docs, empty_sections = _gather_documents(conn, args, repo_root)
            promises = _load_promises(conn, args, docs, repo_root)
            result = run_deterministic_pass(promises, codebase_map, index)
            limits = _limits_line(empty_sections, len(result.unchecked))

            if args.dry_run:
                print("=== DRY RUN — CRITICAL-PROMISE AUDIT ===")
                print(f"Fingerprint: {result.fingerprint}\n{limits}")
                print(f"Broken promises ({len(result.candidates)}):")
                for v in result.candidates:
                    print(f"  - {v.promise.id} {v.promise.claim} ({v.anchor})")
                finish_run_record(run_record.run_id, status="succeeded", context=ContextBus())
                return 0

            findings: List[dict] = []
            if result.candidates:
                config = load_config(repo_root, agent="audit")
                if not config_has_credentials(config):
                    raise RuntimeError("LLM API key not found in environment or config files.")
                context = ContextBus(audit_findings=[
                    {"id": v.promise.id, "document": v.promise.document, "claim": v.promise.claim,
                     "code_anchor": v.anchor} for v in result.candidates
                ])
                ArchitectureAuditAgent(build_llm_client(config)).execute(context)
                findings = _resolve_findings(
                    context.audit_narrative or "", result, {d["path"] for d in docs}, index
                )

            report = _render_report(limits, findings)
            previous = monitoring_db.get_latest_audit_report(
                conn, kind=KIND, tenant_id=org_id, repo_connection_id=args.repo_connection_id
            )
            monitoring_db.create_audit_report(
                conn, kind=KIND, findings_json=json.dumps(findings), fingerprint=result.fingerprint,
                tenant_id=org_id, run_id=run_record.run_id, narrative=report,
                repo_connection_id=args.repo_connection_id,
            )
        finally:
            conn.close()
    except Exception as exc:
        finish_run_record(run_record.run_id, status="failed", context=ContextBus(), error=str(exc))
        raise

    print("\n=== CRITICAL-PROMISE AUDIT REPORT ===\n")
    print(report)
    print(_format_audit_delta(findings, previous))
    finish_run_record(run_record.run_id, status="succeeded", context=ContextBus(), report=report)
    return 0
