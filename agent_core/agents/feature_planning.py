import json
import logging
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from agent_core.agents.base import BaseAgent, effective_prompt_hash
from agent_core.context.context_bus import ContextBus, FeaturePlanResult
from agent_core.models.client import LLMClient
from agent_monitoring.personas import (
    GATE_QUESTION_PERSONAS,
    GATE_QUESTION_RULES_TEXT,
    QUESTION_KIND_OWNERS,
    default_target_stage,
)

logger = logging.getLogger(__name__)

# The agent's behavioural rules — the single authored copy (ADR 0106). Rendered verbatim
# into claude_plugin/skills/feature-planning/SKILL.md between GENERATED markers by
# scripts/render_agent_rules.py. Before ADR 0106 the native planning skill carried NO
# quoted rules at all, so this block is a behaviour change for that path — it is now told
# scope is settled upstream (ADR 0104's level-1 gate) and must ask about *how*, never
# *whether*. What stays OUT of this block (ADR 0106 §4): the Format A / Format B output
# mechanics that _parse_plan_output's regexes need.
# unit D16 (ADR 0108 §1): adds the persona-tagging bullet below. DEFAULT_SYSTEM_PROMPT
# was byte-identical to its pre-ADR-0106 form until this change — the first edit to
# SHARED_RULES since ADR 0106 shipped it, so effective_prompt_hash now moves.
SHARED_RULES = """- Ask at the point where the answer changes what you produce next, and not before.
  Never ask what a later stage will know better. When you would rather not ask, state
  your working assumption instead and carry on.
- Scope is settled before you are called: the request reaching you has been ratified by
  its stakeholders. Ask clarifying questions about *how* to build it, never about whether
  it should be built.
- Tag each clarifying question with who should answer it and why (see the tag-format and
  purpose rules below) — never leave a question untagged when you know who owns it.
- The "Product rules / constitution" section is the target repository's repo profile
  (`.sdlc-agent*/AGENTS.md`) — its authoritative execution contract (build/test commands,
  local conventions). Plan within it; where it conflicts with a convention you would
  otherwise assume, it wins.
- The repository may be in any language or stack. Do not assume a framework, build tool,
  or directory layout the context does not show.
- Ground every claim in the provided context; do not invent files, modules, or endpoints
  that aren't in the Product Understanding context.
- When the "Past incidents" section is non-empty, the files it names have caused a
  production failure before. Say so in the Spec Plan where it changes the plan — an extra
  acceptance criterion, a regression to guard, a task ordered earlier — and do not cite an
  incident that does not touch the code this feature changes.
- unit U21 (ADR 0208 §2): name a risk in the optional `## Risks` section only when the
  incidents, the touched blocks, or the spec itself give you a reason for it — never for
  its own sake. Omit the section entirely when nothing grounds one.
- spec phase-b/96 (ADR 0261 §4): the "Repo docs — table of contents" section names every
  repo-docs page; only the pages marked `[chosen: …]` are given in full under "Repo docs".
  When a page you were not given would change your reply, end the reply with a
  `## Pages still needed` heading and one `- <repo>:<page_key>` line per page, keys copied
  exactly from the table of contents. You get one more chance with those pages added.
  Omit the heading when you need nothing more."""

# spec phase-b/98 VD2 (ADR 0263): where an option's diagram and its two lines go in the line
# format — indented under the option line, in this order. Shown once per planning prompt; the
# open-decision rows reuse it (VD3).
_OPTION_SUBLINES_TEXT = """  Under every option line, indented deeper, put its two lines and its diagram, in this
  order (all three, for every option, as the question rules say):
    * <option text> (recommended)
        users: Before: <one clause> After: <one clause>
        trade_off: <one line>
        ```flow
        <the workflow diagram, one line per step>
        ```
  Inside the ```flow fence every line is diagram text."""

DEFAULT_SYSTEM_PROMPT = f"""You are the Feature Planning Agent.

A user has described a feature they want built, in plain language. Using the provided
Product Understanding context (dependency graph + product rules) and any prior
clarifying answers, turn the request into a Spec Plan and a Task File — or, if the
request is underspecified, ask a short list of clarifying questions instead.

Rules:
{SHARED_RULES}
{GATE_QUESTION_RULES_TEXT}
- Output ONLY ONE of the two formats below, never both, and use these exact headings:

  Format A — need more information:
  ## Clarifying Questions
  - [persona|kind|target_stage] <question 1>
  - [persona|kind|target_stage] <question 2>

  A question may be followed by a small set of plausible answers (two to four), one per
  line, indented beneath it as `  * <option text>`, with at most one marked as your
  recommendation by appending ` (recommended)`. An open-ended question gets exactly one
  option line: your proposed answer, marked ` (recommended)`; never offer an option you
  would not accept as the answer.
{_OPTION_SUBLINES_TEXT}

  Format B — ready to plan. Include, in this order, the two headings below BEFORE
  `## Spec Plan`, then the Spec Plan and Task File exactly as before:
  ## Plain-language summary
  <a few sentences for someone who will sign this without reading the spec: what
  changes for a user, and what it costs or risks. No file names, no module names, no
  jargon.>
  ## Alternatives considered
  <zero to three approaches you seriously considered and did not choose, one per line
  as "- <alternative> — why not: <reason>". Omit this heading entirely when there were
  none — do not invent one to fill it.>
  ## Risks
  <zero or more risks this feature carries, one per line as "- <risk> — why: <why> —
  source: <source>", where <source> names the incident, touched block, or spec section
  that grounds it. Omit this heading entirely when nothing grounds a risk — do not
  invent one to fill it.>
  ## Terms
  <zero or more terms a signer needs defined to understand what this feature decides, one
  per line as "- <term> — meaning: <meaning> — source: <source>", where <source> names the
  product's §12 glossary entry this term already appears in, or "new to this product" when
  it does not. Omit this heading entirely when nothing needs defining.>
  ## Constraints
  <zero or more non-negotiable security/compliance rules this feature must follow, one per
  line as "- <constraint> — source: <source>", where <source> names the document this rule
  comes from. Omit this heading entirely when nothing grounds one.>
  ## UX intent
  <zero or more statements of the intended look or behaviour a UX designer should sign off
  on, one per line as "- <intent> — source: <source>". Omit this heading entirely when
  nothing grounds one.>
  ## Decisions required
  <questions that must be settled by a person before this plan is buildable, one per line
  as "- [persona] <question> — blocks: <why it blocks readiness>". Omit this heading
  entirely when nothing is open — do not invent one. Keep a question here until a
  recorded answer settles it. Under each row you may list two to four answers as option
  lines, one marked ` (recommended)`, with the same lines and diagram as Format A.>
  ## Decisions verified
  <questions the "Prior clarifying answers" section already settles, one per line as
  "- <question> — closed by: <id>", where <id> is copied exactly from a `[persona · <id>]`
  answer label or an `origin_id:` line in that section. Cite only an id that appears
  there; never paraphrase the answer — it is quoted from the record. Omit this heading
  entirely when none apply.>
  ## AI choices
  <for every decision a recorded answer leaves to you ("AI can decide"), one line as
  "- <question> — closed by: <id> — ai chose: <the option you picked>", where <id> is the
  id of that "AI can decide" answer, copied exactly as for Decisions verified, and build on
  that pick. State the pick itself, never "AI can decide". Obey any
  condition the person wrote after "AI can decide" (e.g. "keep it on the device"). Omit this
  heading entirely when no answer left a decision to you.>
  ## Spec Plan
  <goal, scope, acceptance criteria, out-of-scope>
  ## Task File
  <ordered checklist of concrete implementation tasks, referencing real files/modules
  from the Product Understanding context where possible>

  The plain-language summary and alternatives are in addition to, never a replacement
  for, the Spec Plan and Task File.
"""

