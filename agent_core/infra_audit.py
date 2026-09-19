"""Infra & Messaging Digest (Phase 4 spec 02) — template parsing (task 01) plus live-query
drift detection (task 02). `run_template_parsing` discovers and parses Bicep templates into a
normalized `DeclaredResource` set; it makes no cloud API call and imports no cloud SDK, which
is the credential boundary Verified Decision 3 drew and what lets that half run without any
cloud credentials.

Per Verified Decision 2 (spec-plan.md), v1 parses exactly one IaC format: Bicep. Per Verified
Decision 4, the live-query half (`run_live_drift_check`) queries Azure only — the only cloud
Bicep-declared resources can be diffed against. Per Verified Decision 5, drift is
presence/absence only: `diff_declared_vs_actual` compares which `(resource_type,
symbolic_name)` keys exist on each side, never a resource's configured properties. The only
cloud SDK import in this capability lives in `agent_core/integrations/azure_resource_query.py`,
imported here only for its return type — that import stays lazy inside that module's function,
so importing this module still requires no cloud SDK to be installed.
"""

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from agent_core.integrations.cloud_query import LiveResource, query_live_resources
from agent_core.models.tenant import TenantEnvironment

# resource <symbolicName> '<ResourceType>@<apiVersion>' = { ... }
_BICEP_RESOURCE_RE = re.compile(
    r"^\s*resource\s+(\w+)\s+'([^'@]+)@([^']+)'\s*=", re.MULTILINE
)


@dataclass(frozen=True)
class DeclaredResource:
    """One resource declared in an IaC template — a structural fact from the template,
    not yet compared against anything live."""

    file: str
    symbolic_name: str
    resource_type: str
    api_version: str


@dataclass(frozen=True)
class InfraAuditReport:
    """Task 01's complete output: the normalized declared-resource set plus a fingerprint
    hash over it. Two reports with an identical fingerprint mean no declared-resource change
    since the last run, computable without a cloud call."""

    resources: List[DeclaredResource] = field(default_factory=list)
    fingerprint: str = ""


def discover_bicep_files(repo_root: Path) -> List[Path]:
    """Every `.bicep` file under repo_root, sorted for run-to-run determinism."""
    return sorted(repo_root.rglob("*.bicep"))


def _parse_bicep_resources(path: Path, repo_root: Path) -> List[DeclaredResource]:
    """Bicep-specific parsing, confined to this one function — a second IaC format is
    additive elsewhere, not a rewrite of this one."""
    text = path.read_text(encoding="utf-8")
    rel_path = str(path.relative_to(repo_root))
    return [
        DeclaredResource(
            file=rel_path,
            symbolic_name=match.group(1),
            resource_type=match.group(2),
            api_version=match.group(3),
        )
        for match in _BICEP_RESOURCE_RE.finditer(text)
    ]


