"""The skill-compile pass — WikiSkill's distillation step (unit D18,
[ADR 0112](../docs/decisions/0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md)
§4/§5/§6, spec phase-d/27 `tasks/03`).

At a terminal dossier close, the experience of that completed `<kind>` work is distilled
into **wiki page 6** — `learned:<work_kind>` — and each agent's `SKILL.md` is recompiled
as a **view** of the one product wiki. This module is the bounded pass that produces
those bodies; the CLI entry point (``cmd_compile_skills``) owns every database read and
write, the `input_digest` no-op gate, and the fail-open job posture.

**It is the shape of [ADR 0083](../docs/decisions/0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md) /
[ADR 0048](../docs/decisions/0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md),
not an agent** (VD7, and [ADR 0105](../docs/decisions/0105-no-refactor-cleaner-and-no-doc-updater-agent-the-functions-are-already-placed.md)
already refused this exact shape once):

- **Input-gated.** `SkillCompileInput` is a closed, enumerated set. **No database handle,
  no repository path, no tool loop, no fan-out, no network reach beyond the one model
  call** — the `LLMClient` is *handed in* by the caller; this module never resolves one,
  never reads config, never touches a filesystem path. A late import-time guard fails the
  import if the field set drifts (spec Review Note 4).
- **Two calls, both bounded.** Exactly two `LLMClient.call` sites — one for the
  `learned:<kind>` page body, one for a compiled skill body — each size-capped and wrapped
  in a timeout. No retries, no fan-out.
- **Workload class C** under [ADR 0069](../docs/decisions/0069-agent-llm-routing-is-per-workload-class-fireworks-serves-everything-but-code-generation.md).
  The agent key `skill_compile` joins the existing class-C keys (`infrastructure`,
  `auto_persona_decision`, `shape_review`) — it is **not** a new class and appears in no
  other class.
- **Runs in the runtime**, never the hosted backend
  ([ADR 0015](../docs/decisions/0015-hosted-app-never-executes-read-only-per-run-cache.md),
  ADR 0049 §3's Stage 2 shape).

**Failure is safe** (VD8 fail-open, spec Review Note 5). Every failure path — no
credentials, a timeout, an unreachable model, an off-contract reply — raises
`SkillCompileUnavailable`. The job logs it and exits non-zero; the previous page 6 and the
previously compiled skills stand. Nothing here may propagate into a dossier close.

**The pass writes page 6 and the per-agent skill bodies, and nothing else** (VD9). Pages
1-5 are handed to it only as *read context*; it is never given a writer for them, and the
wiki store's ``AUTHORED_PAGE_KEYS`` guard is the structural enforcement, not this prompt
(spec Review Note 2).
"""
from __future__ import annotations

import concurrent.futures
import hashlib
import json
import logging
import os
from dataclasses import dataclass, fields as dataclass_fields
from typing import Any, Mapping, Optional, Tuple

from agent_core.baseline_deriver import canonical_json
from agent_core.models.client import LLMClient

__all__ = [
    "SKILL_COMPILE_AGENT_KEY",
    "SKILL_COMPILE_WORKLOAD_CLASS",
    "SKILL_COMPILE_MODEL",
    "SKILL_COMPILE_TEMPERATURE",
    "SKILL_COMPILE_REASONING_EFFORT",
    "SKILL_COMPILE_MAX_TOKENS",
    "SKILL_COMPILE_GRAMMAR_MODE",
    "SKILL_COMPILE_PROMPT_VERSION",
    "SkillCompileInput",
    "SkillCompileUnavailable",
    "skill_compile_workload_config",
    "learned_page_input_digest",
    "agent_skill_input_digest",
    "compile_learned_page",
    "compile_agent_skill",
]

_log = logging.getLogger(__name__)