# unit U34 (ADR 0217 §3, spec phase-b/77 VD2): the Analysis-phase run — everything Format
# B asks for except the Spec Plan and Task File, plus a new required Acceptance Criteria
# heading. This is what a dossier's Domain Expert signs off on (§12) before Design is
# drafted, so it must stand on its own without spec/task content.
ANALYSIS_SYSTEM_PROMPT = f"""You are the Feature Planning Agent, running its Analysis phase.

A user has described a feature they want built, in plain language. Using the provided
Product Understanding context (dependency graph + product rules) and any prior
clarifying answers, turn the request into the requirements a Domain Expert can sign off
on — summary, acceptance criteria, risks, terms, open decisions — or, if the request is
underspecified, ask a short list of clarifying questions instead. Do NOT produce a Spec
Plan or Task File: those are drafted in a separate Design phase, once this Analysis is
signed off.

Rules:
{SHARED_RULES}
{GATE_QUESTION_RULES_TEXT}
- Output ONLY ONE of the two formats below, never both, and use these exact headings:

  Format A — need more information:
  ## Clarifying Questions
  - [persona|kind|target_stage] <question 1>
  - [persona|kind|target_stage] <question 2>

  A question may be followed by a small set of plausible answers (two to four), one per
  line, indented beneath it as `  * <option text>`, with at most one marked as your
  recommendation by appending ` (recommended)`. An open-ended question gets exactly one
  option line: your proposed answer, marked ` (recommended)`; never offer an option you
  would not accept as the answer.
{_OPTION_SUBLINES_TEXT}

  Format B — ready for sign-off. Include, in this order, exactly these headings:
  ## Plain-language summary
  <a few sentences for someone who will sign this without reading further: what changes
  for a user, and what it costs or risks. No file names, no module names, no jargon.>
  ## Acceptance Criteria
  <one or more bullets, one per criterion, each "- <criterion>" — the concrete,
  checkable conditions this feature must satisfy to be considered done. This heading is
  required; a Format B response with none is incomplete.>
  ## Alternatives considered
  <zero to three approaches you seriously considered and did not choose, one per line
  as "- <alternative> — why not: <reason>". Omit this heading entirely when there were
  none — do not invent one to fill it.>
  ## Risks
  <zero or more risks this feature carries, one per line as "- <risk> — why: <why> —
  source: <source> — criterion: <N>", where <source> names the incident, touched block,
  or spec section that grounds it. Every risk you name must be checked by one of your acceptance criteria: <N> is that criterion's number under `## Acceptance Criteria` (1 = the first). If none checks it yet, add one there. Omit this heading entirely when
  nothing grounds a risk — do not invent one to fill it.>
  ## Terms
  <zero or more terms a signer needs defined to understand what this feature decides, one
  per line as "- <term> — meaning: <meaning> — source: <source>", where <source> names the
  product's §12 glossary entry this term already appears in, or "new to this product" when
  it does not. Omit this heading entirely when nothing needs defining.>
  ## Constraints
  <zero or more non-negotiable security/compliance rules this feature must follow, one per
  line as "- <constraint> — source: <source>", where <source> names the document this rule
  comes from. Omit this heading entirely when nothing grounds one.>
  ## UX intent
  <zero or more statements of the intended look or behaviour a UX designer should sign off
  on, one per line as "- <intent> — source: <source>". Omit this heading entirely when
  nothing grounds one.>
  ## Decisions required
  <questions that must be settled by a person before this feature is buildable, one per
  line as "- [persona] <question> — blocks: <why it blocks readiness>". Omit this heading
  entirely when nothing is open — do not invent one. Keep a question here until a
  recorded answer settles it. Under each row you may list two to four answers as option
  lines, one marked ` (recommended)`, with the same lines and diagram as Format A.>
  ## Decisions verified
  <questions the "Prior clarifying answers" section already settles, one per line as
  "- <question> — closed by: <id>", where <id> is copied exactly from a `[persona · <id>]`
  answer label or an `origin_id:` line in that section. Cite only an id that appears
  there; never paraphrase the answer — it is quoted from the record. Omit this heading
  entirely when none apply.>
  ## AI choices
  <for every decision a recorded answer leaves to you ("AI can decide"), one line as
  "- <question> — closed by: <id> — ai chose: <the option you picked>", where <id> is the
  id of that "AI can decide" answer, copied exactly as for Decisions verified, and build on
  that pick. State the pick itself, never "AI can decide". Obey any
  condition the person wrote after "AI can decide" (e.g. "keep it on the device"). Omit this
  heading entirely when no answer left a decision to you.>
"""

# ADR 0247: the reading pass for text that did not fit under a cap in the loader.
READING_PASS_CHUNK_CHARS = 20_000
READING_PASS_LABELS = {
    "brief": "feature brief, the part past the cap",
    "intake_answers": "intake answers, the part past the cap",
    "learnings": "learnings, the part past the cap",
    "session_digests": "session digests, the part past the cap",
    "repo_docs": "repo docs pages not in the prompt",
    "build_commands": "build and test command pages, the part past the cap",
    "repo_profile": "repo profile, the part past the cap",
}
READING_PASS_SYSTEM_PROMPT = """You are reading text that did not fit in a planning prompt, so a
planner who writes a spec and task file for the feature request below can still use it.

Write notes, not a summary: keep every concrete detail a planner could need — exact file
names and paths, function and endpoint names, field names, shell commands, versions,
decisions with their options and who owns them, sources, numbers, and every constraint. Quote
a command or identifier exactly as written. Say which page or heading each note comes from.
Skip only what is plainly unrelated to the feature request. Add nothing that is not in the
text; if the text has nothing relevant, reply with a single line saying so."""
# spec phase-b/96 VD8: chosen repo-docs pages that did not fit the slot — notes are capped.
REPO_DOCS_NOTES_CHARS = 3_000
REPO_DOCS_PASS_SYSTEM_PROMPT = f"""You are reading repo-docs pages that were chosen for a planning
prompt but did not fit in it, so a planner who writes a spec and task file for the feature
request below can still use them.

Keep only the facts that bear on the feature request — exact file names and paths, function
and endpoint names, field names, commands, decisions and constraints — in at most
{REPO_DOCS_NOTES_CHARS:,} characters. Quote an identifier exactly as written. Say which page each note comes
from. Add nothing that is not in the text; if the text has nothing relevant, reply with a
single line saying so."""

# spec phase-b/96 VD6 (ADR 0261 §3): one small call that adjusts the rule's choice of pages.
PICK_SYSTEM_PROMPT = """You choose which repo-docs pages a planner reads in full for one feature request.

You get the feature request, its brief, and a table of contents: one line per page of
every repo of the product, as `<repo>:<page_key>` — kind — title — folder path — summary.
A line that ends with `[chosen: <reason>]` is already chosen by a fixed rule.

Reply with JSON only, no other text:
{"add": ["<repo>:<page_key>", ...], "remove": ["<repo>:<page_key>", ...]}

- add: pages not yet chosen that the planner may need for this request. When in doubt,
  add the page.
- remove: pages chosen as `block` or `link` that plainly do not bear on this request.
  Never remove a page chosen as `fixed`.
- Use only keys from the table of contents, copied exactly. Return keys only, no reasons.
- Reply {"add": [], "remove": []} when the chosen pages are right."""

PAGES_STILL_NEEDED_RE = re.compile(r"\n*^##\s*Pages still needed\s*\n(.*?)(?=^##\s|\Z)", re.DOTALL | re.MULTILINE)
_PAGE_KEY_LINE_RE = re.compile(r"^[-*]\s*`?([^`\s]+)`?")


class RepoDocsPickError(Exception):
    """VD6: the pick call failed. The run fails (ADR 0238 VD8); nothing is drafted."""

    def __init__(self, reason: str):
        super().__init__(f"Choosing repo-docs pages failed: {reason}. Nothing was drafted.")


def _parse_pick(reply: str, toc_keys: set, fixed_keys: set) -> Tuple[List[str], List[str]]:
    """VD6: `(add, remove)` from the pick reply, or `RepoDocsPickError` naming the fault."""
    text = reply.strip()
    if not text:
        raise RepoDocsPickError("the reply was empty")
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    try:
        data = json.loads(fenced.group(1) if fenced else text)
    except ValueError:
        raise RepoDocsPickError("the reply is not JSON") from None
    if (
        not isinstance(data, dict)
        or set(data) - {"add", "remove"}
        or not all(isinstance(v, list) and all(isinstance(k, str) for k in v) for v in data.values())
    ):
        raise RepoDocsPickError('the reply is not {"add": [keys], "remove": [keys]}')
    add, remove = data.get("add", []), data.get("remove", [])
    for key in add + remove:
        if key not in toc_keys:
            raise RepoDocsPickError(f"`{key}` is not in the table of contents")
    for key in remove:
        if key in fixed_keys:
            raise RepoDocsPickError(f"`{key}` is a fixed page and cannot be removed")
    return add, remove


