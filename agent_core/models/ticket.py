from typing import Any, Dict, List, Literal

from pydantic import BaseModel, Field


class Ticket(BaseModel):
    """Normalized ticket shape shared across providers (ADO Boards now; Jira/Linear later).

    This is the boundary that keeps provider-specific payloads out of
    `feature_planning.py` — see docs/constitution/specs/phase-2/03-ticketing-intake.
    `provider` and `raw` exist solely for write-back routing and debugging; agent code
    reads neither.
    """

    id: str
    key: str
    title: str
    body: str = ""
    acceptance_criteria: List[str] = Field(default_factory=list)
    labels: List[str] = Field(default_factory=list)
    url: str
    provider: Literal["jira", "ado", "linear"]
    raw: Dict[str, Any] = Field(default_factory=dict, repr=False)

    @property
    def is_thin(self) -> bool:
        """True when the ticket is too sparse to plan from with confidence.

        Not persisted — computed at submission time per Verified Decision D5
        (phase-2/03): thin tickets are still planned, just flagged.
        """
        return len(self.body.strip()) < 40 and not self.acceptance_criteria
