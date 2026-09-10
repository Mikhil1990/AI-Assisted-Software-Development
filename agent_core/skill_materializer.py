"""Runtime materialization of compiled agent skills (unit D18, ADR 0112 §8, spec
phase-d/27 `tasks/04`).

A compiled skill is **a hosted row materialized into the working tree and never
committed** — the exact shape [ADR 0096](../docs/decisions/0096-the-repo-profile-is-a-hosted-document-materialized-into-the-working-tree-never-committed.md)
established for the repo profile, reusing its `resolve_repo_profile_dir` path rather than
a second mechanism (VD11). The compiled bodies land under
`<repo-profile-dir>/skills/<agent_key>/SKILL.md`; the `.sdlc-agent*/` folder family is
git-ignored, so nothing here reaches the index (spec Review Note 6).

**The nine `claude_plugin/skills/*/SKILL.md` are the offline and first-run fallback**
(VD10/VD11). Fallback is **per agent** — a partial fetch materializes the hosted bodies it
got and the shipped file for every other agent, never a blank skill (spec Review Note 7).
A fresh tenant with zero compiled rows loads exactly the nine shipped files, byte for byte
(ADR 0112 §Consequences).

`claude_plugin` version no longer tracks skill content (VD11) — see
[status/plugin-packaging.md](../docs/status/plugin-packaging.md).
"""
from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import Dict, Mapping, Optional

logger = logging.getLogger(__name__)

#: The nine shipped skills — the fallback source. `<repo>/claude_plugin/skills/`.
SHIPPED_SKILLS_DIR = Path(__file__).resolve().parent.parent / "claude_plugin" / "skills"


def shipped_agent_keys() -> tuple:
    """The agent keys with a shipped `SKILL.md`, in directory-name order — the same set
    `agent_monitoring/wiki.py::iter_skill_seed_rows` seeds."""
    return tuple(
        sorted(
            d.name
            for d in SHIPPED_SKILLS_DIR.iterdir()
            if d.is_dir() and (d / "SKILL.md").is_file()
        )
    )


def _shipped_skill_body(agent_key: str) -> str:
    return (SHIPPED_SKILLS_DIR / agent_key / "SKILL.md").read_text(encoding="utf-8")


def compiled_skills_dir(tree_root: Path) -> Path:
    """`<repo-profile-dir>/skills` for `tree_root` — the same collision-resolved
    `.sdlc-agent*/` folder the repo profile materializes into (ADR 0096 §6)."""
    from agent_core.agents.onboarding import resolve_repo_profile_dir

    return resolve_repo_profile_dir(tree_root) / "skills"


def materialize_compiled_skills(
    tree_root: Path, *, fetched: Optional[Mapping[str, str]] = None
) -> Dict[str, str]:
    """Write every agent's `SKILL.md` into the runtime skills directory and return
    `{agent_key: "hosted" | "fallback"}`.

    `fetched` is `{agent_key: compiled_body_md}` for the agents the hosted app returned a
    **compiled** skill for. `None`, `{}`, or a missing key ⇒ that agent uses its shipped
    file unchanged (the three fallback paths: no network, no tenant, empty/partial fetch).
    Never writes a blank skill (spec Review Note 7).

    The target is git-ignored via the `.sdlc-agent*/` rule; this function never runs
    `git add` (spec Review Note 6, VD11)."""
    from agent_core.agents.onboarding import (
        SDLC_AGENT_SENTINEL,
        SDLC_AGENT_SENTINEL_TEXT,
        resolve_repo_profile_dir,
    )

    fetched = dict(fetched or {})
    base = resolve_repo_profile_dir(tree_root)
    base.mkdir(parents=True, exist_ok=True)
    sentinel = base / SDLC_AGENT_SENTINEL
    if not sentinel.is_file():
        sentinel.write_text(SDLC_AGENT_SENTINEL_TEXT, encoding="utf-8")

    skills_dir = base / "skills"
    sources: Dict[str, str] = {}
    for agent_key in shipped_agent_keys():
        body = fetched.get(agent_key)
        source = "hosted" if body else "fallback"
        if not body:
            body = _shipped_skill_body(agent_key)
        dest = skills_dir / agent_key / "SKILL.md"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(body, encoding="utf-8")
        sources[agent_key] = source
        logger.info("compiled skill '%s' materialized from %s", agent_key, source)
    return sources