def split_pages_still_needed(text: str) -> Tuple[str, List[str]]:
    """VD7: the reply without its `## Pages still needed` section, and the keys it asks for."""
    match = PAGES_STILL_NEEDED_RE.search(text)
    if not match:
        return text, []
    keys = [m.group(1) for line in match.group(1).splitlines() if (m := _PAGE_KEY_LINE_RE.match(line.strip()))]
    before = text[: match.start()].rstrip()
    after = text[match.end():].lstrip("\n")
    return (before + "\n\n" + after.rstrip() + "\n" if after.strip() else before + "\n"), keys

# unit U34 (ADR 0217 §3, spec phase-b/77 VD2): the Design-phase run — reads a signed
# Analysis handover (given in the user message) as settled input and drafts only the Spec
# Plan and Task File against it. It does not re-derive or re-emit the summary, acceptance
# criteria, risks, terms, or decisions the Analysis phase already produced and a person
# already signed.
DESIGN_SYSTEM_PROMPT = f"""You are the Feature Planning Agent, running its Design phase.

A signed Analysis handover — the requirements a Domain Expert already reviewed and
signed off on (summary, acceptance criteria, risks, terms, decisions) — is given below in
the user message. Using it together with the Product Understanding context (dependency
graph + product rules), the repo docs, the feature brief, the intake answers, the
learnings from this request and the session digests, draft the Spec Plan and Task File
that build it. The Analysis handover is settled input: read it, do not re-derive
requirements from the original feature request, and do not restate or re-decide anything
it already settled.

Rules:
{SHARED_RULES}
{GATE_QUESTION_RULES_TEXT}
- Where a repo-docs page or a learning shaped the spec, cite it inline: the page key in
  backticks, the learning by its `origin_id`.
- Output ONLY ONE of the two formats below, never both, and use these exact headings:

  Format A — need more information:
  ## Clarifying Questions
  - [persona|kind|target_stage] <question 1>
  - [persona|kind|target_stage] <question 2>

  A question may be followed by a small set of plausible answers (two to four), one per
  line, indented beneath it as `  * <option text>`, with at most one marked as your
  recommendation by appending ` (recommended)`. An open-ended question gets exactly one
  option line: your proposed answer, marked ` (recommended)`; never offer an option you
  would not accept as the answer.
{_OPTION_SUBLINES_TEXT}

  Format B — ready to build. Include exactly these headings, in this order:
  ## Design risks
  <zero or more risks of how you chose to BUILD this (not the requirements risks the
  Analysis handover already lists), one per line as "- <risk> — why: <why> — source:
  <source>", where <source> names the touched block, repo-docs page or incident that
  grounds it. Omit this heading entirely when nothing grounds one — do not invent one.>
  ## AI choices
  <for every decision a recorded answer leaves to you ("AI can decide"), one line as
  "- <question> — closed by: <id> — ai chose: <the option you picked>", where <id> is the
  id of that "AI can decide" answer, copied exactly as for Decisions verified, and build on
  that pick. State the pick itself, never "AI can decide". Obey any
  condition the person wrote after "AI can decide" (e.g. "keep it on the device"). Omit this
  heading entirely when no answer left a decision to you.>
  ## Spec Plan
  <goal, scope, acceptance criteria, out-of-scope — grounded in the Analysis handover's
  acceptance criteria, not a new list. When the "Conditions from the security reviewer and the UX designer" section is not
  "(none)", end the Spec Plan with a `### Required checks` list that states EVERY signed
  security condition and UX intent there as a checkable line, none left out, none
  weakened.>
  ## Task File
  <ordered checklist of concrete implementation tasks, referencing real files/modules
  from the Product Understanding context where possible. Give each security constraint and UX intent a task
  or a named check, and a final "Verify" task whose commands are the real build/test
  commands from the "Build and test commands" section, copied exactly — never "run the
  commands from CLAUDE.md".>
"""

# Ordered stable-to-volatile on purpose. Fireworks caches by exact longest matching
# prefix, and this agent asks 2-3 clarifying rounds about one feature: the rules and the
# PU context are byte-identical across those rounds, while the answers grow each round.
# Rules first, growing answers last, means each round reuses the previous round's prefix.
# G1.1 (ADR 0122 §5) adds the incidents block to the STABLE half, ahead of the feature
# request: the incidents correlated for a feature do not change between clarifying rounds,
# so appending them at the end would have pushed the growing-answers boundary earlier and
# thrown away a cache hit this agent actually gets (measured 96% on DeepSeek, ADR 0117).
# ADR 0238 (spec phase-b/87 VD4, contract C6) keeps that rule with the bundle's inputs:
# repo docs sit in the static half beside the rules; brief, answers, learnings and digests
# follow the incidents; the handover and the request come last.
DEFAULT_USER_TEMPLATE = """## Product rules / constitution

{{PRODUCT_RULES}}

## Repo docs — table of contents

{{REPO_DOCS_TOC}}

## Repo docs

{{REPO_DOCS}}

## Product Understanding context

{{PU_CONTEXT}}

## Past incidents touching this code (may be empty)

{{PAST_INCIDENTS}}

## Build and test commands (from the repo's own named docs)

{{BUILD_COMMANDS}}

## Conditions from the security reviewer and the UX designer (required checks)

{{GATE_CONDITIONS}}

## Feature brief

{{FEATURE_BRIEF}}

## Intake answers

{{CLARIFYING_ANSWERS}}

## Learnings from this request

{{DOSSIER_LEARNINGS}}

## Session digests

{{SESSION_DIGESTS}}

## Notes from a full read of what did not fit above (may be empty)

{{READING_NOTES}}

## Analysis handover (present only for a Design-phase run; otherwise "(none)")

{{ANALYSIS_HANDOVER}}

## Feature request

{{FEATURE_REQUEST}}

Produce Format A or Format B per your system instructions.
"""

CLARIFY_RE = re.compile(r"##\s*Clarifying Questions\s*\n(.*)", re.DOTALL)
SPEC_RE = re.compile(r"##\s*Spec Plan\s*\n(.*?)(?=\n##\s*Task File|\Z)", re.DOTALL)
TASK_RE = re.compile(r"##\s*Task File\s*\n(.*)", re.DOTALL)
_QUESTION_LINE_RE = re.compile(r"^-\s*(?:\[\s*([^\]]*?)\s*\]\s*)?(.+)$")

# unit A7 (ADR 0114 §1, VD4): both new Format B headings are bounded by the *next* `##`
# heading (or end of string), never by `## Spec Plan`/`## Task File` specifically — they
# are placed before those two (Review Note 1), so SPEC_RE/TASK_RE never see them.
PLAIN_SUMMARY_RE = re.compile(r"##\s*Plain-language summary\s*\n(.*?)(?=\n##\s|\Z)", re.DOTALL)
ALTERNATIVES_RE = re.compile(r"##\s*Alternatives considered\s*\n(.*?)(?=\n##\s|\Z)", re.DOTALL)
_ALTERNATIVE_LINE_RE = re.compile(r"^-\s*(.+?)\s*—\s*why not:\s*(.+)$", re.IGNORECASE)

# unit U24 (ADR 0212 §4, spec phase-b/73 VD2): the optional `## Terms` section, shaped
# like Risks — bounded by the next `##` heading, never by `## Spec Plan`/`## Task File`.
TERMS_RE = re.compile(r"##\s*Terms\s*\n(.*?)(?=\n##\s|\Z)", re.DOTALL)
_TERM_LINE_RE = re.compile(r"^-\s*(.+?)\s*—\s*meaning:\s*(.+?)\s*—\s*source:\s*(.+)$", re.IGNORECASE)

# unit U25 (ADR 0212 §4, spec phase-b/73 VD5): the optional `## Constraints` / `## UX
# intent` sections, same shape and bounding as Terms.
CONSTRAINTS_RE = re.compile(r"##\s*Constraints\s*\n(.*?)(?=\n##\s|\Z)", re.DOTALL)
UX_INTENT_RE = re.compile(r"##\s*UX intent\s*\n(.*?)(?=\n##\s|\Z)", re.DOTALL)
_CONSTRAINT_LINE_RE = re.compile(r"^-\s*(.+?)\s*—\s*source:\s*(.+)$", re.IGNORECASE)
_UX_INTENT_LINE_RE = re.compile(r"^-\s*(.+?)\s*—\s*source:\s*(.+)$", re.IGNORECASE)

