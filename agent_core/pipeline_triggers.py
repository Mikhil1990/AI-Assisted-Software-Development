"""The LLM-free trigger proposal for a pipeline definition (unit R20, spec phase-b/47 VD2,
[ADR 0173](../docs/decisions/0173-baseline-section-07-is-the-infra-audit-report-reused-and-extended-and-the-deployment-button-reads-the-stored-findings.md) §2).

`propose_trigger(system, definition, default_branch)` maps what a CI system's definition
shows to one of `merge_to_main | tag | manual | schedule`, or `None` where the definition
shows no evidence — sign-off of §07 (the `sre_ops` ratification) confirms or corrects it.
A pure mapping: no network, no model. It lives outside `integrations/pipeline_query*.py`
because those modules are grep-guarded against trigger words
(`tests/agent_core/test_cloud_query_readonly.py`); this module only reads a definition the
adapters already fetched.

When a definition carries several triggers, the one that says most about a deploy wins:
`merge_to_main` > `tag` > `schedule` > `manual`.
"""

from __future__ import annotations

from typing import Any, Iterable, Optional, Set

TRIGGERS = ("merge_to_main", "tag", "schedule", "manual")
DEPLOYING_TRIGGERS = ("merge_to_main", "tag")


def _main_branches(default_branch: Optional[str]) -> Set[str]:
    return {default_branch} if default_branch else {"main", "master"}


def _pick(found: Iterable[str]) -> Optional[str]:
    found = set(found)
    return next((t for t in TRIGGERS if t in found), None)


def _as_list(value: Any) -> list:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _github(definition: Any, mains: Set[str]) -> Optional[str]:
    import yaml

    if not isinstance(definition, str) or not definition.strip():
        return None
    try:
        doc = yaml.safe_load(definition)
    except yaml.YAMLError:
        return None
    if not isinstance(doc, dict):
        return None
    # YAML 1.1 loads a bare `on:` key as boolean True.
    on = doc.get("on", doc.get(True))
    if isinstance(on, str):
        on = {on: None}
    elif isinstance(on, list):
        on = {e: None for e in on if isinstance(e, str)}
    if not isinstance(on, dict):
        return None
    found = set()
    if "push" in on:
        push = on.get("push") or {}
        branches = _as_list(push.get("branches")) if isinstance(push, dict) else []
        tags = _as_list(push.get("tags")) if isinstance(push, dict) else []
        if not branches and not tags:
            found.add("merge_to_main")  # every push, the default branch included
        if any(b in mains for b in branches):
            found.add("merge_to_main")
        if tags:
            found.add("tag")
    if "release" in on:
        found.add("tag")
    if "schedule" in on:
        found.add("schedule")
    if "workflow_dispatch" in on:
        found.add("manual")
    return _pick(found)


def _azure(definition: Any, mains: Set[str]) -> Optional[str]:
    if not isinstance(definition, dict):
        return None
    found = set()
    for trig in definition.get("triggers") or []:
        kind = (trig.get("triggerType") or "").lower()
        if kind == "continuousintegration":
            filters = [f.lstrip("+") for f in trig.get("branchFilters") or [] if not f.startswith("-")]
            if any(f.removeprefix("refs/heads/") in mains for f in filters):
                found.add("merge_to_main")
            if any(f.startswith("refs/tags/") for f in filters):
                found.add("tag")
        elif kind == "schedule":
            found.add("schedule")
    return _pick(found)


def _aws(definition: Any, mains: Set[str]) -> Optional[str]:
    if not isinstance(definition, dict):
        return None
    found = set()
    for trig in definition.get("triggers") or []:
        for push in (trig.get("gitConfiguration") or {}).get("push") or []:
            if push.get("tags"):
                found.add("tag")
            includes = ((push.get("branches") or {}).get("includes")) or []
            if any(b in mains for b in includes):
                found.add("merge_to_main")
    if not found:
        for stage in definition.get("stages") or []:
            for action in stage.get("actions") or []:
                if (action.get("actionTypeId") or {}).get("category") != "Source":
                    continue
                cfg = action.get("configuration") or {}
                detects = str(cfg.get("DetectChanges", cfg.get("PollForSourceChanges", "true"))).lower()
                if cfg.get("BranchName") in mains and detects != "false":
                    found.add("merge_to_main")
    return _pick(found)


def propose_trigger(system: str, definition: Any, default_branch: Optional[str] = None) -> Optional[str]:
    """One of `TRIGGERS`, or `None` where the definition shows no evidence (VD2)."""
    mains = _main_branches(default_branch)
    if system == "github":
        return _github(definition, mains)
    if system == "azure":
        return _azure(definition, mains)
    if system == "aws":
        return _aws(definition, mains)
    return None
