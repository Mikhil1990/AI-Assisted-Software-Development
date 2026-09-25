"""agent-cli compile-skills — the terminal-close job entry point for the WikiSkill
compile pass (unit D18, ADR 0112 §4/§5/§6, spec phase-d/27 `tasks/03`).

Enqueued as one `compile-skills` job by the `event='closed'` / `event='killed'`
experience-entry write (`agent_monitoring/api/_helpers._record_experience_entry`) — never
by a `recycled` write (VD6/VD8), never per agent step, never on a timer. The hosted
backend does not make the model call; the orchestrator runs this as `agent-cli`
(ADR 0015, ADR 0049 §3's Stage 2 shape).

This module owns every database read and write, the `input_digest` no-op gate, and the
fail-open posture. `agent_core/skill_compiler.py` is the bounded, handle-free pass it
calls — it is handed a closed input dataclass and an `LLMClient`, nothing else.

**Fail open, everywhere** (VD8, spec Review Note 5): no credentials, a timeout, an
unreachable model, an off-contract reply — each is logged, the job exits non-zero, and
the previous page 6 and the previously compiled skills stand. Nothing here propagates
into the dossier close path (that path already caught it — this is a separate job).
"""
import argparse
import json
import os
from pathlib import Path
from typing import Dict, Optional

from agent_core.cli_config import build_llm_client, config_has_credentials, load_config
from agent_core.models.agent_sdk_client import AgentSDKConfig
from agent_core import skill_compiler
from agent_core.skill_compiler import (
    SkillCompileInput,
    SkillCompileUnavailable,
    agent_skill_input_digest,
    compile_agent_skill,
    compile_learned_page,
    learned_page_input_digest,
)
from agent_monitoring import db as monitoring_db
from agent_monitoring import wiki

from agent_core.cli._common import *  # noqa: F401,F403 - shared helpers (ADR 0088)


def _resolve_skill_compile_client():
    """A class-C `LLMClient` resolved from config alone — the same seam every agent uses
    (`agent_core/cli_config.py`), then the class-C model/temperature/reasoning_effort
    pinned (ADR 0069, ADR 0156).
    Raises `SkillCompileUnavailable` when nothing can make a call (VD8 fail-open)."""
    repo_root = Path(os.environ.get("AGENT_REPO_ROOT") or Path.cwd())
    cfg = load_config(repo_root, agent=skill_compiler.SKILL_COMPILE_AGENT_KEY)
    if isinstance(cfg, AgentSDKConfig):
        raise SkillCompileUnavailable(
            "skill-compile needs a Fireworks (class-C) client; set "
            "AGENT_LLM_PROVIDER=fireworks (+ FIREWORKS_API_KEY)"
        )
    if not config_has_credentials(cfg):
        raise SkillCompileUnavailable("no LLM credentials for the skill-compile pass")
    setattr(cfg, "model", skill_compiler.SKILL_COMPILE_MODEL)
    setattr(cfg, "temperature", skill_compiler.SKILL_COMPILE_TEMPERATURE)
    # ADR 0156's class-C row: `low`. Pinned here because the pass has no config row —
    # left unpinned, GLM-5.3's unset default burned the whole 4000-token ceiling on
    # reasoning and returned no content (prod 2026-09-25, job dfbc8944).
    setattr(cfg, "reasoning_effort", skill_compiler.SKILL_COMPILE_REASONING_EFFORT)
    # The ceiling is a decision, not an accident of inheritance (see the constant).
    setattr(cfg, "max_tokens", skill_compiler.SKILL_COMPILE_MAX_TOKENS)
    return build_llm_client(cfg)


def _authored_pages(conn, tenant: str) -> Dict[str, str]:
    return {
        p["page_key"]: p["body_md"]
        for p in monitoring_db.list_wiki_pages(conn, tenant, scope=wiki.PRODUCT_SCOPE)
        if p["page_key"] in wiki.AUTHORED_PAGE_KEYS
    }