# --- Workload class C (ADR 0069 §Decision, class-C row) ------------------------------
#
# The class table is the unit of change (ADR 0069 §3.3): `skill_compile` joins the
# existing class-C keys, it does not start a new class and it is in no other class.
SKILL_COMPILE_AGENT_KEY = "skill_compile"
SKILL_COMPILE_WORKLOAD_CLASS = "C"
#: The class-C model, pinned here rather than taken from config: ADR 0116 §Consequences
#: records that deliberately — a fail-closed pass does not follow a per-agent config entry.
SKILL_COMPILE_MODEL = "accounts/fireworks/models/glm-5p3-flash"
#: ADR 0069 class C: "temperature 0.0-0.2". A distillation a caller stores cannot inherit
#: the global 0.6.
SKILL_COMPILE_TEMPERATURE = 0.2
#: ADR 0156's class-C row: `skill_compile` is class C → `reasoning_effort: low`, the
#: measured near-zero-reasoning tier. Pinned here (like the model) because the pass has
#: no `llm.agents` config row; left unpinned it ran on GLM-5.3's unnamed unset default,
#: which burned the whole inherited 4000-token ceiling on reasoning and returned no
#: content — observed in prod 2026-09-25 (job dfbc8944: 4000/4000 completion tokens were
#: reasoning, 9 of 10 skills then timed out at the old 30s ceiling).
SKILL_COMPILE_REASONING_EFFORT = "low"
#: The class-C ceiling, pinned here (like the model) so it is a decision, not an accident
#: of inheritance. Deliberately **not** the 1500 the other class-C one-shot passes use
#: (`enum_answer_match`, `critical_field_clarification`): a compiled skill body is a full
#: procedure document, far bigger than an enum match. Left unpinned it inherited the
#: global 4000 anyway — the pin makes the same number deliberate and visible to the
#: workload verification.
SKILL_COMPILE_MAX_TOKENS = 4000
#: ADR 0069 class C: "grammar mode" — the reply is a fixed JSON object, parsed fail-closed.
SKILL_COMPILE_GRAMMAR_MODE = True

#: Folded into every `input_digest` exactly as ADR 0049 §3 folds the digest prompt version,
#: so a prompt change re-triggers a compile that identical inputs would otherwise no-op.
#: Bumped to "2" when `compile_agent_skill`'s user block was reordered wiki-first
#: for prefix caching (ADR 0117) — the digest gate must recompile against it.
SKILL_COMPILE_PROMPT_VERSION = "2"

#: Hard input cap for a single model call — the experience set plus the five authored
#: pages plus one skill body. Generous; a caller that somehow exceeds it is truncated
#: rather than sent an unbounded prompt.
_MAX_INPUT_CHARS = 90_000

#: 180s: at reasoning_effort low a compile call returns in seconds; this is a ceiling for
#: a slow one, not the expected cost. The old 30s default timed out 9 of 10 skills in
#: prod (2026-09-25) — and each timed-out call still held the org's one worker slot,
#: starving a queued `open-dossier` behind it. Env-overridable.
_MODEL_TIMEOUT_SECONDS = float(os.environ.get("SKILL_COMPILE_TIMEOUT_SECONDS") or "180")


class SkillCompileUnavailable(RuntimeError):
    """The bounded pass could not produce a body — no credentials, a timeout, an
    unreachable model, or an off-contract reply. The `compile-skills` job logs this and
    exits non-zero; the previous page 6 and compiled skills stand (VD8, Review Note 5)."""


@dataclass(frozen=True)
class SkillCompileInput:
    """The closed, enumerated input set (ADR 0083 §2's shape). Nothing else — **no**
    `conn`, `db`, `repo_root`, `session`, or `tenant` as a handle. A late guard fails
    import if this drifts (spec Review Note 4)."""

    #: The ADR 0104 work kind this compile is for — the only kind whose page 6 is touched.
    work_kind: str
    #: The `experience_entries` rows for `work_kind`, already selected by the caller —
    #: dicts, read-only. The pass never reaches a row it was not handed.
    experience_entries: Tuple[Mapping[str, Any], ...]
    #: The five authored product pages, `page_key -> body_md`. **Read context only** — the
    #: pass returns no write for them and the caller has no writer to give it (VD9).
    authored_pages: Mapping[str, str]
    #: The current `learned:<work_kind>` body, or `None` on the first close of this kind.
    current_learned_page: Optional[str]
    #: The agent key a `compile_agent_skill` call is for, or `None` for a page-6 call.
    agent_key: Optional[str]
    #: That agent's current skill body (the seed, or a prior compile), or `None`.
    current_skill_body: Optional[str]
    #: Every observed `learned:<kind>` page, `kind -> body_md`, for the skill view.
    learned_pages: Mapping[str, str]


