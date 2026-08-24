from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class BlastRadiusScore(BaseModel):
    """Deterministic, graph-degree-based blast-radius/severity score — computed from
    codebase-map.json edges, not an LLM judgment, so two runs on the same diff always
    agree. See docs/roadmap/implementation-plan.md § Phase 1 planned enhancements."""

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


class IncidentRecord(BaseModel):
    title: str
    date: str = ""
    severity: str = ""
    summary: str = ""
    files: List[str] = Field(default_factory=list)
    commit: str = ""
    postmortem_path: str = ""
    matched_files: List[str] = Field(default_factory=list)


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


class PolicyGuardrailCandidate(BaseModel):
    """Payload for a `type='policy_guardrail'` approval — carries everything Task 02's
    approve handler needs to append the rule to product-rules.md and open a PR with no
    live ContextBus (phase-3/05's Payload Shape). `category` is constrained to the
    vocabulary Phase 0 Spec 03 already defines for product-rules.md. `repo_root` and
    `rules_path` are carried rather than assumed so the approve handler can act standalone."""

    category: Literal["always_do", "ask_first", "never_do"]
    rule_text: str
    source_incident: str
    implicated_files: List[str] = Field(default_factory=list)
    rationale: str = ""
    repo_root: str
    rules_path: str = "constitution/product/product-rules.md"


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
    questions: List[str] = Field(default_factory=list)
    spec_plan: str = ""
    task_file: str = ""
    raw_output: str = ""


class FeatureSpecBuildApproval(BaseModel):
    """Payload for a `type='feature_spec_build'` approval — carries everything Task 02's
    approve handler needs to resume without a live ContextBus. Named `feature_spec_build`,
    not `feature_spec`: that string is already `DOSSIER_GATE_TYPES`' PM ratification gate on
    dossier section 03 (`agent_core/cli.py::_open_dossier_scope_and_spec_gates`, ADR 0022) —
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

    def to_json(self) -> str:
        """Serialize the context bus to a JSON string."""
        return self.model_dump_json(indent=2)

    @classmethod
    def from_json(cls, json_str: str) -> "ContextBus":
        """Deserialize the context bus from a JSON string."""
        return cls.model_validate_json(json_str)