def _fingerprint(resources: List[DeclaredResource]) -> str:
    """Stable hash over the declared-resource set only — nothing time-dependent."""
    payload = json.dumps(
        [
            {
                "file": r.file,
                "symbolic_name": r.symbolic_name,
                "resource_type": r.resource_type,
                "api_version": r.api_version,
            }
            for r in resources
        ],
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def run_template_parsing(repo_root: Path) -> InfraAuditReport:
    """Discover and parse every Bicep template under repo_root. No cloud SDK import, no
    cloud credentials required — safe to run repeatedly and compare fingerprints across runs."""
    resources: List[DeclaredResource] = []
    for bicep_file in discover_bicep_files(repo_root):
        resources.extend(_parse_bicep_resources(bicep_file, repo_root))
    resources.sort(key=lambda r: (r.file, r.symbolic_name))
    return InfraAuditReport(resources=resources, fingerprint=_fingerprint(resources))


@dataclass(frozen=True)
class InventoryReport:
    """A live read of a cloud account's resources (spec phase-b/21 unit R6), normalized to
    the same `LiveResource` shape drift uses, plus a fingerprint over the set. Cloud-agnostic
    — `query_live_resources` dispatches on `tenant_env.cloud_provider`. Unlike
    `run_live_drift_check` this compares against nothing; it is the raw inventory the
    Infrastructure agent narrates and `--question` is answered from."""

    resources: List[LiveResource] = field(default_factory=list)
    fingerprint: str = ""


def _fingerprint_inventory(resources: List[LiveResource]) -> str:
    payload = json.dumps(
        sorted(
            (
                {"resource_type": r.resource_type, "symbolic_name": r.symbolic_name}
                for r in resources
            ),
            key=lambda d: (d["resource_type"], d["symbolic_name"]),
        ),
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def run_live_inventory(tenant_env: TenantEnvironment) -> InventoryReport:
    """Read-only live inventory of a tenant's cloud account, any of Azure / AWS / GCP
    (`cloud_query.query_live_resources` dispatch). Makes exactly one `list` call per the
    adapter; never writes. Raises the adapter's named `ValueError` / `ImportError` for a
    missing binding, unresolved credential, or an uninstalled SDK extra."""
    resources = sorted(
        query_live_resources(tenant_env), key=lambda r: (r.resource_type, r.symbolic_name)
    )
    return InventoryReport(resources=resources, fingerprint=_fingerprint_inventory(resources))


@dataclass(frozen=True)
class DriftItem:
    """One presence/absence drift item (Verified Decision 5 — no property-level comparison).
    `file` is only ever set for "missing" items, carried from the declaring template for
    provenance; "undeclared" items have no template to point at."""

    drift_kind: str  # "missing" | "undeclared"
    resource_type: str
    symbolic_name: str
    file: str = ""


@dataclass(frozen=True)
class LiveDriftReport:
    """Task 02's complete output: Task 01's declared set, the live Azure set it was diffed
    against, and the resulting presence/absence drift, plus a fingerprint over the drift only
    (not the full declared/live sets — two runs with the same drift compare equal even if
    unrelated resources' api_versions changed)."""

    missing: List[DriftItem] = field(default_factory=list)
    undeclared: List[DriftItem] = field(default_factory=list)
    fingerprint: str = ""


def diff_declared_vs_actual(
    declared: List[DeclaredResource], actual: List[LiveResource]
) -> Dict[str, List[DriftItem]]:
    """Presence/absence drift only (Verified Decision 5) — keyed on (resource_type,
    symbolic_name). Never compares any other resource property."""
    declared_by_key = {(r.resource_type, r.symbolic_name): r for r in declared}
    actual_keys = {(r.resource_type, r.symbolic_name) for r in actual}

    missing = sorted(
        (
            DriftItem(drift_kind="missing", resource_type=rt, symbolic_name=name, file=r.file)
            for (rt, name), r in declared_by_key.items()
            if (rt, name) not in actual_keys
        ),
        key=lambda d: (d.file, d.symbolic_name),
    )
    undeclared = sorted(
        (
            DriftItem(drift_kind="undeclared", resource_type=rt, symbolic_name=name)
            for (rt, name) in actual_keys
            if (rt, name) not in declared_by_key
        ),
        key=lambda d: (d.resource_type, d.symbolic_name),
    )
    return {"missing": missing, "undeclared": undeclared}


def _fingerprint_drift(drift: Dict[str, List[DriftItem]]) -> str:
    payload = json.dumps(
        {
            kind: [
                {"resource_type": d.resource_type, "symbolic_name": d.symbolic_name, "file": d.file}
                for d in items
            ]
            for kind, items in drift.items()
        },
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def run_live_drift_check(repo_root: Path, tenant_env: TenantEnvironment) -> LiveDriftReport:
    """Orchestrates Task 01 (declared) → Task 02's live query (Azure only, Verified Decision 4)
    → the presence/absence diff (Verified Decision 5). Crosses the credential boundary Task 01
    was built without — this is the function that requires Azure read credentials to run."""
    declared_report = run_template_parsing(repo_root)
    actual = query_live_resources(tenant_env)
    drift = diff_declared_vs_actual(declared_report.resources, actual)
    return LiveDriftReport(
        missing=drift["missing"],
        undeclared=drift["undeclared"],
        fingerprint=_fingerprint_drift(drift),
    )


def section_07_source(infra_findings: List[dict], pipeline_reports: List[Tuple[Optional[str], dict]]) -> dict:
    """The structured record §07 "How it is deployed" is posted from (unit R20, ADR 0173
    §1–§2): every cloud's inventory plus every pipeline with its proposed `trigger`.

    Deliberately **excludes pipeline runs** and sorts every list: runs change on every
    push, so hashing them would churn §07's version (and re-stale the `sre_ops` signature)
    without the deployment having changed — the same reason the digest is never taken over
    the narrative (Review Note 3). `infra_findings` are the stored `kind="infra"` findings;
    `pipeline_reports` are `(repo_connection_id, findings)` of the stored `kind="pipeline"`
    rows from the same run. The Check deployment eligibility recomputes this from those
    rows, so it must stay a pure function of them."""
    infra = sorted(
        (
            {
                "cloud": f.get("cloud"),
                "inventory": sorted(
                    f.get("inventory") or [],
                    key=lambda r: (r.get("resource_type") or "", r.get("symbolic_name") or ""),
                ),
            }
            for f in infra_findings
        ),
        key=lambda f: f["cloud"] or "",
    )
    pipelines = sorted(
        (
            {
                "repo_connection_id": repo_connection_id,
                "system": p.get("system"),
                "id": p.get("id"),
                "name": p.get("name"),
                "source_ref": p.get("source_ref"),
                "trigger": p.get("trigger"),
            }
            for repo_connection_id, findings in pipeline_reports
            for p in findings.get("pipelines") or []
        ),
        key=lambda p: (p["system"] or "", p["repo_connection_id"] or "", str(p["id"])),
    )
    return {"infra": infra, "pipelines": pipelines}


def section_07_digest(source: dict) -> str:
    """`input_digest` for §07 — sha256 over the canonical JSON of `section_07_source`."""
    from agent_core.baseline_deriver import canonical_json

    return "sha256:" + hashlib.sha256(canonical_json(source).encode("utf-8")).hexdigest()
