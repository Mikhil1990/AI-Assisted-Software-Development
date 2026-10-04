"""The build record's one shape (spec phase-b/93 VD3, ADR 0252 §7) — shared by the ingest route
(`RunIngestRequest.build_record`) and `agent-cli report-run --build-record`, which checks a file
before sending it so a server 422 can never sit in the run spool. Pydantic only: the CLI imports
this without the `monitoring` extra (FastAPI)."""
from typing import Annotated, List, Literal, Optional

from pydantic import BaseModel, Field, model_validator

_BuildRecordText = Annotated[str, Field(max_length=2000)]


class BuildRecordAnswer(BaseModel):
    question: _BuildRecordText
    answer: _BuildRecordText


class BuildRecordEvidenceResult(BaseModel):
    id: _BuildRecordText
    result: Literal["confirmed", "wrong", "not_testable"]
    code_ref: Optional[_BuildRecordText] = None
    note: Optional[_BuildRecordText] = None


class BuildRecordChange(BaseModel):
    file: _BuildRecordText
    what: _BuildRecordText


class BuildRecord(BaseModel):
    """What a native feature build sends back once, after the code (spec phase-b/93 VD3,
    ADR 0252 §7). A report, never a decision (ADR 0227): no gate, approval or signature
    reads it — only the digest's decision record (VD4) and spec 95's close."""

    tech_answers: List[BuildRecordAnswer] = Field(default_factory=list, max_length=200)
    evidence_results: List[BuildRecordEvidenceResult] = Field(default_factory=list, max_length=200)
    changed: List[BuildRecordChange] = Field(default_factory=list, max_length=200)
    routed_questions: List[_BuildRecordText] = Field(default_factory=list, max_length=200)

    @model_validator(mode="after")
    def _wrong_needs_code_ref(self):
        # Review Note 9: spec 95's correction card needs the place in the code.
        for i, r in enumerate(self.evidence_results):
            if r.result == "wrong" and not (r.code_ref or "").strip():
                raise ValueError(f"evidence_results[{i}].code_ref is required when result is wrong")
        return self