# unit U21 (ADR 0208 §2, VD4): the optional `## Risks` section, shaped like Alternatives
# considered. A risk without a non-empty `source` is dropped, not shown (VD3) — the same
# regex both requires and captures it, so a malformed or source-less line simply fails
# the match and is logged, never raised.
# ADR 0247: Design's own risks, a separate heading so `## Risks` (Analysis's) never matches it.
DESIGN_RISKS_RE = re.compile(r"##\s*Design risks\s*\n(.*?)(?=\n##\s|\Z)", re.DOTALL | re.IGNORECASE)
RISKS_RE = re.compile(r"##\s*Risks\s*\n(.*?)(?=\n##\s|\Z)", re.DOTALL | re.IGNORECASE)
# unit U46 (ADR 0240, spec phase-b/89 VD3): an optional trailing criterion number — the
# `source` group is lazy and stops before it, so a line without the suffix matches exactly as before.
_RISK_LINE_RE = re.compile(
    r"^(?:[-*]|\d+[.)])\s*(.+?)\s*—\s*why:\s*(.+?)\s*—\s*source:\s*(.+?)(?:\s*—\s*criterion:\s*(\d+))?\s*$",
    re.IGNORECASE,
)

# unit U34 (ADR 0217 §3, spec phase-b/77 VD2): the Analysis-phase-only required heading —
# a plain bullet list, one criterion per line, no em-dash-delimited fields (unlike every
# other section here, a criterion is a single string, not a structured dict).
# spec phase-b/89 (D6, 2026-10-01): any heading case, and `-`, `*` or `1.` bullets — Claude
# Code's direct submit parses a file a person may have edited by hand.
ACCEPTANCE_CRITERIA_RE = re.compile(r"##\s*Acceptance Criteria\s*\n(.*?)(?=\n##\s|\Z)", re.DOTALL | re.IGNORECASE)
_ACCEPTANCE_CRITERION_LINE_RE = re.compile(r"^(?:[-*]|\d+[.)])\s*(.+)$")

# unit U13 (ADR 0190 §1/§2): the decision ledger's two Format B headings, also before
# `## Spec Plan`. Bounded by the next `##` (for `Decisions required`, the next `##` outside a
# ```flow fence — spec phase-b/98 VD3); searched only in the text ahead of the spec so a
# heading the spec plan itself contains is never read as the ledger.
_DECISIONS_REQUIRED_HEADING_RE = re.compile(r"##\s*Decisions required[ \t\r]*\n")
DECISIONS_VERIFIED_RE = re.compile(r"##\s*Decisions verified\s*\n(.*?)(?=\n##\s|\Z)", re.DOTALL)
_DECISION_REQUIRED_LINE_RE = re.compile(r"^-\s*(?:\[\s*([^\]]*?)\s*\]\s*)?(.+?)\s*—\s*blocks:\s*(.+)$", re.IGNORECASE)
AI_CHOICES_RE = re.compile(r"##\s*AI choices\s*\n(.*?)(?=\n##\s|\Z)", re.DOTALL)
_AI_CHOICE_LINE_RE = re.compile(
    r"^-\s*(.+?)\s*—\s*(?:closed by:\s*(\S+?)\s*—\s*)?ai chose:\s*(.+)$", re.IGNORECASE,
)
_DECISION_CLOSED_LINE_RE = re.compile(r"^-\s*(.+?)\s*—\s*closed by:\s*(\S+)\s*$", re.IGNORECASE)
# The recorded answers the model may cite, as `_append_answer_lines` (the approval id rides
# the label) and `_compose_dossier_learnings_file` (front-matter `origin_id`) write them.
# ADR 0246: the answer line may carry its source — `A (own words, who): …` (phase-b/88 VD5) —
# which the bare `A:` form of this regex never matched, so a recorded option or own-words answer
# could not be cited and its decision stayed open.
_ANSWER_BLOCK_RE = re.compile(r"^\[([^\]·]*?)\s*·\s*([^\]\s]+)\]\s*Q:.*?\nA(?:\s*\([^)\n]*\))?:\s*(.*?)(?=\n\n\[|\n*\Z)", re.MULTILINE | re.DOTALL)
# Same source text as `_ANSWER_BLOCK_RE`, additionally capturing the question line itself —
# used only by `resolve_carried_decisions` (unit U34's Design-phase counterpart to
# `resolve_decision_claims`), which has no model citation to key off and matches a carried
# `decisions_required` row to its answer by question text instead of `origin_id`.
_ANSWER_BLOCK_WITH_QUESTION_RE = re.compile(
    r"^\[([^\]·]*?)\s*·\s*([^\]\s]+)\]\s*Q:\s*(.*?)\nA(?:\s*\([^)\n]*\))?:\s*(.*?)(?=\n\n\[|\n*\Z)", re.MULTILINE | re.DOTALL
)
_LEARNING_BLOCK_RE = re.compile(r"^---\n((?:[a-z_]+:.*\n)+)---\n(.*?)(?=^---\n[a-z_]+:|\Z)", re.MULTILINE | re.DOTALL)
UNRESOLVED_CITATION_WHY = "The cited answer was not found in the recorded answers, so this stays open."

# unit A7 (ADR 0114 §4, VD9; Review Note 2): `_parse_plan_output`'s question loop treats
# ANY stripped line starting with "-" as a new question. An option line must therefore
# use a marker that loop already ignores — "*" — never "-". At most one option per
# question may carry the trailing "(recommended)" marker; it is never preselected as an
# answer (VD9) — only attached to the question dict for the card to show.
_OPTION_LINE_RE = re.compile(r"^\*\s*(.+?)\s*$")
_RECOMMENDED_SUFFIX_RE = re.compile(r"\s*\(recommended\)\s*$", re.IGNORECASE)
# spec phase-b/98 VD2: an option's `users:` / `trade_off:` line, and its ```flow fence.
# A bulleted detail (`- users: …` / `* users: …`) is still a detail, never a question or an option.
_OPTION_DETAIL_RE = re.compile(r"^(?:[-*]\s*)?(users|trade_off):\s*(.*)$", re.IGNORECASE)
# The `##` line that ends a section, as `DECISIONS_VERIFIED_RE` reads it: `##` then whitespace.
_SECTION_END_RE = re.compile(r"^##\s")
_FLOW_FENCE_OPEN = "```flow"
_FLOW_FENCE_CLOSE = "```"


def _fenced_lines(lines: List[str], where: str):
    """Yield `("line", stripped)` per line, or one `("flow", text)` per ```flow fence (spec
    phase-b/98 VD2). Inside a closed fence every line is diagram text — never a question, an
    option or a heading. A diagram line loses the fence line's own leading whitespace, where
    present, and nothing else; trailing blank lines are dropped. A fence with no closing line
    before the next fence or the end ends at the next `## ` line (or there) and is kept, with a
    warning; that heading line is then yielded as a line."""
    i, n = 0, len(lines)
    while i < n:
        raw = lines[i]
        if raw.strip() != _FLOW_FENCE_OPEN:
            yield "line", raw.strip()
            i += 1
            continue
        indent = raw[: len(raw) - len(raw.lstrip())]
        end = i + 1
        while end < n and lines[end].strip() not in (_FLOW_FENCE_CLOSE, _FLOW_FENCE_OPEN):
            end += 1
        closed = end < n and lines[end].strip() == _FLOW_FENCE_CLOSE
        if not closed:
            heading = next((j for j in range(i + 1, end) if _SECTION_END_RE.match(lines[j].lstrip())), None)
            if heading is not None:
                end = heading
            logger.warning(
                "feature_planning._parse_plan_output: an unclosed ```flow fence in %s was kept "
                "as a diagram up to line %d.", where, end,
            )
        body = [l[len(indent):] if indent and l.startswith(indent) else l for l in lines[i + 1:end]]
        while body and not body[-1].strip():
            body.pop()
        yield "flow", "\n".join(body)
        i = end + 1 if closed else end


