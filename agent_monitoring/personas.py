"""The one authored persona roster (unit D15, ADR 0104 §7, VD2/VD12, spec phase-d/23
`tasks/01`).

**This module transcribes `docs/product/personas.md` § Roster — it does not choose the
roster.** Before this task the eight personas were hand-listed in four places that
disagreed: `agent_monitoring/api/_helpers.py::DOSSIER_PERSONAS` (7) +
`ALLOWED_ORG_PERSONAS` (1), `agent_core/agents/product_understanding.py`'s
`REQUIRED_PERSONA_VOCABULARY` (8, hand-copied), and `docs/product/personas.md` itself (a
**different** 8 — it carried `developer` and `platform_admin`, and carried none of
`architect`, `ux_designer`, `sre_ops`). Every one of those now derives from `PERSONAS`
below; a renamed persona or an added one needs an edit here and nowhere else.

**A leaf module, deliberately** (VD12) — a sibling of `agent_monitoring/packet_types.py`,
which is the proven precedent for a registry both the hosted API and the execution
runtime (`agent_core`) read. `agent_monitoring/personas.py` imports nothing from
`agent_monitoring/api/`; `agent_core` importing it does not pull in the hosted API layer.

**`scope` is real and load-bearing** (ADR 0063): `dossier` personas are claimed per
dossier (`dossiers.claims_json`); `org` personas — `sre_ops` alone today — are assigned
once per org (`org_personas`) and reused across every dossier. One roster with a `scope`
field, not one flat list that erases that distinction.

**"Does not normally own", never "never owns"** (VD2) — every organisation has
exceptions, and an absolute rule is one people quietly route around.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Tuple


@dataclass(frozen=True)
class PersonaSpec:
    key: str
    display_name: str
    scope: str  # "dossier" | "org"
    owns: Tuple[str, ...]
    does_not_normally_own: Tuple[str, ...]

    def as_dict(self) -> dict:
        return {
            "key": self.key,
            "display_name": self.display_name,
            "scope": self.scope,
            "owns": list(self.owns),
            "does_not_normally_own": list(self.does_not_normally_own),
        }


# Declaration order matches `docs/product/personas.md` § Roster. Nine entries: the seven
# existing `DOSSIER_PERSONAS` keys, the one existing `ALLOWED_ORG_PERSONAS` key
# (`sre_ops`), and `security_compliance` (new, ADR 0104 §7 — joins the vocabulary only,
# no gate, no section flip, no approval type; spec Review Note 5).
PERSONAS: Dict[str, PersonaSpec] = {
    "business_stakeholder": PersonaSpec(
        key="business_stakeholder",
        display_name="Business Stakeholder",
        scope="dossier",
        owns=("Scope/priority worth building", "§01, the dossier go/no-go"),
        does_not_normally_own=("Technical feasibility", "Test adequacy"),
    ),
    "product_manager": PersonaSpec(
        key="product_manager",
        display_name="Product Manager",
        scope="dossier",
        owns=("Spec matches intent", "§03"),
        does_not_normally_own=("Architecture decisions", "UI/UX correctness"),
    ),
    "domain_expert": PersonaSpec(
        key="domain_expert",
        display_name="Domain Expert",
        scope="dossier",
        owns=("Business-rule / edge-case correctness", "§12, the Glossary"),
        does_not_normally_own=("Scope/priority", "Architecture decisions"),
    ),
    "tech_lead": PersonaSpec(
        key="tech_lead",
        display_name="Tech Lead",
        scope="dossier",
        owns=(
            "Escalation on a blast-radius-flagged change",
            "§11 (Change Impact / Incident Learning)",
        ),
        does_not_normally_own=("Architecture decisions", "Deployment/operability"),
    ),
    "qa_test_owner": PersonaSpec(
        key="qa_test_owner",
        display_name="QA / Test Owner",
        scope="dossier",
        owns=("Test adequacy before merge", "§10, the `test_plan` packet"),
        does_not_normally_own=("Scope/priority", "Architecture decisions"),
    ),
    "architect": PersonaSpec(
        key="architect",
        display_name="Architect",
        scope="dossier",
        owns=(
            "Architecture decisions (arc42 02, 04, 05, 06, 08, 09)",
            "§05 when a dossier amends it",
            "the `repo_handoff` packet",
        ),
        does_not_normally_own=("Deployment/operability", "Non-negotiable constraints"),
    ),
    "ux_designer": PersonaSpec(
        key="ux_designer",
        display_name="UX Designer",
        scope="dossier",
        owns=("UI/UX correctness for frontend-touching diffs", "the `ux_intent` packet"),
        does_not_normally_own=("Spec intent", "Test adequacy"),
    ),
    "sre_ops": PersonaSpec(
        key="sre_ops",
        display_name="SRE / Ops",
        scope="org",
        owns=(
            "Deployment view (arc42 07); operability of what ships",
            "every Track C `cloud_change` proposal gate",
        ),
        does_not_normally_own=("Feature scope", "Spec/test adequacy"),
    ),
    # unit D17 (ADR 0109 §1, spec phase-d/26 `tasks/01`): opens the section-less
    # `security_review` gate — its entry in `RATIFIED_PERSONA_APPROVAL_GATE`, opened on
    # level-1 approval only when this persona is in the ratified set, ratifying the
    # feature's non-negotiable constraints. It has **no** `RATIFIED_PERSONA_SECTION_FLIP`
    # / `CONDITIONAL_SECTION_PERSONA` row and no packet type: baseline-section (arc42
    # 02/07/08) consultation is a named deferral (ADR 0109 §2, VD3) — 02/07/08 are
    # product-scoped baseline sections, not dossier sections, and §11 is the Tech Lead's.
    # Requestable by `compute_required_personas` from `tasks/03` (until then a level-1
    # signer adds it by hand).
    "security_compliance": PersonaSpec(
        key="security_compliance",
        display_name="Security / Compliance",
        scope="dossier",
        owns=(
            "Non-negotiable constraints — the section-less `security_review` gate",
            "consultation on baseline arc42 02/07/08 is deferred (ADR 0109 §2)",
        ),
        does_not_normally_own=("Feature scope", "Architecture decisions"),
    ),
}


def get_persona_spec(key: str) -> PersonaSpec:
    spec = PERSONAS.get(key)
    if spec is None:
        raise ValueError(f"Unknown persona {key!r} (allowed: {sorted(PERSONAS)})")
    return spec


# unit U16 (ADR 0197 §2/§5): the gate-question routing table's one home. A *kind* is a
# question's domain, owned by the persona(s) whose "Owns" column in `personas.md` it is —
# transcribed here, not chosen (the same discipline `SECTION_ACCOUNTABLE_PERSONA` uses).
QUESTION_KIND_OWNERS: Dict[str, frozenset] = {
    "product_intent": frozenset({"product_manager"}),
    "business_rule": frozenset({"domain_expert"}),
    "scope_priority": frozenset({"business_stakeholder"}),
    "technical": frozenset({"tech_lead", "architect"}),
    "test_adequacy": frozenset({"qa_test_owner"}),
    "ux": frozenset({"ux_designer"}),
    "security_constraint": frozenset({"security_compliance"}),
}

# A question tagged for the key persona is answered by the value persona when the key persona
# is not on the request's ratified set — the product manager signs scope as level-1, so it has
# no gate of its own, and the business stakeholder is the same voice for routing.
QUESTION_STANDIN: Dict[str, str] = {"product_manager": "business_stakeholder"}

# The roster's technical half (ADR 0197 §2) — declared, never chosen from the kinds.
TECHNICAL_PERSONAS = frozenset({"tech_lead", "architect", "qa_test_owner", "security_compliance"})

# Derived, never hand-copied: the kinds whose every owner is a technical persona.
TECHNICAL_KINDS = frozenset(
    kind for kind, owners in QUESTION_KIND_OWNERS.items() if owners <= TECHNICAL_PERSONAS
)

# Every persona that owns at least one gate-question kind — the parser's persona
# vocabulary (unit U16 task 01 step 3). Excludes `sre_ops` (org-scope, owns no kind here).
GATE_QUESTION_PERSONAS = frozenset().union(*QUESTION_KIND_OWNERS.values())

# unit U19 (ADR 0203 §1): one authored register entry per persona in `GATE_QUESTION_
# PERSONAS`, read by every producer that tags a question (ADR 0106 — rendered once,
# read everywhere). Each value says who this person is, the words they use, the words
# they never see, and what a good question to them looks like. The business half's
# entries each carry, word for word, the sentence banning code terms — checked at
# import time in `_validate_gate_question_routing`, not just written here by hand.
PERSONA_QUESTION_REGISTER: Dict[str, str] = {
    "business_stakeholder": (
        "The Business Stakeholder owns whether this is worth building and at what "
        "priority. They think in customer outcomes, revenue, risk and timing, never in "
        "how the software is built. Never name a code identifier, field, table, enum, "
        "file, library or refactor. A good question to them names a trade-off in plain "
        "outcomes — e.g. \"should this ship for every customer, or only the ones on the "
        "enterprise plan?\" — and states what changes about the product if they pick "
        "either way."
    ),
    "product_manager": (
        "The Product Manager owns whether the spec matches the intent behind the "
        "request. They think in user flows, acceptance criteria and what the feature is "
        "supposed to do for whoever uses it, never in implementation. Never name a code "
        "identifier, field, table, enum, file, library or refactor. A good question to "
        "them names an ambiguity in the intended behaviour — e.g. \"when a user archives "
        "an item, should it still show up in search results?\" — framed as a product "
        "decision, not a technical one."
    ),
    "domain_expert": (
        "The Domain Expert owns business-rule and edge-case correctness — the rules the "
        "business actually runs on, not the code that encodes them. They think in "
        "real-world cases, exceptions and policy, never in how a system stores or "
        "computes them. Never name a code identifier, field, table, enum, file, library "
        "or refactor. A good question to them names a real-world case and asks what the "
        "correct business outcome is — e.g. \"if a customer cancels mid-cycle, do they "
        "keep access until the period ends, or lose it immediately?\""
    ),
    "ux_designer": (
        "The UX Designer owns whether the interface and interaction are correct for the "
        "person using them. They think in flows, layout, wording and what a user sees "
        "and does, never in component names or state management. Never name a code "
        "identifier, field, table, enum, file, library or refactor. A good question to "
        "them names a user-facing choice — e.g. \"should this warning stop the user from "
        "continuing, or just tell them and let them proceed?\""
    ),
    "tech_lead": (
        "The Tech Lead owns architecture-adjacent technical judgment and blast-radius "
        "calls. They think in code structure, seams, dependencies and trade-offs between "
        "implementation approaches, and may be asked in those terms. A good question to "
        "them names a concrete technical fork and what each side costs — e.g. \"should "
        "this reuse the existing retry helper, or does the new call's failure mode need "
        "its own path?\""
    ),
    "architect": (
        "The Architect owns architecture decisions and how a change fits the system's "
        "shape. They think in modules, seams, data flow and long-term structural cost, "
        "and may be asked in those terms. A good question to them names a structural "
        "choice and its downstream effect — e.g. \"should this seam own its own "
        "credential resolution, or reuse the existing resolver?\""
    ),
    "qa_test_owner": (
        "The QA / Test Owner owns test adequacy before merge. They think in coverage, "
        "edge cases exercised by tests, and what a test plan proves or misses, and may "
        "be asked in those terms. A good question to them names a coverage gap or a case "
        "the test plan does not exercise — e.g. \"does the test plan cover the case where "
        "the upstream call times out partway through?\""
    ),
    "security_compliance": (
        "Security / Compliance owns the feature's non-negotiable constraints — what must "
        "hold regardless of scope. They think in access control, data handling and "
        "regulatory exposure, and may be asked in those terms. A good question to them "
        "names a constraint at risk and what decision resolves it — e.g. \"does this "
        "endpoint need to redact the field before it reaches the response, or is it "
        "already scoped to the owner?\""
    ),
}


# unit U36 (ADR 0218 VD2): a question's `target_stage` — one of `REQUEST_STAGES`'s seven
# keys (`agent_monitoring/api/_helpers.py`, not imported here to keep this module a leaf
# — VD12) — defaults to the value its own producing mechanism already implies, when no
# producer has tagged it explicitly. One fixed table, read by both parsers and by
# `_open_planning_question_gates` (VD2), so the default can never drift between them.
# `phase` only matters for the `plan` mechanism (`analysis` vs `design`/`full`); every
# other mechanism ignores it.
def default_target_stage(producing_stage: str, phase: Optional[str] = None) -> str:
    if producing_stage == "intake":
        return "intake"
    if producing_stage == "build":
        return "implementation"
    if producing_stage == "plan" and phase == "analysis":
        return "analysis"
    return "design"


def _persona_kinds(persona: str) -> frozenset:
    return frozenset(kind for kind, owners in QUESTION_KIND_OWNERS.items() if persona in owners)


# The one live row shape (ADR 0197 §2 Verified Decision 2): every gate-question-askable
# persona, each restricted to their own kinds. `plan` and `level-2` are the two live
# stages today (both Feature Planning) — identical content, distinct keys, because the
# routing table keys on the *producing stage*, not the resolved approval type. A stage
# with no row here refuses at open time by absence (never a silent mis-route).
_GATE_QUESTION_FULL_ROW: Dict[str, frozenset] = {
    persona: _persona_kinds(persona) for persona in GATE_QUESTION_PERSONAS
}
GATE_QUESTION_ROUTING: Dict[str, Dict[str, frozenset]] = {
    "plan": dict(_GATE_QUESTION_FULL_ROW),
    "level-2": dict(_GATE_QUESTION_FULL_ROW),
    # unit U19 (ADR 0204 §1): the persona pass that drafts the Feature Brief at intake
    # (ADR 0206) — a full row, same as `plan`/`level-2`.
    "intake": dict(_GATE_QUESTION_FULL_ROW),
    # unit U19 (ADR 0204 §1/§3): a developer's Claude Code session, reached during
    # `cmd_build`, asks through `POST /api/runtime/questions` — the only path that opens
    # a gate at this stage, and it goes through `_open_planning_question_gates` like
    # every other stage (no second opening path). The U17 QE draft still runs inside
    # `cmd_build` too, still only records its question into the Feature Brief, and opens
    # no gate of its own (spec 67 VD12, as amended by ADR 0204).
    "build": dict(_GATE_QUESTION_FULL_ROW),
}


def _validate_gate_question_routing() -> None:
    """Import-time invariants (ADR 0197 §2) — a bad row is a crash at import, never a
    silent mis-route at 3 a.m. Mirrors the transcription discipline `SECTION_ACCOUNTABLE_
    PERSONA` already uses elsewhere in this codebase."""
    for kind, owners in QUESTION_KIND_OWNERS.items():
        for owner in owners:
            if owner not in PERSONAS:
                raise ValueError(
                    f"QUESTION_KIND_OWNERS[{kind!r}] names unknown persona {owner!r} "
                    f"(allowed: {sorted(PERSONAS)})"
                )
    # unit U19 (ADR 0203 §1): every persona a gate question can name must have a
    # register entry, and that entry must be rendered into the producers' rules text —
    # a missing one is a silent wording gap, not a routing bug, so it gets its own check.
    for persona in GATE_QUESTION_PERSONAS:
        if persona not in PERSONA_QUESTION_REGISTER:
            raise ValueError(
                f"PERSONA_QUESTION_REGISTER is missing an entry for {persona!r} "
                f"(every persona in GATE_QUESTION_PERSONAS must have one)"
            )
        if persona not in GATE_QUESTION_RULES_TEXT:
            raise ValueError(
                f"GATE_QUESTION_RULES_TEXT does not mention persona {persona!r} — its "
                "register line is missing from the rendered rules"
            )
    for stage, row in GATE_QUESTION_ROUTING.items():
        for persona, kinds in row.items():
            if persona not in PERSONAS:
                raise ValueError(
                    f"GATE_QUESTION_ROUTING[{stage!r}] names unknown persona {persona!r}"
                )
            unknown_kinds = kinds - set(QUESTION_KIND_OWNERS)
            if unknown_kinds:
                raise ValueError(
                    f"GATE_QUESTION_ROUTING[{stage!r}][{persona!r}] names unknown kind(s) "
                    f"{sorted(unknown_kinds)}"
                )
            own_kinds = _persona_kinds(persona)
            if not kinds <= own_kinds:
                raise ValueError(
                    f"GATE_QUESTION_ROUTING[{stage!r}][{persona!r}] admits kind(s) "
                    f"{sorted(kinds - own_kinds)} outside that persona's own kinds "
                    f"{sorted(own_kinds)} — no cross-domain asking (the owner's ruling)"
                )
            if persona == "qa_test_owner" and kinds != frozenset({"test_adequacy"}):
                raise ValueError(
                    f"GATE_QUESTION_ROUTING[{stage!r}]['qa_test_owner'] must admit only "
                    f"'test_adequacy' (business questions never to QE), got {sorted(kinds)}"
                )
            technical_leak = kinds & TECHNICAL_KINDS
            if technical_leak and persona not in TECHNICAL_PERSONAS:
                raise ValueError(
                    f"GATE_QUESTION_ROUTING[{stage!r}][{persona!r}] admits technical "
                    f"kind(s) {sorted(technical_leak)} but is not a technical persona "
                    f"(technical questions never to non-technical personas)"
                )


# unit U16 (ADR 0199 §2, task 01 step 1): the producer prompt's rules text — the tag
# format, the admissible persona|kind pairs (hand-authored to match QUESTION_KIND_OWNERS,
# same transcription discipline as the routing table itself), and the three purpose
# tests. A plain string literal (never a function call) so `scripts/render_agent_rules.py`
# can extract it with `ast.literal_eval`, the same way it reads `SHARED_RULES`.
# unit U19 (ADR 0203 §2): the register lines below are hand-authored, one per persona in
# `PERSONA_QUESTION_REGISTER`, a condensed form of that dict's entries — checked at
# import time that every persona key appears here.
GATE_QUESTION_RULES_TEXT = """- Tag each clarifying question with the persona, the kind of question it is, and which
  stage of the request's lifecycle the answer actually belongs to, in the format
  `[persona|kind|target_stage] <question>`. The admissible persona|kind pairs are:
  `product_manager|product_intent`, `domain_expert|business_rule`,
  `business_stakeholder|scope_priority`, `tech_lead|technical`, `architect|technical`,
  `qa_test_owner|test_adequacy`, `ux_designer|ux`, `security_compliance|security_constraint`.
  `target_stage` is one of `intake`, `triage`, `analysis`, `design`, `implementation`,
  `verification`, `release_readiness` — name the stage the answer belongs to, not
  necessarily the stage you are running in; leave it out when you are not sure, it
  defaults sensibly.
