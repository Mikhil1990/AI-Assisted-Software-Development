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
from typing import Dict, Tuple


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

# The roster's technical half (ADR 0197 §2) — declared, never chosen from the kinds.
TECHNICAL_PERSONAS = frozenset({"tech_lead", "architect", "qa_test_owner", "security_compliance"})

# Derived, never hand-copied: the kinds whose every owner is a technical persona.
TECHNICAL_KINDS = frozenset(
    kind for kind, owners in QUESTION_KIND_OWNERS.items() if owners <= TECHNICAL_PERSONAS
)

# Every persona that owns at least one gate-question kind — the parser's persona
# vocabulary (unit U16 task 01 step 3). Excludes `sre_ops` (org-scope, owns no kind here).
GATE_QUESTION_PERSONAS = frozenset().union(*QUESTION_KIND_OWNERS.values())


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
    # unit U17 (ADR 0200/0201, 2026-09-23): the QE agent runs inside `cmd_build`
    # ("build" is that action's stage key), and drafting-only means it never opens a
    # gate of its own — this row exists only to admit the `[qa_test_owner|test_adequacy]`
    # tag vocabulary on a question the QE agent records into the Feature Brief, not to
    # give `build` a new gate-opening path. No other persona/kind is admitted at this
    # stage.
    "build": {"qa_test_owner": frozenset({"test_adequacy"})},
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


_validate_gate_question_routing()


# unit U16 (ADR 0199 §2, task 01 step 1): the producer prompt's rules text — the tag
# format, the admissible persona|kind pairs (hand-authored to match QUESTION_KIND_OWNERS,
# same transcription discipline as the routing table itself), and the three purpose
# tests. A plain string literal (never a function call) so `scripts/render_agent_rules.py`
# can extract it with `ast.literal_eval`, the same way it reads `SHARED_RULES`.
GATE_QUESTION_RULES_TEXT = """- Tag each clarifying question with the persona AND the kind of question it is, in the
  format `[persona|kind] <question>`. The admissible persona|kind pairs are:
  `product_manager|product_intent`, `domain_expert|business_rule`,
  `business_stakeholder|scope_priority`, `tech_lead|technical`, `architect|technical`,
  `qa_test_owner|test_adequacy`, `ux_designer|ux`, `security_compliance|security_constraint`.
- Before asking, apply three tests. Settled? If the feature's own record (a prior
  answer, a learning, a resolved gate's decision) already answers it, do not ask — use
  the record and cite it. Inferable? If the framing context or the artifact inputs
  answer it, do not ask — proceed and state the assumption. Purposeful? Say what the
  answer changes; a question whose answer would not alter what this gate produces is
  not asked.
- Frame every question in the feature's own accumulated record — the prior clarifying
  answers, the past incidents, the dossier learnings, and the Feature Brief already in
  your context — never in a vacuum. A question may build on a recorded answer, sharpen
  one, or challenge one; it may not ignore one."""
