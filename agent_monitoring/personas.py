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