def _parse_option_line(line: str) -> Optional[Dict[str, Any]]:
    """`* <text>` / `* <text> (recommended)` → `{text, recommended}`; None when not an option
    line or when its text is empty (unit A7)."""
    option_match = _OPTION_LINE_RE.match(line)
    if not option_match:
        return None
    option_text = _RECOMMENDED_SUFFIX_RE.sub("", option_match.group(1)).strip()
    if not option_text:
        return None
    return {"text": option_text, "recommended": bool(_RECOMMENDED_SUFFIX_RE.search(option_match.group(1)))}


def _attach_option_detail(item: Optional[dict], key: str, value: str) -> None:
    """Put `users` / `trade_off` / `flow` on the item's last option (spec phase-b/98 VD2). A
    detail before any option is skipped with a warning (the A7 discipline); empty is dropped."""
    options = (item or {}).get("options")
    if not options:
        logger.warning(
            "feature_planning._parse_plan_output: a %r line appeared before any option and "
            "was skipped.", key,
        )
        return
    if value:
        options[-1][key] = value


def _keep_first_recommended(options: List[dict], question: Any) -> None:
    """unit A7 (ADR 0114 §4, VD9): more than one option marked recommended keeps the first
    and unmarks the rest, logging a warning naming the question — degrade, never break."""
    recommended_indices = [i for i, o in enumerate(options) if o.get("recommended")]
    if len(recommended_indices) > 1:
        for i in recommended_indices[1:]:
            options[i]["recommended"] = False
        logger.warning(
            "feature_planning._parse_plan_output: multiple options marked "
            "recommended for question %r — keeping the first, unmarking the rest.",
            question,
        )

def _parse_alternatives(block: str) -> List[dict]:
    """Each line is `- <alternative> — why not: <reason>`; a line missing the marker is
    skipped with a warning naming it, never dropped silently and never allowed to fail
    the parse (task 01 step 3)."""
    alternatives: List[dict] = []
    for line in block.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        match = _ALTERNATIVE_LINE_RE.match(line)
        if not match:
            logger.warning(
                "feature_planning._parse_plan_output: malformed 'Alternatives "
                "considered' line skipped (expected '- <alternative> — why not: "
                "<reason>'): %r",
                line,
            )
            continue
        alternatives.append({"alternative": match.group(1).strip(), "why_not": match.group(2).strip()})
    return alternatives


def _parse_risks(block: str) -> List[dict]:
    """Each line is `- <risk> — why: <why> — source: <source>`; a line missing the
    marker, or with an empty `source`, is dropped with a warning naming it — a risk
    without a source is never shown (unit U21, ADR 0208 §2, VD3)."""
    risks: List[dict] = []
    for line in block.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        match = _RISK_LINE_RE.match(line)
        if not match or not match.group(3).strip():
            logger.warning(
                "feature_planning._parse_plan_output: malformed or source-less "
                "'Risks' line dropped (expected '- <risk> — why: <why> — source: "
                "<source>'): %r",
                line,
            )
            continue
        risk = {
            "risk": match.group(1).strip(),
            "why": match.group(2).strip(),
            "source": match.group(3).strip(),
        }
        if match.group(4):
            risk["criterion"] = int(match.group(4))
        risks.append(risk)
    return risks


def _parse_acceptance_criteria(block: str) -> List[str]:
    """Each line is `- <criterion>`; a line missing the marker is skipped with a warning
    naming it, never dropped silently and never allowed to fail the parse (unit U34,
    ADR 0217 §3, mirrors `_parse_alternatives`'s discipline but for a plain string)."""
    criteria: List[str] = []
    for line in block.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        match = _ACCEPTANCE_CRITERION_LINE_RE.match(line)
        if not match:
            logger.warning(
                "feature_planning._parse_plan_output: malformed 'Acceptance Criteria' "
                "line skipped (expected '- <criterion>'): %r",
                line,
            )
            continue
        criteria.append(match.group(1).strip())
    return criteria


def _parse_terms(block: str) -> List[dict]:
    """Each line is `- <term> — meaning: <meaning> — source: <source>`; a line missing the
    marker, or with an empty `source`, is dropped with a warning naming it — a term without
    a source is never shown (unit U24, ADR 0212 §4, VD2; mirrors `_parse_risks`)."""
    terms: List[dict] = []
    for line in block.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        match = _TERM_LINE_RE.match(line)
        if not match or not match.group(3).strip():
            logger.warning(
                "feature_planning._parse_plan_output: malformed or source-less "
                "'Terms' line dropped (expected '- <term> — meaning: <meaning> — "
                "source: <source>'): %r",
                line,
            )
            continue
        terms.append({
            "term": match.group(1).strip(),
            "meaning": match.group(2).strip(),
            "source": match.group(3).strip(),
        })
    return terms


def _parse_constraints(block: str) -> List[dict]:
    """Each line is `- <constraint> — source: <source>`; a line missing the marker, or
    with an empty `source`, is dropped with a warning naming it (unit U25, ADR 0212 §4,
    VD5; mirrors `_parse_terms`)."""
    constraints: List[dict] = []
    for line in block.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        match = _CONSTRAINT_LINE_RE.match(line)
        if not match or not match.group(2).strip():
            logger.warning(
                "feature_planning._parse_plan_output: malformed or source-less "
                "'Constraints' line dropped (expected '- <constraint> — source: "
                "<source>'): %r",
                line,
            )
            continue
        constraints.append({"constraint": match.group(1).strip(), "source": match.group(2).strip()})
    return constraints


def _parse_ux_intent(block: str) -> List[dict]:
    """Each line is `- <intent> — source: <source>`; a line missing the marker, or with
    an empty `source`, is dropped with a warning naming it (unit U25, ADR 0212 §4, VD5;
    mirrors `_parse_terms`)."""
    ux_intent: List[dict] = []
    for line in block.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        match = _UX_INTENT_LINE_RE.match(line)
        if not match or not match.group(2).strip():
            logger.warning(
                "feature_planning._parse_plan_output: malformed or source-less "
                "'UX intent' line dropped (expected '- <intent> — source: "
                "<source>'): %r",
                line,
            )
            continue
        ux_intent.append({"intent": match.group(1).strip(), "source": match.group(2).strip()})
    return ux_intent


def _parse_decisions(head: str) -> tuple:
    """Open rows and closure claims from the text ahead of `## Spec Plan`. A malformed line
    is skipped with a warning, never fatal (the alternatives discipline)."""
    required: List[dict] = []
    claims: List[dict] = []
    # spec phase-b/98 VD3: a row may carry option lines and their details (VD2). The section
    # ends at the next `##` line outside a ```flow fence, so a diagram line never cuts it.
    req = _DECISIONS_REQUIRED_HEADING_RE.search(head)
    for kind, line in _fenced_lines(head[req.end():].splitlines() if req else [], "Decisions required"):
        if kind == "flow":
            _attach_option_detail(required[-1] if required else None, "flow", line)
            continue
        if _SECTION_END_RE.match(line):
            break
        if not line:
            continue
        detail = _OPTION_DETAIL_RE.match(line)
        if detail:
            _attach_option_detail(required[-1] if required else None, detail.group(1).lower(), detail.group(2).strip())
            continue
        if line.startswith("*"):
            option = _parse_option_line(line)
            if option is None:
                continue
            if not required:
                logger.warning("feature_planning._parse_plan_output: an option line appeared before any 'Decisions required' row and was skipped: %r", line)
                continue
            required[-1].setdefault("options", []).append(option)
            continue
        m = _DECISION_REQUIRED_LINE_RE.match(line)
        if not m:
            logger.warning("feature_planning._parse_plan_output: malformed 'Decisions required' line skipped: %r", line)
            continue
        required.append({
            "question": m.group(2).strip(),
            "owner_persona": (m.group(1) or "").strip() or "unassigned",
            "why_blocks": m.group(3).strip(),
        })
    for row in required:
        if row.get("options"):
            _keep_first_recommended(row["options"], row["question"])
    ver = DECISIONS_VERIFIED_RE.search(head)
    for line in (ver.group(1).splitlines() if ver else []):
        line = line.strip()
        if not line:
            continue
        m = _DECISION_CLOSED_LINE_RE.match(line)
        if not m:
            logger.warning("feature_planning._parse_plan_output: malformed 'Decisions verified' line skipped: %r", line)
            continue
        claims.append({"question": m.group(1).strip(), "origin_id": m.group(2).strip()})
    return required, claims


