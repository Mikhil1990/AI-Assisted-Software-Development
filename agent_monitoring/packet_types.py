"""The frozen packet-type registry (unit D10, ADR 0099 §3, spec phase-d/19 `tasks/02`).

**Exactly six types — this module transcribes ADR 0099 §3's producer/consumer table, it
does not choose them.** There is no `security`, go-live/ORR or marketing/CS type; adding
one is a decision change, not a convenience (spec § Out of scope).

Each entry is the declared shape a customer-supplied packet is reviewed against
(`tasks/07`'s shape review) and the shape we publish when a customer is producing the
document themselves. Frozen dispatch, Track C adapter style: `get_packet_type_spec`
raises `ValueError` naming the six legal values on an unknown type — no silent
pass-through.

**The completeness invariant (unit D13, ADR 0103 §7, spec phase-d/22 `tasks/06`).** Each
entry also names `producer_call_site` / `consumer_call_site` — the dotted path of the
function that writes the packet and the function that admits it, resolved by
`verify_packet_wiring()` below. A dotted path that no longer imports (renamed, deleted,
never wired) fails **that** function loudly, at the moment it stops resolving — never
silently. There is no `None` here meaning "not wired yet": every one of the six resolves
after this unit, and the day a seventh type is proposed, it inherits the same obligation.

**Three agent outputs are legitimately outside this packet model, not missing from it**
(unit D13, ADR 0103 §7, VD12 — recorded here so the decision lives next to the code it
governs, not only in the spec):

- **Product Understanding's** output is consumed in-process within one run and by the
  level-1 dispatch — `ContextBus` "remains an in-process carrier within one run"
  (ADR 0099 Consequences). Not a gap.
- **Change Impact's** report is consumed by a PR comment and a `pr_review` approval
  (ADR 0064) — an approval payload, which ADR 0099 §2 keeps deliberately separate from a
  packet.
- **Incident Learning → Code Correction is the one genuine untyped agent-to-agent
  hand-off left.** It stays untyped because ADR 0099 §3 froze the six types (a seventh is
  a decision change, not a convenience) and because the live trigger that would exercise
  it — unit A2, phase-3/03's incident ingress — is not built. **The condition under which
  a seventh type would be argued: unit A2 exists.** Until then this is the one place that
  argument may legitimately be made; everywhere else, "we need a seventh type" is the
  cheap branch ADR 0099 §3 forecloses.
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from typing import List, Tuple


@dataclass(frozen=True)
class PacketTypeSpec:
    type: str
    required_fields: Tuple[str, ...]
    optional_fields: Tuple[str, ...]
    producer_persona_or_agent: str
    consumer: str
    subject_type: str
    producer_call_site: str
    consumer_call_site: str

    def as_dict(self) -> dict:
        return {
            "type": self.type,
            "required_fields": list(self.required_fields),
            "optional_fields": list(self.optional_fields),
            "producer": self.producer_persona_or_agent,
            "consumer": self.consumer,
            "subject_type": self.subject_type,
            "producer_call_site": self.producer_call_site,
            "consumer_call_site": self.consumer_call_site,
        }


PACKET_TYPES: dict = {
    "feature_intent": PacketTypeSpec(
        type="feature_intent",
        required_fields=("summary",),
        optional_fields=("business_goal", "success_criteria"),
        producer_persona_or_agent="business_stakeholder",
        consumer="feature_planning",
        subject_type="dossier",
        # ADR 0226 retired the ADO ticket ingress that minted this type automatically.
        # Its producer is now only the human path (upload / sign / declare-absent) over
        # the generic D10 routes, which write through `create_packet`. The type stays
        # registered (ADR 0225) even though a sign-off persona no longer owes it.
        producer_call_site="agent_monitoring.db.create_packet",
        consumer_call_site="agent_core.cli.plan_build.cmd_plan",
    ),
    "feature_spec": PacketTypeSpec(
        type="feature_spec",
        required_fields=("summary", "acceptance_criteria"),
        # unit A7 (ADR 0114 §1/§4, VD1, VD4, VD10): the plain-language summary and the
        # rejected alternatives Feature Planning emits in the same call. Optional and
        # omitted, never "" / [], when the agent produced nothing.
        # unit U13 (ADR 0190 §1): the decision ledger — two payload-only keys, omitted when
        # empty. `decisions_required` rows are {question, owner_persona, why_blocks}, plus
        # `options` (the question option shape) when the run offered answers (spec phase-b/98 VD3);
        # `decisions_verified` rows are {question, answer, closed_by_persona, origin_id},
        # plus `delegated_to_ai` (only when true) and `ai_choice` on a row the AI decided (ADR 0248 §1).
        # unit U21 (ADR 0208 §2, VD4): `risks` — {risk, why, source} rows, omitted when
        # empty, dropped at parse time when a row's `source` is empty. Signed with the
        # spec, unlike the QE agent's own risks, which never join this packet (VD5/VD6).
        optional_fields=(
            "out_of_scope", "plain_summary", "alternatives_considered", "dossier_learnings",
            "decisions_required", "decisions_verified", "risks", "design_risks", "context_manifest", "evidence",
        ),
        producer_persona_or_agent="feature_planning",
        consumer="feature_build",
        subject_type="dossier",
        # unit D11 (built): `cmd_plan` / `cmd_level_2` share this helper.
        producer_call_site="agent_core.cli.plan_build._run_feature_planning",
        consumer_call_site="agent_core.cli.plan_build.cmd_build",
    ),
    "ux_intent": PacketTypeSpec(
        type="ux_intent",
        required_fields=("summary",),
        optional_fields=("wireframe_refs", "flows"),
        producer_persona_or_agent="ux_designer",
        consumer="feature_build,qa_test_owner",
        subject_type="dossier",
        # Human-produced only (no agent authors a UX intent) — the generic D10 write
        # path every `POST /api/packets`-shaped route ultimately calls, same as any
        # customer-authored packet.
        producer_call_site="agent_monitoring.db.create_packet",
        # unit D13 tasks/03: demanded conditionally, only when `ux_designer` is
        # ratified, inside cmd_build's whole-ratified-set loop.
        consumer_call_site="agent_core.cli.native._admit_ratified_set",
    ),
    "test_plan": PacketTypeSpec(
        type="test_plan",
        required_fields=("cases",),
        # unit U17 (ADR 0200 §2): `plain_summary` joins `coverage_notes` — the ADR 0114
        # payload-key precedent, nothing more (no new required field, no new type).
        optional_fields=("coverage_notes", "plain_summary"),
        producer_persona_or_agent="qa_test_owner",
        consumer="feature_build_merge_gate",
        subject_type="dossier",
        # unit U17 (ADR 0200 §3): the QE agent drafts it, runtime-side, in the build's
        # self-check (replacing the regex that used to derive it from the diff); only a
        # human signature admits it.
        producer_call_site="agent_core.cli.plan_build.cmd_build",
        # Never admitted at Step 0 (VD8, Review Note 4) — this call site excludes it.
        # ADR 0230 §7: the merge-gate admission is gone (no merge gate); QA signs the
        # plan at Verification's `test_coverage` gate. `consumer` is frozen data.
        consumer_call_site="agent_core.cli.native._admit_ratified_set",
    ),
    "repo_handoff": PacketTypeSpec(
        type="repo_handoff",
        required_fields=("slice", "seam_contracts"),
        optional_fields=(
            "dossier_id", "repo_connection_id", "feature_description", "over_inclusive",
            "note", "section_05_version", "unknown_consumer_seams",
        ),
        producer_persona_or_agent="architect",
        consumer="level_2_session",
        subject_type="dossier",
        # unit D8 / D10 (built): the level-1 dispatch cuts one write-once hand-off per
        # affected repo on approval.
        producer_call_site="agent_monitoring.api._helpers._approve_level_1_decision",
        # unit D13 tasks/04 (ADR 0103 §5, VD10): keyed on `repo_connection_id` — a
        # multi-repo feature's repo A refuses repo B's packet.
        consumer_call_site="agent_core.cli.plan_build.cmd_level_2",
    ),
    "deployment_view": PacketTypeSpec(
        type="deployment_view",
        required_fields=("resources",),
        # unit A7 (ADR 0114 §2, VD2, VD4): the `## Summary` body of the Infrastructure
        # narration that already runs — attached, never generated fresh. Optional and
        # omitted, never "", when the narration is absent or has no such heading.
        optional_fields=("drift", "pipeline_status", "plain_summary"),
        producer_persona_or_agent="sre_ops",
        consumer="cloud_change",
        subject_type="dossier",
        # unit D13 tasks/05 (ADR 0103 §6, VD11): Infrastructure produces from its
        # read-only cloud read and gets no admission check of its own.
        producer_call_site="agent_core.cli.infra._cmd_infra_audit_inventory",
        # DevOps consumes — it is the agent that posts a `cloud_change` proposal.
        # SRE gets neither (ADR 0061 §1: a problem-finder that opens no approval has
        # no gate to guard) — it has no call site here by decision, not by omission.
        consumer_call_site="agent_core.cli.infra.cmd_infra_propose",
    ),
}


def get_packet_type_spec(type: str) -> PacketTypeSpec:
    spec = PACKET_TYPES.get(type)
    if spec is None:
        raise ValueError(
            f"Unknown packet type {type!r} (allowed: {sorted(PACKET_TYPES)})"
        )
    return spec


def _resolve_dotted_path(dotted: str) -> None:
    """Import `module.path.to.function` and confirm the attribute exists. Raises
    `ImportError` / `AttributeError` — whichever the failure actually is — rather than
    swallowing it into a generic message; `verify_packet_wiring` is the one that adds
    context (which type, which side)."""
    module_path, _, attr = dotted.rpartition(".")
    module = importlib.import_module(module_path)
    getattr(module, attr)  # AttributeError if it no longer exists


def verify_packet_wiring() -> List[str]:
    """The completeness invariant (unit D13, ADR 0103 §7): for every registered type,
    both `producer_call_site` and `consumer_call_site` must still resolve. Returns the
    list of type names checked (frozen-dispatch style, matching `get_packet_type_spec` —
    it raises, it does not warn). A renamed consumer or a seventh type with an unwired
    call site fails here, loudly, naming the type and the path that no longer resolves —
    not as a discovery made by grepping the completeness table by hand."""
    checked: List[str] = []
    for type_name, spec in PACKET_TYPES.items():
        for side, dotted in (
            ("producer_call_site", spec.producer_call_site),
            ("consumer_call_site", spec.consumer_call_site),
        ):
            try:
                _resolve_dotted_path(dotted)
            except (ImportError, AttributeError, ValueError) as exc:
                raise RuntimeError(
                    f"packet type {type_name!r}: {side} {dotted!r} does not resolve "
                    f"({exc}) — the admission boundary has a broken wiring record."
                ) from exc
        checked.append(type_name)
    return checked
