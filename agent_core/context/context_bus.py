import json
from typing import TYPE_CHECKING, Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

if TYPE_CHECKING:
    from agent_core.models.client import LLMUsage


class BlastRadiusScore(BaseModel):
    """Deterministic, graph-degree-based blast-radius/severity score — computed from
    codebase-map.json edges, not an LLM judgment, so two runs on the same diff always
    agree. See docs/archive/roadmap/implementation-plan.md § Phase 1 planned enhancements."""

    blast_radius: int = 0  # count of related files reachable within trace_dependencies' max_depth (co-failure reach)
    severity_score: int = 0  # highest whole-map degree (in+out) among the modified files (impact-if-it-fails)
    severity_label: str = "🟢 Low"
    keystones_touched: List[Dict[str, Any]] = Field(default_factory=list)  # modified/related files that are whole-map hubs
    confidence_notes: List[str] = Field(default_factory=list)  # blind spots: files/incidents the graph has no data for


class ProductUnderstandingContext(BaseModel):
    modified_files: List[str] = Field(default_factory=list)
    related_files: List[str] = Field(default_factory=list)
    edges: List[Dict[str, Any]] = Field(default_factory=list)
    endpoints: List[Dict[str, Any]] = Field(default_factory=list)
    entities: List[Dict[str, Any]] = Field(default_factory=list)
    rules: List[str] = Field(default_factory=list)
    synced_docs: List[Dict[str, str]] = Field(default_factory=list)
    # Phase D spec 09 (task 02, D5): session digests are a distinct provenance from
    # synced_docs (session-generated vs. human/synced-tool) — kept as a separate field
    # rather than folded into synced_docs so the UI/prompts can tell them apart. `reviewed`
    # is a real bool (Dict[str, Any], not Dict[str, str] like synced_docs) since the
    # unreviewed marker (D3) must survive as a bool for callers that branch on it.
    session_digests: List[Dict[str, Any]] = Field(default_factory=list)
    blast_radius_score: Optional[BlastRadiusScore] = None
    # unit D10 (ADR 0100 §1, spec phase-d/19 `tasks/05`): the over-inclusive, per-feature
    # required-persona set — computed by `ProductUnderstandingAgent.compute_required_personas`
    # from documents only (feature description + product profile + mirrored docs + repo
    # profile), never from a diff or the codebase map. Each entry is
    # `{persona, reason, confidence_note}`. An empty list is a legal answer (a dependency
    # bump may need nobody) and `required_personas_over_inclusive` is then False. The set
    # is **carried, not applied** here: `tasks/06` rides it in the level-1 dispatch payload
    # and the architect ratifies it at the existing `level_1_decision` gate. Nothing about
    # this field opens or changes a gate.
    required_personas: List[Dict[str, Any]] = Field(default_factory=list)
    required_personas_over_inclusive: bool = False
    required_personas_note: Optional[str] = None
    # ADR 0121: how many incident edges were dropped to keep `edges` inside
    # `PAYLOAD_EDGE_LIMIT`. Carried so `render_for_prompt` can say the list is truncated
    # rather than letting a reader take it as the whole neighbourhood.
    edges_omitted: int = 0

    def render_for_prompt(self) -> str:
        """Render this context for an LLM prompt (ADR 0121).

        `edges` and `endpoints` are lists of uniform rows, and indent=2 JSON spends six
        lines of punctuation and three repeated key names on every one of them — 36% of
        the block on edges, 79% on endpoints. They render as tab-separated tables
        instead. Everything else keeps its JSON shape: `entities` nest `fields` and
        `metadata`, and the remaining fields are small.
        """
        data = json.loads(self.model_dump_json())
        edges = data.pop("edges", [])
        endpoints = data.pop("endpoints", [])
        omitted = data.pop("edges_omitted", 0)

        parts = [json.dumps(data, indent=2)]

        edge_header = f"## edges ({len(edges)})"
        if omitted:
            edge_header += f" — nearest to the diff first; {omitted} further edge(s) omitted, so this list is not exhaustive"
        parts.append(edge_header + "\n\nfrom\tto\ttype\n" + "\n".join(
            f"{e.get('from', '')}\t{e.get('to', '')}\t{e.get('type', '')}" for e in edges
        ))

        parts.append(f"## endpoints ({len(endpoints)})\n\nmethod\troute\thandler_file\n" + "\n".join(
            f"{e.get('method', '')}\t{e.get('route', '')}\t{e.get('handler_file', '')}" for e in endpoints
        ))
        return "\n\n".join(parts)