_INPUT_FIELDS = frozenset(
    {
        "work_kind",
        "experience_entries",
        "authored_pages",
        "current_learned_page",
        "agent_key",
        "current_skill_body",
        "learned_pages",
    }
)


def skill_compile_workload_config() -> dict:
    """The pass's resolved workload class, for the verification that it is class C — read
    against ADR 0069's class-C row, never self-reported by a model."""
    return {
        "agent_key": SKILL_COMPILE_AGENT_KEY,
        "workload_class": SKILL_COMPILE_WORKLOAD_CLASS,
        "model": SKILL_COMPILE_MODEL,
        "temperature": SKILL_COMPILE_TEMPERATURE,
        "reasoning_effort": SKILL_COMPILE_REASONING_EFFORT,
        "max_tokens": SKILL_COMPILE_MAX_TOKENS,
        "grammar_mode": SKILL_COMPILE_GRAMMAR_MODE,
    }


# --- the no-op gate (ADR 0049 §3, byte-for-byte `baseline_deriver.compute_input_digest`) ---


def _digest(document: Mapping[str, Any]) -> str:
    payload = canonical_json(dict(document)) + "\n" + SKILL_COMPILE_PROMPT_VERSION
    return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()


def learned_page_input_digest(inp: "SkillCompileInput") -> str:
    """Identity of "what page 6 for this kind is compiled from". Equal digests ⇒ the
    caller writes nothing and makes no model call (VD8)."""
    return _digest(
        {
            "kind": "learned_page",
            "work_kind": inp.work_kind,
            "experience_entries": [dict(e) for e in inp.experience_entries],
            "authored_pages": dict(inp.authored_pages),
        }
    )


def agent_skill_input_digest(inp: "SkillCompileInput") -> str:
    """Identity of "what this agent's skill view is compiled from" — the wiki it projects
    (authored pages + every learned page) plus the agent key. Independent of the seed
    body, so a re-seed alone does not force a recompile."""
    return _digest(
        {
            "kind": "agent_skill",
            "agent_key": inp.agent_key,
            "authored_pages": dict(inp.authored_pages),
            "learned_pages": dict(inp.learned_pages),
        }
    )


# --- the two bounded calls -----------------------------------------------------------

_LEARNED_SYSTEM_PROMPT = (
    "You distil the experience of completed software-delivery work into one wiki page: "
    "\"What executing <kind> work has taught us\". You are given the outcome records of "
    "every completed execution of one work kind (each an approve / kill / recycle with "
    "its reason and conditions), and the product's five authored pages as READ-ONLY "
    "context. Write a concise Markdown page of durable, checkable lessons — what tends to "
    "go wrong, what a reviewer asked for, what a kill or recycle was really about. Do NOT "
    "restate the authored pages, do not invent policy, do not name a person. "
    'Reply with a single JSON object and nothing else: {"body_md": "<the page>"}.'
)

_SKILL_SYSTEM_PROMPT = (
    "You compile one agent's SKILL.md as a VIEW of the one product wiki — a projection, "
    "never a fork. You are given the agent's current skill body (a starting point you may "
    "freely rewrite), the product's five authored pages, and every \"learned:<kind>\" "
    "page. Produce the skill body this agent should load: the recurring procedure for its "
    "work, sharpened by what the learned pages record, keeping any precedence / pointer "
    "lines the seed carried. Keep it tight. Do not contradict the authored pages. "
    'Reply with a single JSON object and nothing else: {"body_md": "<the SKILL.md>"}.'
)


def _capped(text: str) -> str:
    return text if len(text) <= _MAX_INPUT_CHARS else text[:_MAX_INPUT_CHARS] + "\n[truncated]\n"


def _one_call(llm_client: LLMClient, system_prompt: str, user: str) -> str:
    try:
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
            raw = ex.submit(
                lambda: llm_client.call(system_prompt, _capped(user))
            ).result(timeout=_MODEL_TIMEOUT_SECONDS)
    except concurrent.futures.TimeoutError as exc:
        raise SkillCompileUnavailable(
            f"skill-compile model timed out after {_MODEL_TIMEOUT_SECONDS}s"
        ) from exc
    except SkillCompileUnavailable:
        raise
    except Exception as exc:  # noqa: BLE001 — every model failure is "no body"
        raise SkillCompileUnavailable(f"skill-compile model call failed: {exc}") from exc
    return _extract_body_md(raw)


