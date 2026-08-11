from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ProductUnderstandingContext(BaseModel):
    modified_files: List[str] = Field(default_factory=list)
    related_files: List[str] = Field(default_factory=list)
    edges: List[Dict[str, Any]] = Field(default_factory=list)
    endpoints: List[Dict[str, Any]] = Field(default_factory=list)
    entities: List[Dict[str, Any]] = Field(default_factory=list)
    rules: List[str] = Field(default_factory=list)
    synced_docs: List[Dict[str, str]] = Field(default_factory=list)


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


class ContextBus(BaseModel):
    """Unified Context Bus for structured context sharing between agents."""

    git_diff: str = ""
    modified_files: List[str] = Field(default_factory=list)
    product_understanding: Optional[ProductUnderstandingContext] = None
    past_incidents: List[IncidentRecord] = Field(default_factory=list)
    change_impact_report: Optional[str] = None
    code_correction: Optional[CodeCorrectionResult] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)

    def to_json(self) -> str:
        """Serialize the context bus to a JSON string."""
        return self.model_dump_json(indent=2)

    @classmethod
    def from_json(cls, json_str: str) -> "ContextBus":
        """Deserialize the context bus from a JSON string."""
        return cls.model_validate_json(json_str)