class IncidentRecord(BaseModel):
    title: str
    date: str = ""
    severity: str = ""
    summary: str = ""
    files: List[str] = Field(default_factory=list)
    commit: str = ""
    postmortem_path: str = ""
    matched_files: List[str] = Field(default_factory=list)
    match_basis: Dict[str, str] = Field(default_factory=dict)
    enrichment: Optional[dict] = None
    # `known_unfixed` (phase-b/48 VD9): a remembered, unfixed log signal, not a past incident.
    kind: str = "past_incident"
    marked_by: str = ""


class CodeCorrectionResult(BaseModel):
    status: str  # skipped_no_incident | no_patch_proposed | dry_run | pending_patch_approval | apply_failed | tests_failed | proposed
    branch: str = ""
    patch: str = ""
    explanation: str = ""
    test_command: List[str] = Field(default_factory=list)
    tests_passed: Optional[bool] = None
    test_output: str = ""
    pr_url: str = ""
    detail: str = ""
    # Unit D9 (tasks/06, ADR 0098 §2/§3): set only when `classify_invocation` returned
    # "uninvokable" for the sandbox test-command run above — never for an ordinary test
    # failure (VD20). Names the command and the exit code so the run's own report
    # surfaces a stale repo profile instead of a false "tests failed".
    profile_command_uninvokable: str = ""


class PolicyGuardrailCandidate(BaseModel):
    """Payload for a `type='policy_guardrail'` approval — carries everything the approve
    handler needs to act with no live ContextBus (phase-3/05's Payload Shape). `category`
    is constrained to the vocabulary Phase 0 Spec 03 already defines. `repo_root` and
    `rules_path` were the working-tree destination before ADR 0097 §1 retired that path;
    kept for backward compatibility with rows created before this change, unused now."""

    category: Literal["always_do", "ask_first", "never_do"]
    rule_text: str
    source_incident: str
    implicated_files: List[str] = Field(default_factory=list)
    rationale: str = ""
    repo_root: str
    rules_path: str = ""
    # Unit D9 (tasks/06, ADR 0097 §1): the writer now appends to the hosted repo profile
    # for this connection instead of committing to `repo_root`/`rules_path` — those two
    # fields are left in place, unused, for the same reason `GuardrailWriteResult`'s
    # `branch`/`pr_url` are (vestigial, not removed). Empty when the proposing session
    # gave no `--connection-id` (standalone/local CLI use, no org context); the approve
    # handler refuses to write without one rather than guessing a connection.
    repo_connection_id: str = ""


class GuardrailWriteResult(BaseModel):
    """Result of Task 02's guarded write path — mirrors CodeCorrectionResult's shape
    (branch/pr_url/detail) since it follows the same branch/commit/push/PR sequence,
    with a `ProductRules` parse check substituted for the test-command step."""

    status: str  # write_failed | proposed
    branch: str = ""
    pr_url: str = ""
    detail: str = ""


