"""Compliance & Architecture Audit (Phase 4 spec 01, task 01) — the deterministic reduction
pass. Makes no LLM call. Computes structural candidate findings from `codebase-map.json` alone
via the existing `CodebaseMap` primitives (`compute_degrees()`, `get_keystones()`), ranks them
deterministically, and reduces to a bounded candidate set.

Per Verified Decision 1 (spec-plan.md), v1 checks exactly one category: keystone/layering
concentration — files whose whole-map structural degree crosses a threshold. This module does
not judge whether a keystone is an expected seam or an actual problem; that is Task 02's LLM
narration pass over the candidates this module produces (Verified Decision 2 — the deterministic
pass computes structure, the LLM pass narrates judgment, never blended, per ADR 0006).

`MAX_CANDIDATES` is not a display limit — it is the audit's cost ceiling (Verified Decision 4).
Task 02's LLM pass sees at most this many findings, so the per-run cost is bounded by
construction rather than by a metered budget (no cost telemetry exists yet, phase-b/11 deferred).
"""

import hashlib
import json
from dataclasses import dataclass, field
from typing import List

from agent_core.context.codebase_map import CodebaseMap

# Whole-map degree at or above which a file is flagged as a keystone candidate. Matches
# CodebaseMap.get_keystones()'s own default so this pass and the diff-scoped blast-radius
# scoring elsewhere agree on what counts as structurally load-bearing.
MIN_KEYSTONE_DEGREE = 8

# The audit's cost ceiling (Verified Decision 4): Task 02's LLM pass receives at most this
# many candidate findings in a single call. Applied after ranking, so the cap always keeps
# the highest-degree (most structurally significant) findings.
MAX_CANDIDATES = 20


@dataclass(frozen=True)
class AuditFinding:
    """One candidate keystone/layering-concentration finding — a structural fact from the
    graph, not yet a judged violation."""

    file: str
    degree: int


@dataclass(frozen=True)
class AuditReport:
    """The deterministic pass's complete output: ranked, capped findings plus a fingerprint
    hash over them. Two reports with an identical fingerprint mean nothing changed
    structurally since the last run, computable without an LLM call."""

    findings: List[AuditFinding] = field(default_factory=list)
    fingerprint: str = ""


def _rank_findings(codebase_map: CodebaseMap, min_degree: int) -> List[AuditFinding]:
    """Keystone candidates, ranked by degree descending, ties broken on file path so
    ordering is stable across runs regardless of dict/set iteration order or
    PYTHONHASHSEED."""
    # get_keystones() applies its own fixed `limit`; call compute_degrees() directly so the
    # cap applied by the caller is this module's own (MAX_CANDIDATES), not get_keystones()'s.
    degrees = codebase_map.compute_degrees()
    findings = [
        AuditFinding(file=file, degree=degree)
        for file, degree in degrees.items()
        if degree >= min_degree
    ]
    findings.sort(key=lambda f: (-f.degree, f.file))
    return findings


def _fingerprint(findings: List[AuditFinding]) -> str:
    """Stable hash over file paths and degrees only — nothing time-dependent — so
    'nothing changed this week' is a computable claim, not a model opinion."""
    payload = json.dumps(
        [{"file": f.file, "degree": f.degree} for f in findings],
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def run_deterministic_pass(
    codebase_map: CodebaseMap,
    min_degree: int = MIN_KEYSTONE_DEGREE,
    max_candidates: int = MAX_CANDIDATES,
) -> AuditReport:
    """Compute the bounded, ranked candidate set for one audit run. No LLM call; safe to
    run repeatedly and compare fingerprints across runs."""
    findings = _rank_findings(codebase_map, min_degree)[:max_candidates]
    return AuditReport(findings=findings, fingerprint=_fingerprint(findings))