def _extract_body_md(raw: Optional[str]) -> str:
    if not raw or not raw.strip():
        raise SkillCompileUnavailable("skill-compile model returned an empty reply")
    candidate = raw.strip()
    if candidate.startswith("```"):
        first_nl = candidate.find("\n")
        candidate = candidate[first_nl + 1 :] if first_nl != -1 else candidate
        if candidate.rstrip().endswith("```"):
            candidate = candidate.rstrip()[:-3]
    start, end = candidate.find("{"), candidate.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise SkillCompileUnavailable(f"skill-compile reply was not JSON: {raw[:200]!r}")
    try:
        obj = json.loads(candidate[start : end + 1])
    except (ValueError, TypeError) as exc:
        raise SkillCompileUnavailable(f"skill-compile reply was not parseable JSON: {exc}") from exc
    body = obj.get("body_md") if isinstance(obj, dict) else None
    if not isinstance(body, str) or not body.strip():
        raise SkillCompileUnavailable("skill-compile reply had no non-empty 'body_md'")
    return body.strip() + "\n"


def _authored_context(authored_pages: Mapping[str, str]) -> str:
    return "\n\n".join(
        f"### authored page: {key}\n{body}" for key, body in sorted(authored_pages.items())
    )


def compile_learned_page(inp: "SkillCompileInput", *, llm_client: LLMClient) -> str:
    """Return the `learned:<work_kind>` page body. One bounded class-C call. Raises
    `SkillCompileUnavailable` on any failure — the caller keeps the previous page."""
    entries_json = json.dumps(
        [dict(e) for e in inp.experience_entries], indent=2, default=str, sort_keys=True
    )
    user = (
        f"Work kind: {inp.work_kind}\n\n"
        f"Completed-execution outcome records ({len(inp.experience_entries)}):\n{entries_json}\n\n"
        f"Current page (rewrite in full; empty if this is the first):\n"
        f"{inp.current_learned_page or '(none yet)'}\n\n"
        f"Authored pages (READ-ONLY context — never a write target):\n"
        f"{_authored_context(inp.authored_pages)}\n"
    )
    return _one_call(llm_client, _LEARNED_SYSTEM_PROMPT, user)


def compile_agent_skill(inp: "SkillCompileInput", *, llm_client: LLMClient) -> str:
    """Return the compiled `SKILL.md` body for `inp.agent_key`. One bounded class-C call.
    Raises `SkillCompileUnavailable` on any failure — the caller keeps the previous body."""
    if not inp.agent_key:
        raise SkillCompileUnavailable("compile_agent_skill needs an agent_key on the input")
    learned = "\n\n".join(
        f"### learned:{kind}\n{body}" for kind, body in sorted(inp.learned_pages.items())
    ) or "(no learned pages yet)"
    # The wiki blocks come first and the per-agent blocks last, deliberately: a compile
    # run calls this once per agent with an identical wiki and a different agent, and
    # Fireworks caches by exact longest matching prefix. Wiki-first makes that shared
    # block one cached prefix across every agent in the run; agent-first would put it
    # behind a token that changes every call and cache nothing.
    user = (
        f"Authored pages:\n{_authored_context(inp.authored_pages)}\n\n"
        f"Learned pages:\n{learned}\n\n"
        f"Agent key: {inp.agent_key}\n\n"
        f"Current skill body (freely rewritable seed):\n{inp.current_skill_body or '(none)'}\n"
    )
    return _one_call(llm_client, _SKILL_SYSTEM_PROMPT, user)


# A late guard: if `SkillCompileInput` grows or loses a field, the input gate is no longer
# the closed set ADR 0083 §2's shape requires — fail import rather than widen it silently
# (spec Review Note 4).
_actual = {f.name for f in dataclass_fields(SkillCompileInput)}
if _actual != set(_INPUT_FIELDS):
    raise RuntimeError(
        f"SkillCompileInput fields drifted from the closed set: {sorted(_actual)} != "
        f"{sorted(_INPUT_FIELDS)}"
    )