class FeaturePlanResult(BaseModel):
    status: str  # needs_clarification | planned
    # unit D16 (ADR 0108 §1): each entry is {"question": str, "persona": Optional[str]},
    # persona one of agent_monitoring.personas.GATE_QUESTION_PERSONAS or None (untagged /
    # out-of-vocabulary — routed by the assignment fallback chain, never dropped).
    # unit U16 (ADR 0197 §3): an entry MAY additionally carry "kind": str, one of
    # agent_monitoring.personas.QUESTION_KIND_OWNERS, present only when the model's
    # `[persona|kind]` tag parsed cleanly for BOTH parts — omitted, never None, otherwise
    # (the A7 omit-when-empty pattern below).
    # unit A7 (ADR 0114 §4, VD9): an entry MAY additionally carry "options": a list of
    # {"text": str, "recommended": bool} — hence Dict[str, Any], not Dict[str, Optional[str]].
    # spec phase-b/98 (ADR 0263, VD2): an option MAY also carry "flow" (a workflow diagram,
    # kept as written), "users" and "trade_off" (one line each) — present only when written.
    # A question with no option lines and no kind keeps exactly {"question", "persona"}.
    questions: List[Dict[str, Any]] = Field(default_factory=list)
    spec_plan: str = ""
    task_file: str = ""
    # unit A7 (ADR 0114 §1/§4, VD1, VD10): populated only in Format B — a few sentences
    # for someone signing without reading the spec, and the alternatives the agent
    # seriously considered and rejected (each {"alternative": str, "why_not": str}).
    # Both stay empty for a legacy response carrying neither heading (Review Note 1).
    plain_summary: str = ""
    alternatives: List[Dict[str, str]] = Field(default_factory=list)
    # unit U21 (ADR 0208 §2, VD4): zero or more {risk, why, source}, parsed from an
    # optional `## Risks` section — omitted from the payload downstream when empty (the
    # A7 omit-when-empty pattern), and dropped at parse time when a line's `source` is
    # empty (VD3). Signed with the spec, unlike the QE agent's own risks (VD5).
    # ADR 0247: the Design phase's own {risk, why, source} rows, from `## Design risks` —
    # a separate field, never merged into the Analysis `risks` the packet carries forward.
    design_risks: List[Dict[str, Any]] = Field(default_factory=list)
    risks: List[Dict[str, Any]] = Field(default_factory=list)  # U46: optional int `criterion` (ADR 0240)
    # unit U13 (ADR 0190 §1/§2): the model's open rows ({question, owner_persona, why_blocks})
    # and the ids it cites as closing a row ({question, origin_id}). The closed rows'
    # answer/persona are never model output — plan_build resolves them from the recorded
    # answers (Review Note 3).
    # spec phase-b/98 VD3: an open row MAY also carry "options" — the same option shape as
    # `questions` above (text, recommended, and optional flow/users/trade_off) — so Dict[str, Any].
    decisions_required: List[Dict[str, Any]] = Field(default_factory=list)
    decisions_closed_claims: List[Dict[str, str]] = Field(default_factory=list)
    # ADR 0246 (D4): `{question, ai_choice}` the model states for a decision answered "AI can decide".
    ai_choices: List[Dict[str, str]] = Field(default_factory=list)
    # unit U24 (ADR 0212 §4, spec phase-b/73 VD2): zero or more {term, meaning, source},
    # parsed from an optional `## Terms` section — omitted downstream when empty, and
    # dropped at parse time when a line's `source` is empty, mirroring `risks` above.
    terms: List[Dict[str, str]] = Field(default_factory=list)
    # unit U25 (ADR 0212 §4, spec phase-b/73 VD5): zero or more {constraint, source} /
    # {intent, source}, parsed from optional `## Constraints` / `## UX intent` sections —
    # same omit-when-empty, drop-unsourced discipline as `terms`/`risks`.
    constraints: List[Dict[str, str]] = Field(default_factory=list)
    ux_intent: List[Dict[str, str]] = Field(default_factory=list)
    # unit U34 (ADR 0217 §3, spec phase-b/77 VD2): zero or more plain-string criteria,
    # parsed from an `## Acceptance Criteria` section — required in the Analysis-phase
    # format, absent (empty list) from every other phase's format.
    acceptance_criteria: List[str] = Field(default_factory=list)
    raw_output: str = ""


class FeatureSpecBuildApproval(BaseModel):
    """Payload for a `type='feature_spec_build'` approval — carries everything Task 02's
    approve handler needs to resume without a live ContextBus. Named `feature_spec_build`,
    not `feature_spec`: that string is already `DOSSIER_GATE_TYPES`' PM ratification gate on
    dossier section 03 (`agent_core/cli/dossier.py::_open_dossier_scope_and_spec_gates`, ADR 0022) —
    same persona, different mechanism entirely; reusing it would silently misroute both.
    `task_file_content` is singular: FeaturePlanResult.task_file is one file, not an array.
    `build_argv_extra` deliberately excludes `--task-file`: the on-disk task.md can't be
    trusted to still hold this exact content by approval time, so the approve handler writes
    task_file_content fresh and adds that flag itself (see phase-2/04 spec-plan.md's Payload
    Shape section)."""

    spec_markdown: str
    task_file_content: str
    repo_root: str
    request_summary: str = ""
    build_argv_extra: List[str] = Field(default_factory=list)
    # Unit D11 (ADR 0101): the `feature_spec` packet `cmd_plan` created for this spec.
    # The approve handler signs it (the PM's approval is the signing act, mirroring
    # `_approve_level_1_decision`) and threads `--packet-id` into the enqueued build, so
    # the admission check the build now runs can pass. Empty only for a plan created
    # before this field existed.
    feature_spec_packet_id: str = ""
    # unit A7 (ADR 0114 §1, VD4): mirrors the same two optional keys on the `feature_spec`
    # packet payload, so the Inbox card (which reads `patch_data`, not the packet) can
    # lead with the summary and offer the alternatives. `None` — not "" / [] — is the
    # unset default; the model is always serialised with `exclude_none=True` so an unset
    # field is an absent key in `patch_data`, matching the packet payload's
    # omit-when-empty convention (VD7).
    plain_summary: Optional[str] = None
    alternatives_considered: Optional[List[Dict[str, str]]] = None