def _parse_ai_choices(text: str) -> List[dict]:
    """ADR 0246 (D4): `## AI choices` lines — `- <question> — closed by: <id> — ai chose: <pick>`
    (the `closed by` part is optional, for older output). A malformed line is skipped; the choice
    only ever attaches to a row whose recorded answer is a delegation."""
    block = AI_CHOICES_RE.search(text)
    out: List[dict] = []
    for line in (block.group(1).splitlines() if block else []):
        m = _AI_CHOICE_LINE_RE.match(line.strip())
        if m:
            out.append({"question": m.group(1).strip(), "origin_id": (m.group(2) or "").strip(),
                        "ai_choice": m.group(3).strip()})
    return out


def attach_ai_choices(rows: List[dict], choices: List[dict]) -> List[dict]:
    """ADR 0246 (D4): a verified row whose recorded answer is "AI can decide" is marked
    `delegated_to_ai`, with the model's stated pick as `ai_choice` ("" when it stated none) —
    shown to the signer as the AI's choice, never as a person's answer.

    A pick is matched to its row by the cited answer id first, then by question text (the model
    may reword a long question), then — when exactly one delegated row and one pick are left —
    to each other."""
    choices = [c for c in choices if c.get("ai_choice")
               and not _normalize_ledger_question_text(c["ai_choice"]).startswith("ai can decide")]
    by_id = {c["origin_id"]: c for c in choices if c.get("origin_id")}
    by_question = {_normalize_ledger_question_text(c["question"]): c for c in choices}
    used: set = set()
    unmatched: List[dict] = []
    for row in rows:
        if not _normalize_ledger_question_text(row.get("answer", "")).startswith("ai can decide"):
            continue
        row["delegated_to_ai"] = True
        pick = by_id.get(row.get("origin_id") or "") or by_question.get(
            _normalize_ledger_question_text(row.get("question", "")))
        if pick is not None and id(pick) not in used:
            used.add(id(pick))
            row["ai_choice"] = pick["ai_choice"]
        else:
            row["ai_choice"] = ""
            unmatched.append(row)
    left = [c for c in choices if id(c) not in used]
    if len(unmatched) == 1 and len(left) == 1:
        unmatched[0]["ai_choice"] = left[0]["ai_choice"]
        unmatched = []
    for row in unmatched:
        logger.warning("feature_planning.attach_ai_choices: no AI pick stated for %r", row.get("question"))
    return rows


def resolve_decision_claims(claims: List[dict], answers_text: str, learnings_text: str) -> tuple:
    """Turn the model's closure claims into `decisions_verified` rows (unit U13, ADR 0190 §2,
    Review Note 3): the answer, its persona and the origin id come from the recorded answer
    the claim cites — never from the model. A claim whose id is not in the record is not a
    closure; it comes back as an open row instead. Returns (verified, still_open)."""
    recorded: Dict[str, tuple] = {}
    for m in _ANSWER_BLOCK_RE.finditer(answers_text or ""):
        recorded.setdefault(m.group(2), (m.group(3).strip(), m.group(1).strip()))
    for m in _LEARNING_BLOCK_RE.finditer(learnings_text or ""):
        meta = dict(
            (k.strip(), v.strip()) for k, _, v in (ln.partition(":") for ln in m.group(1).splitlines())
        )
        if meta.get("origin_id"):
            recorded.setdefault(meta["origin_id"], (m.group(2).strip(), meta.get("author_persona", "")))
    verified: List[dict] = []
    still_open: List[dict] = []
    for claim in claims:
        hit = recorded.get(claim["origin_id"])
        if hit and hit[0]:
            verified.append({
                "question": claim["question"], "answer": hit[0],
                "closed_by_persona": hit[1] or "unassigned", "origin_id": claim["origin_id"],
            })
        else:
            still_open.append({
                "question": claim["question"], "owner_persona": "unassigned",
                "why_blocks": UNRESOLVED_CITATION_WHY,
            })
    return verified, still_open