- Before asking, apply three tests. Settled? If the feature's own record (a prior
  answer, a learning, a resolved gate's decision) already answers it, do not ask — use
  the record and cite it. Inferable? If the framing context or the artifact inputs
  answer it, do not ask — proceed and state the assumption. Purposeful? Say what the
  answer changes; a question whose answer would not alter what this gate produces is
  not asked.
- Frame every question in the feature's own accumulated record — the prior clarifying
  answers, the past incidents, the dossier learnings, and the Feature Brief already in
  your context — never in a vacuum. A question may build on a recorded answer, sharpen
  one, or challenge one; it may not ignore one.
- Word each question in its target persona's own register, never in code terms for a
  business persona:
  `business_stakeholder`: outcomes, revenue, risk and timing — never a code identifier,
  field, table, enum, file, library or refactor.
  `product_manager`: user flows, acceptance criteria and intended behaviour — never a
  code identifier, field, table, enum, file, library or refactor.
  `domain_expert`: real-world cases, exceptions and business policy — never a code
  identifier, field, table, enum, file, library or refactor.
  `ux_designer`: user-facing flow, layout and wording — never a code identifier, field,
  table, enum, file, library or refactor.
  `tech_lead`: code structure, seams, dependencies and implementation trade-offs — may
  be asked in technical terms.
  `architect`: modules, seams, data flow and structural cost — may be asked in
  technical terms.
  `qa_test_owner`: coverage, edge cases and what a test plan proves or misses — may be
  asked in technical terms.
  `security_compliance`: access control, data handling and regulatory exposure — may be
  asked in technical terms.