class FeatureBuildResult(BaseModel):
    status: str  # no_patch_proposed | dry_run | apply_failed | tests_failed | proposed
    branch: str = ""
    patch: str = ""
    explanation: str = ""
    self_check_report: str = ""
    test_command: List[str] = Field(default_factory=list)
    tests_passed: Optional[bool] = None
    test_output: str = ""
    pr_url: str = ""
    detail: str = ""
    # Unit D9 (tasks/06, ADR 0098 §2/§3) — see `CodeCorrectionResult.profile_command_uninvokable`;
    # both agents share `apply_and_propose_patch`'s sandbox test-run and classification.
    profile_command_uninvokable: str = ""
    # G1.3 (ADR 0122 §4): why the self-check produced nothing. An empty `self_check_report`
    # used to mean either "Change Impact found nothing worth saying" or "the self-check
    # raised and we swallowed it" — indistinguishable to every reader. Non-empty here is
    # the second case, carrying the exception text. Defaulted and never required, so old
    # snapshots still deserialize (map/04 § Rules).
    self_check_error: str = ""


class ContextBus(BaseModel):
    """Unified Context Bus for structured context sharing between agents."""

    git_diff: str = ""
    modified_files: List[str] = Field(default_factory=list)
    product_understanding: Optional[ProductUnderstandingContext] = None
    past_incidents: List[IncidentRecord] = Field(default_factory=list)
    change_impact_report: Optional[str] = None
    audit_findings: List[Dict[str, Any]] = Field(default_factory=list)
    audit_narrative: Optional[str] = None
    code_correction: Optional[CodeCorrectionResult] = None
    feature_request: str = ""
    feature_plan: Optional[FeaturePlanResult] = None
    task_file_content: str = ""
    feature_build: Optional[FeatureBuildResult] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    # Track C (specs phase-b/21–25, ADR 0061) — read-only cloud / pipeline / reliability
    # signals for the Infrastructure, DevOps and SRE agents. All Optional / empty by
    # default; a `None`/`[]` means "not gathered" (no cloud connected, no CI system, etc.),
    # never an error (VD3 of phase-b/25). Structured lists only — an agent never sees raw
    # cloud API JSON (the InfraDigestAgent grounding rule, carried forward). Documented in
    # docs/constitution/product/map/04-data-contracts.md § ContextBus.
    infra_inventory: List[Dict[str, Any]] = Field(default_factory=list)
    infra_drift: Optional[Dict[str, Any]] = None
    infra_question: Optional[str] = None
    # unit R7 (phase-b/22): a config-change intent for InfrastructureAgent.propose_change,
    # and whether the target resource is IaC-declared (drives iac_patch / draft PR, VD3).
    infra_change_intent: Optional[str] = None
    infra_iac_declared: bool = False
    infra_change_proposal: Optional[Dict[str, Any]] = None
    pipelines: List[Dict[str, Any]] = Field(default_factory=list)
    pipeline_runs: List[Dict[str, Any]] = Field(default_factory=list)
    pipeline_question: Optional[str] = None
    sre_signal_bundle: Optional[Dict[str, Any]] = None

    # phase-b/11 (P6, ADR 0046): LLM usage totals accumulated across every agent that
    # calls an LLM in a run, plus the effective-prompt hash of the run's primary agent.
    # All Optional — `None` means "not captured" (legacy engine, native, or no LLM call),
    # never zero. `finish_run_record` writes them onto the run record at completion.
    llm_cost_usd: Optional[float] = None
    llm_input_tokens: Optional[int] = None
    llm_output_tokens: Optional[int] = None
    prompt_hash: Optional[str] = None

    def accumulate_llm_usage(self, usage: "Optional[LLMUsage]") -> None:
        """Add one client's ``last_usage`` into the running totals. Each numeric field
        stays ``None`` until some call supplies a real number, then accumulates. A
        ``None`` usage (telemetry gap) is a no-op — never an error (ADR 0046 §2)."""
        if usage is None:
            return
        if usage.cost_usd is not None:
            self.llm_cost_usd = (self.llm_cost_usd or 0.0) + usage.cost_usd
        if usage.input_tokens is not None:
            self.llm_input_tokens = (self.llm_input_tokens or 0) + usage.input_tokens
        if usage.output_tokens is not None:
            self.llm_output_tokens = (self.llm_output_tokens or 0) + usage.output_tokens

    def to_json(self) -> str:
        """Serialize the context bus to a JSON string."""
        return self.model_dump_json(indent=2)

    @classmethod
    def from_json(cls, json_str: str) -> "ContextBus":
        """Deserialize the context bus from a JSON string."""
        return cls.model_validate_json(json_str)