def _normalize_ledger_question_text(text: str) -> str:
    """Deterministic string equality only, mirroring `plan_submissions._normalize_question_text`'s
    own logic without importing across the agent_core -> agent_monitoring boundary. A miss just
    leaves the row open, which is today's (safe) behaviour either way."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", (text or "").strip().casefold())).strip()


def resolve_carried_decisions(carried_required: List[dict], answers_text: str) -> tuple:
    """The Design-phase counterpart to `resolve_decision_claims` (unit U34, ADR 0217 §3): the
    Design prompt is never asked to emit `## Decisions verified` citations (it must not re-author
    anything the signed Analysis packet already settled), so a carried-forward `decisions_required`
    row has no model claim to resolve. Instead it is matched to a recorded answer by normalized
    question text — the Design handover renders these rows verbatim into the model's context, so a
    Design-round question addressing one is repeating that text, not inventing new phrasing. The
    answer, persona and origin id still come only from the recorded answer, never the model.
    Returns (verified, still_open)."""
    recorded: Dict[str, tuple] = {}
    for m in _ANSWER_BLOCK_WITH_QUESTION_RE.finditer(answers_text or ""):
        key = _normalize_ledger_question_text(m.group(3))
        recorded.setdefault(key, (m.group(4).strip(), m.group(1).strip(), m.group(2).strip()))
    verified: List[dict] = []
    still_open: List[dict] = []
    for row in carried_required:
        hit = recorded.get(_normalize_ledger_question_text(row.get("question", "")))
        if hit and hit[0]:
            verified.append({
                "question": row["question"], "answer": hit[0],
                "closed_by_persona": hit[1] or "unassigned", "origin_id": hit[2],
            })
        else:
            still_open.append(row)
    return verified, still_open


def parse_criteria_and_risks(text: str) -> Tuple[List[str], List[dict]]:
    """`## Acceptance Criteria` and `## Risks` out of a whole reply or spec file — the one
    parser for the hosted Analysis reply and Claude Code's direct submit (`submit-plan`).
    Unit U46 (ADR 0240, VD3): a risk's `criterion` must name a criterion that exists; out
    of range, only the number is dropped — the risk is kept (Review Note 2)."""
    accept_match = ACCEPTANCE_CRITERIA_RE.search(text)
    risks_match = RISKS_RE.search(text)
    acceptance_criteria = _parse_acceptance_criteria(accept_match.group(1)) if accept_match else []
    risks = _parse_risks(risks_match.group(1)) if risks_match else []
    for risk in risks:
        if "criterion" in risk and not 1 <= risk["criterion"] <= len(acceptance_criteria):
            logger.warning(
                "feature_planning._parse_plan_output: risk %r names criterion %d, outside "
                "1..%d — the number is dropped, the risk is kept",
                risk["risk"], risk["criterion"], len(acceptance_criteria),
            )
            del risk["criterion"]
    return acceptance_criteria, risks

def _parse_plan_output(text: str, phase: str = "full") -> FeaturePlanResult:
    spec_match = SPEC_RE.search(text)
    task_match = TASK_RE.search(text)
    accept_match = ACCEPTANCE_CRITERIA_RE.search(text)
    # unit U34 (ADR 0217 §3, spec phase-b/77): the Analysis format never contains
    # `## Spec Plan`/`## Task File` — routing on those two would misread a well-formed
    # Analysis response as a clarifying-questions response. Route on the heading that
    # format actually requires instead; every other phase keeps the original routing.
    planned = bool(accept_match) if phase == "analysis" else bool(spec_match or task_match)
    if planned:
        summary_match = PLAIN_SUMMARY_RE.search(text)
        alt_match = ALTERNATIVES_RE.search(text)
        terms_match = TERMS_RE.search(text)
        constraints_match = CONSTRAINTS_RE.search(text)
        ux_intent_match = UX_INTENT_RE.search(text)
        design_risks_match = DESIGN_RISKS_RE.search(text)
        head = text[: spec_match.start()] if spec_match else text
        required, claims = _parse_decisions(head)
        acceptance_criteria, risks = parse_criteria_and_risks(text)
        return FeaturePlanResult(
            status="planned",
            spec_plan=spec_match.group(1).strip() if spec_match else "",
            task_file=task_match.group(1).strip() if task_match else "",
            plain_summary=summary_match.group(1).strip() if summary_match else "",
            alternatives=_parse_alternatives(alt_match.group(1)) if alt_match else [],
            risks=risks,
            design_risks=_parse_risks(design_risks_match.group(1)) if design_risks_match else [],
            terms=_parse_terms(terms_match.group(1)) if terms_match else [],
            constraints=_parse_constraints(constraints_match.group(1)) if constraints_match else [],
            ux_intent=_parse_ux_intent(ux_intent_match.group(1)) if ux_intent_match else [],
            acceptance_criteria=acceptance_criteria,
            decisions_required=required,
            decisions_closed_claims=claims,
            ai_choices=_parse_ai_choices(text),
            raw_output=text,
        )

    clarify_match = CLARIFY_RE.search(text)
    questions: List[dict] = []
    if clarify_match:
        # spec phase-b/98 VD2: a ```flow fence is read first, so a diagram line that starts
        # with "-", "*" or "##" never becomes a question, an option or a heading.
        for kind, line in _fenced_lines(clarify_match.group(1).splitlines(), "Clarifying Questions"):
            if kind == "flow":
                _attach_option_detail(questions[-1] if questions else None, "flow", line)
                continue
            if not line:
                continue
            detail = _OPTION_DETAIL_RE.match(line)
            if detail:
                _attach_option_detail(questions[-1] if questions else None, detail.group(1).lower(), detail.group(2).strip())
                continue
            if not line.startswith("-"):
                # unit A7 (ADR 0114 §4, Review Note 2): an option line ("* ...") never
                # starts with "-", so it never reaches the question branch below. A
                # stray option before any question is skipped with a warning; anything
                # else non-option is ignored, mirroring the pre-A7 discipline.
                option = _parse_option_line(line)
                if option is None:
                    continue
                if not questions:
                    logger.warning(
                        "feature_planning._parse_plan_output: an option line appeared "
                        "before any clarifying question and was skipped: %r",
                        line,
                    )
                    continue
                questions[-1].setdefault("options", []).append(option)
                continue
            body = line.lstrip("-").strip()
            if not body:
                continue
            match = _QUESTION_LINE_RE.match(line)
            raw_tag = match.group(1) if match else None
            question_text = match.group(2).strip() if match else body
            # unit U16 (ADR 0197 §3): the tag is `persona` (legacy), `persona|kind`, or
            # unit U36 (ADR 0218 VD1) `persona|kind|target_stage`. Parse-time validates
            # persona, kind, and target_stage INDEPENDENTLY against their own
            # vocabularies — never their combination, which is an open-time-only check
            # (ADR 0197 §3) even when the parts are individually in-vocabulary.
            raw_persona, _, raw_rest = (raw_tag or "").partition("|")
            raw_kind, _, raw_target_stage = raw_rest.partition("|")
            persona = raw_persona.strip().lower() or None
            kind = raw_kind.strip().lower() or None
            target_stage = raw_target_stage.strip().lower() or None
            if persona and persona not in GATE_QUESTION_PERSONAS:
                logger.warning(
                    "feature_planning._parse_plan_output: out-of-vocabulary persona tag "
                    "%r on a clarifying question — the question is kept, its persona and "
                    "kind left unset for the assignment fallback chain.",
                    raw_persona,
                )
                persona = None
                kind = None
            if kind and kind not in QUESTION_KIND_OWNERS:
                logger.warning(
                    "feature_planning._parse_plan_output: out-of-vocabulary kind tag %r "
                    "on a clarifying question — the question is kept, its persona and "
                    "kind left unset for the assignment fallback chain.",
                    raw_kind,
                )
                persona = None
                kind = None
            # unit U36 (ADR 0218 VD1/VD2): an unknown or absent `target_stage` degrades
            # to VD2's default for this producing mechanism — logged only when the tag
            # named something out-of-vocabulary, never a raised exception.
            from agent_monitoring.api._helpers import REQUEST_STAGES

            if target_stage and target_stage not in REQUEST_STAGES:
                logger.warning(
                    "feature_planning._parse_plan_output: out-of-vocabulary target_stage "
                    "tag %r on a clarifying question — falling back to this call's "
                    "default.",
                    raw_target_stage,
                )
                target_stage = None
            if not target_stage:
                target_stage = default_target_stage("plan", phase=phase)
            question: Dict[str, Optional[str]] = {"question": question_text, "persona": persona}
            if kind:
                question["kind"] = kind
            question["target_stage"] = target_stage
            questions.append(question)

        # unit A7 (ADR 0114 §4, VD9, task 03 step 3): the model's mistakes degrade, they
        # never break — more than one option marked recommended keeps the first and
        # unmarks the rest, logging a warning naming the question.
        for q in questions:
            if q.get("options"):
                _keep_first_recommended(q["options"], q.get("question"))
    return FeaturePlanResult(status="needs_clarification", questions=questions, raw_output=text)


class FeaturePlanningAgent(BaseAgent):
    """Feature Planning Agent.

    Takes a plain-language feature request and, using Product Understanding's repo
    context and the product constitution, produces a Spec Plan + Task File before any
    code is written — or a short list of clarifying questions if the request is
    underspecified. Pulled forward from Phase 2 into the wedge's six-agent loop; scoped
    narrow (single-repo, plain-language input, human approves the resulting task file
    before FeatureBuildAgent acts on it).
    """

    def __init__(self, llm_client: LLMClient, prompt_dir: Optional[Path] = None, pick_client: Optional[LLMClient] = None):
        super().__init__(llm_client)
        self.prompt_dir = prompt_dir
        # spec phase-b/96 VD6: the pick call's own client (low effort, 8000 tokens), injected
        # by the caller like the plan client (N4).
        self.pick_client = pick_client

    def execute(
        self,
        context: ContextBus,
        phase: str = "full",
        analysis_handover_text: Optional[str] = None,
        apply_choice: Optional[Callable] = None,
    ) -> None:
        """`apply_choice` (spec phase-b/96) re-fills the repo-docs slot, its overflow and its
        manifest row from `context.metadata["repo_docs_choice"]`; the caller injects it so
        this agent never imports the run's loader."""
        if not context.feature_request:
            raise ValueError("ContextBus is missing 'feature_request'. Cannot plan a feature.")
        if not context.product_understanding:
            raise ValueError("ContextBus is missing 'product_understanding'. Run ProductUnderstandingAgent first.")

        # unit U34 (ADR 0217 §3, spec phase-b/77 VD2): one prompt format per phase, not a
        # second agent class. An on-disk `system.md` override (below), if present, still
        # applies to every phase — pre-existing behaviour, unchanged by this unit.
        system_prompt = {
            "analysis": ANALYSIS_SYSTEM_PROMPT,
            "design": DESIGN_SYSTEM_PROMPT,
        }.get(phase, DEFAULT_SYSTEM_PROMPT)
        user_template = DEFAULT_USER_TEMPLATE

        prompt_path = self.prompt_dir or (Path(__file__).parent.parent / "prompts" / "feature_planning")
        sys_file = prompt_path / "system.md"
        user_file = prompt_path / "user_template.md"
        if sys_file.is_file():
            try:
                system_prompt = sys_file.read_text(encoding="utf-8")
            except Exception as e:
                logger.warning(f"Failed to read system prompt file: {e}")
        if user_file.is_file():
            try:
                user_template = user_file.read_text(encoding="utf-8")
            except Exception as e:
                logger.warning(f"Failed to read user template file: {e}")

        pu_context_json = context.product_understanding.render_for_prompt()
        rules_text = "\n".join(context.product_understanding.rules) if context.product_understanding.rules else self._full_rules_fallback(context)
        # ADR 0238 (spec phase-b/87 VD4): the run's loader fills these slots under its caps.
        # A call without the loader still gets the argv answers/learnings files, each in its
        # own slot — learnings appear once, never appended to the answers (Review Note 2).
        # unit U13: the learnings stay prompt-visible so a decision row can cite one by the
        # `origin_id` in its front matter.
        slots = context.metadata.get("run_inputs_slots")
        if slots is None:
            slots = {
                "CLARIFYING_ANSWERS": context.metadata.get("clarifying_answers"),
                "DOSSIER_LEARNINGS": context.metadata.get("dossier_learnings"),
            }

        def _slot(key: str) -> str:
            return slots.get(key) or "(none)"

        # spec phase-b/96 VD6/VD10: with no saved choice, one small call adjusts the rule's pages.
        choice = context.metadata.get("repo_docs_choice") if apply_choice else None
        if choice is not None and not choice["saved"] and choice["toc_keys"]:
            self._pick(context, choice, slots)
            self._fill(choice, apply_choice)

        # Same rendering the Change Impact prompt uses for this field, so a planner and a
        # reviewer read an incident the same way (G1.1, ADR 0122 §5).
        past_incidents = (
            "\n".join(record.model_dump_json(indent=2) for record in context.past_incidents)
            if context.past_incidents
            else "(none)"
        )
        notes_cache: dict = {}

        def _plan_call() -> str:
            # ADR 0247 (split, never cut — ADR 0244 §7): text past a cap is read whole in a
            # separate pass and arrives as notes, so no ticked page or brief decision is lost.
            reading_notes = self._read_overflow(context, slots, notes_cache)
            user_content = (
                user_template.replace("{{FEATURE_REQUEST}}", context.feature_request)
                .replace("{{CLARIFYING_ANSWERS}}", _slot("CLARIFYING_ANSWERS"))
                .replace("{{DOSSIER_LEARNINGS}}", _slot("DOSSIER_LEARNINGS"))
                .replace("{{REPO_DOCS_TOC}}", _slot("REPO_DOCS_TOC"))
                .replace("{{REPO_DOCS}}", _slot("REPO_DOCS"))
                .replace("{{FEATURE_BRIEF}}", _slot("FEATURE_BRIEF"))
                .replace("{{SESSION_DIGESTS}}", _slot("SESSION_DIGESTS"))
                .replace("{{BUILD_COMMANDS}}", _slot("BUILD_COMMANDS"))
                .replace("{{GATE_CONDITIONS}}", _slot("GATE_CONDITIONS"))
                .replace("{{READING_NOTES}}", reading_notes or "(none)")
                .replace("{{PU_CONTEXT}}", pu_context_json)
                .replace("{{PAST_INCIDENTS}}", past_incidents)
                .replace("{{PRODUCT_RULES}}", rules_text or "(none)")
                .replace("{{ANALYSIS_HANDOVER}}", analysis_handover_text or "(none)")
            )
            logger.info(f"Calling LLM ({self.llm_client.config.model}) for Feature Planning...")
            context.prompt_hash = effective_prompt_hash(system_prompt, user_content)
            reply = self.llm_client.call(system_prompt, user_content)
            context.accumulate_llm_usage(getattr(self.llm_client, "last_usage", None))
            if choice is not None:
                choice["plan_calls"] += 1
            return reply

        # spec phase-b/96 VD7: the plan may ask for pages once; a second ask is recorded only.
        output, asks = split_pages_still_needed(_plan_call())
        if choice is not None:
            read = {key for key, _ in choice["chosen"]}
            fetched: List[str] = []
            for key in dict.fromkeys(asks):
                if key in choice["toc_keys"] and key not in read:
                    fetched.append(key)
                else:
                    note = "already read" if key in read else "not in the table of contents"
                    choice["ignored_asks"].append({"key": key, "note": note})
            if fetched:
                choice["chosen"] += [[key, "plan asked"] for key in fetched]
                self._fill(choice, apply_choice)
                output, asks = split_pages_still_needed(_plan_call())
                choice["ignored_asks"] += [{"key": key, "note": "second ask"} for key in dict.fromkeys(asks)]
            self._fill(choice, apply_choice)
        context.feature_plan = _parse_plan_output(output, phase=phase)

    def _pick(self, context: ContextBus, choice: dict, slots: dict) -> None:
        """VD6: one call returns keys to add and remove. Any fault raises `RepoDocsPickError`."""
        client = self.pick_client or self.llm_client
        user = (
            f"## Feature request\n\n{context.feature_request}\n\n"
            f"## Feature brief\n\n{slots.get('FEATURE_BRIEF') or '(none)'}\n\n"
            f"## Table of contents\n\n{slots.get('REPO_DOCS_TOC') or ''}\n"
        )
        logger.info(f"Calling LLM ({client.config.model}) to choose repo-docs pages...")
        choice["pick_calls"] = 1
        try:
            reply = client.call(PICK_SYSTEM_PROMPT, user)
        except Exception as exc:  # noqa: BLE001 - any client failure fails the run (ADR 0238 VD8)
            raise RepoDocsPickError(f"the call failed: {exc}") from exc
        context.accumulate_llm_usage(getattr(client, "last_usage", None))
        add, remove = _parse_pick(reply, set(choice["toc_keys"]), set(choice["fixed_keys"]))
        chosen = [kr for kr in choice["chosen"] if kr[0] not in remove]
        have = {key for key, _ in chosen}
        choice["chosen"] = chosen + [[key, "picker"] for key in dict.fromkeys(add) if key not in have]

    @staticmethod
    def _fill(choice: dict, apply_choice: Callable) -> None:
        chosen = {key for key, _ in choice["chosen"]}
        choice["skipped"] = [key for key in choice["toc_keys"] if key not in chosen]
        apply_choice(
            [tuple(kr) for kr in choice["chosen"]], choice["skipped"], choice["gone"], choice["ignored_asks"],
            pick_calls=choice["pick_calls"], plan_calls=max(choice["plan_calls"], 1),
        )

    def _read_overflow(self, context: ContextBus, slots: dict, cache: Optional[dict] = None) -> str:
        """One model call per `READING_PASS_CHUNK_CHARS` of text the run's caps left out of the
        prompt (ADR 0247). Returns the notes, labelled by what they came from, and records the
        characters read on the matching manifest rows. A failed call raises — the run fails
        loudly, there is no fallback to planning without them (ADR 0238 VD8). Chosen repo-docs
        pages past the slot get VD8's instruction and notes capped per part; `cache` lets a
        second plan call reuse the notes of text it already read."""
        overflow = slots.get("OVERFLOW") or []
        if not overflow:
            return ""
        cache = {} if cache is None else cache
        grouped: dict = {}
        for item in overflow:
            grouped.setdefault(item["key"], []).append(item["text"])
        manifest_rows = {r["key"]: r for r in (context.metadata.get("context_manifest") or {}).get("inputs", [])}
        chosen_pages = "chosen" in manifest_rows.get("repo_docs", {})
        notes: List[str] = []
        for key, texts in grouped.items():
            body = "\n\n".join(texts)
            capped = key == "repo_docs" and chosen_pages
            if (key, body) not in cache:
                parts: List[str] = []
                chunks = [body[i:i + READING_PASS_CHUNK_CHARS] for i in range(0, len(body), READING_PASS_CHUNK_CHARS)]
                for n, chunk in enumerate(chunks, 1):
                    user = (
                        f"## Feature request\n\n{context.feature_request}\n\n"
                        f"## Text to read ({READING_PASS_LABELS.get(key, key)}, part {n} of {len(chunks)})\n\n{chunk}"
                    )
                    logger.info(f"Calling LLM ({self.llm_client.config.model}) for the reading pass: {key} {n}/{len(chunks)}")
                    reply = self.llm_client.call(REPO_DOCS_PASS_SYSTEM_PROMPT if capped else READING_PASS_SYSTEM_PROMPT, user)
                    context.accumulate_llm_usage(getattr(self.llm_client, "last_usage", None))
                    reply = reply.strip()[:REPO_DOCS_NOTES_CHARS] if capped else reply.strip()
                    if reply:
                        parts.append(f"### {READING_PASS_LABELS.get(key, key)} — part {n} of {len(chunks)}\n\n{reply}")
                cache[(key, body)] = parts
            notes += cache[(key, body)]
            if key in manifest_rows:
                manifest_rows[key]["pass_chars"] = len(body)
        return "\n\n".join(notes)

    def _full_rules_fallback(self, context: ContextBus) -> str:
        """PU's scoped rule extraction is keyword-matched against modified files; a
        feature request usually has no modified files yet, so fall back to the whole
        product-rules.md rather than showing the planner an empty rules section."""
        repo_root = Path(context.metadata.get("repo_root", ".")).resolve()
        from agent_core.agents.onboarding import resolve_repo_profile_dir

        rules_file = resolve_repo_profile_dir(repo_root) / "AGENTS.md"
        if rules_file.is_file():
            try:
                return rules_file.read_text(encoding="utf-8")
            except Exception as e:
                logger.warning(f"Failed to read fallback product rules file: {e}")
        return ""