- Give every question your one recommended answer. For a question with a small set of plausible
  answers, offer two to four and mark exactly one as recommended. For an open-ended question,
  offer exactly one: the answer you would give, marked as recommended. Never offer an answer you
  would not accept. A person still answers; your recommendation is never chosen for them.
- Give every option a `flow`, a `users` line and a `trade_off` line — in every question, for
  every persona and every stage, a yes/no, naming, wording or open-ended question included.
  `flow` is the steps a person or the system goes through once this option is picked — a
  customer's path, a business process, who approves what, or the code path, whichever the
  answering persona cares about — drawn top to bottom in plain text, at most 48 characters
  wide and about 14 lines; mark the step that changes with "◀ new" (or "◀ changed",
  "◀ removed"). When the option adds or removes no step, draw the flow where the answer shows
  up and mark that step "◀ changed". Use "◀" only for that mark, never as an arrow.
  `users` is one line, "Before: <what people see today> After: <what they see with this
  option>". `trade_off` is one line: what it costs. Write all three in the answering persona's own register — no code, file or
  service names for a business persona. Never repeat the option text in the diagram, and
  never shorten the question or the option text to make room."""


_validate_gate_question_routing()


# unit U40 (ADR 0221 §3, spec phase-b/83 VD7): what a person reads when an action on a
# request is refused, in the register of the persona the refused item is for — C12's rule
# (ADR 0218 §7) extended from what the AI drafts to what the app says. Fixed text, no
# model call. `plain` never names a code identifier, field, section number or "artifact".
REQUEST_REFUSALS: Dict[str, Dict[str, str]] = {
    "not_ready_to_sign": {
        "tech": "This section isn't open for sign-off right now.",
        "plain": "This isn't ready for your sign-off yet.",
    },
    "artifact_missing_11": {
        "tech": "Spec and task file aren't both drafted yet — sign once Design produces them.",
        "plain": "The build plan hasn't been fully written yet — you can sign once it is.",
    },
    "artifact_missing_12": {
        "tech": "Requirements and acceptance criteria aren't both drafted yet — sign once Analysis produces them.",
        "plain": "The requirements and what counts as done haven't been written yet — you can sign once they are.",
    },
    "not_live_yet": {
        "tech": "Not your turn yet — an earlier stage is still open.",
        "plain": "It's not your turn yet — an earlier step still needs answers or sign-offs.",
    },
    "not_waiting": {
        "tech": "This sign-off isn't awaiting a decision, so it can't be sent back.",
        "plain": "There's nothing waiting for your decision here right now.",
    },
    "not_yours": {
        "tech": "Assigned to another persona — only its holder or an org admin can act on it.",
        "plain": "This one is for someone else — only they or an admin can answer it.",
    },
    "level1_not_eligible": {
        "tech": "Only a persona chosen to agree this request's scope, or an org admin, can decide it.",
        "plain": "Only the people chosen to agree this request's scope, or an admin, can decide it.",
    },
    "level1_requester": {
        "tech": "You raised this request, so another stakeholder has to agree its scope.",
        "plain": "You raised this request, so someone else has to agree its scope.",
    },
    "level1_preparing": {
        "tech": "This request is still being prepared — try again in a moment.",
        "plain": "This request is still being prepared — try again in a moment.",
    },
    "level1_signers_pending": {
        "tech": "The required sign-offs are still being suggested — try again in a moment.",
        "plain": "Who needs to sign this is still being worked out — try again in a moment.",
    },
    "level1_order_pending": {
        "tech": "The sign-off order is still being finalized — try again in a moment.",
        "plain": "The order people sign in is still being worked out — try again in a moment.",
    },
    "not_pending": {
        "tech": "Already decided — this item is no longer pending.",
        "plain": "This has already been decided — refresh to see the latest.",
    },
    "nothing_to_approve": {
        "tech": "Nothing to approve yet — its draft hasn't been produced.",
        "plain": "There's nothing to sign yet — the draft hasn't been written.",
    },
    "artifact_changed": {
        "tech": "The content changed since you opened it — review the new version.",
        "plain": "This changed while you were looking — please read it again before signing.",
    },
    # unit U40 (ADR 0222): a different item on this request is the one live right now —
    # nothing else is decidable, whoever is asking, until it resolves.
    "out_of_turn": {
        "tech": "A different item on this request is live right now — this one isn't yet.",
        "plain": "Something else on this request needs answering first — this isn't your turn yet.",
    },
    # ADR 0243: the spec lists decisions it still needs — each is a question to its owner,
    # and the spec can't be signed until every one is answered. The open questions follow.
    "open_decisions": {
        "tech": "The spec still has open decisions — sign once their owners answer:",
        "plain": "This still has decisions waiting on an answer — you can sign once they're answered:",
    },
}


def refusal_text(key: str, persona: Optional[str]) -> str:
    """The refusal `key` in `persona`'s register: `tech` for `TECHNICAL_PERSONAS`, else
    `plain` (including `persona=None` — an item with no single owning persona)."""
    return REQUEST_REFUSALS[key]["tech" if persona in TECHNICAL_PERSONAS else "plain"]


def _validate_request_refusals() -> None:
    for key, wordings in REQUEST_REFUSALS.items():
        for register in ("tech", "plain"):
            if not (wordings.get(register) or "").strip():
                raise RuntimeError(f"REQUEST_REFUSALS[{key!r}] has no {register!r} wording (ADR 0221 §3)")


_validate_request_refusals()