def _learned_pages(conn, tenant: str) -> Dict[str, str]:
    return {
        p["page_key"].split("learned:", 1)[1]: p["body_md"]
        for p in monitoring_db.list_wiki_pages(conn, tenant, scope=wiki.PRODUCT_SCOPE)
        if p["page_key"].startswith("learned:")
    }


def cmd_compile_skills(args: argparse.Namespace) -> int:
    tenant = args.tenant
    work_kind = args.work_kind or "other"
    conn = monitoring_db.get_connection()
    try:
        entries = monitoring_db.list_experience_entries(conn, tenant, work_kind=work_kind)
        if not entries:
            # A tenant with no completed work of this kind loads exactly what ships today
            # (spec Review Note 7 / criterion 11) — nothing to distil, nothing to write.
            print(json.dumps({"noop": "no experience entries", "work_kind": work_kind}))
            return 0

        wiki.ensure_wiki_seeded(conn, tenant)
        authored = _authored_pages(conn, tenant)
        learned = _learned_pages(conn, tenant)
        skill_rows = [
            p
            for p in monitoring_db.list_wiki_pages(conn, tenant)
            if str(p["scope"]).startswith("agent:")
        ]

        try:
            client = _resolve_skill_compile_client()
        except SkillCompileUnavailable as exc:
            logger.error("compile-skills: %s — nothing written", exc)
            print(json.dumps({"failed": str(exc)}))
            return 1

        failures = 0
        written: list = []

        # --- page 6: learned:<work_kind> -------------------------------------------
        learned_row = monitoring_db.get_wiki_page(
            conn, tenant, wiki.PRODUCT_SCOPE, f"learned:{work_kind}"
        )
        learned_inp = SkillCompileInput(
            work_kind=work_kind,
            experience_entries=tuple(entries),
            authored_pages=authored,
            current_learned_page=(learned_row or {}).get("body_md"),
            agent_key=None,
            current_skill_body=None,
            learned_pages=learned,
        )
        learned_digest = learned_page_input_digest(learned_inp)
        if learned_row and learned_row.get("input_digest") == learned_digest:
            print(json.dumps({"skipped": f"learned:{work_kind} input_digest unchanged"}))
        else:
            try:
                body = compile_learned_page(learned_inp, llm_client=client)
                monitoring_db.upsert_wiki_page(
                    conn, tenant, scope=wiki.PRODUCT_SCOPE, page_key=f"learned:{work_kind}",
                    body_md=body, origin="compiled", input_digest=learned_digest,
                    updated_by="skill_compile",
                )
                learned[work_kind] = body
                written.append(f"learned:{work_kind}")
            except SkillCompileUnavailable as exc:
                failures += 1
                logger.error("compile-skills: learned:%s failed: %s — previous page stands", work_kind, exc)

        # --- the per-agent skill views -------------------------------------------
        for row in skill_rows:
            agent_key = str(row["scope"]).split("agent:", 1)[1]
            skill_inp = SkillCompileInput(
                work_kind=work_kind,
                experience_entries=tuple(entries),
                authored_pages=authored,
                current_learned_page=learned.get(work_kind),
                agent_key=agent_key,
                current_skill_body=row["body_md"],
                learned_pages=learned,
            )
            digest = agent_skill_input_digest(skill_inp)
            if row.get("input_digest") == digest:
                continue
            try:
                body = compile_agent_skill(skill_inp, llm_client=client)
                monitoring_db.upsert_wiki_page(
                    conn, tenant, scope=row["scope"], page_key=wiki.SKILL_PAGE_KEY,
                    body_md=body, origin="compiled", input_digest=digest,
                    updated_by="skill_compile",
                )
                written.append(row["scope"])
            except SkillCompileUnavailable as exc:
                failures += 1
                logger.error("compile-skills: %s failed: %s — previous skill stands", row["scope"], exc)

        print(json.dumps({"written": written, "failures": failures, "work_kind": work_kind}))
        return 1 if failures else 0
    finally:
        conn.close()
