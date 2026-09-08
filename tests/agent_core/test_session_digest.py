import yaml

from agent_core.agents.session_digest import compute_expires_at, render_digest
from agent_core.context.context_bus import (
    CodeCorrectionResult,
    ContextBus,
    FeaturePlanResult,
    ProductUnderstandingContext,
)

_SESSION = {
    "id": "sess-1",
    "title": "Checkout refactor",
    "opened_by": "ana@x.com",
    "opened_at": "2026-08-10T00:00:00+00:00",
    "closed_at": "2026-08-10T02:00:00+00:00",
}


def _ctx_json(**kwargs) -> str:
    return ContextBus(**kwargs).to_json()


def test_render_digest_has_valid_frontmatter_and_files():
    ctx = _ctx_json(
        modified_files=["checkout.py"],
        product_understanding=ProductUnderstandingContext(related_files=["cart.py"]).model_dump(),
    )
    md = render_digest(_SESSION, [{"run_id": "run-1"}], [ctx])

    assert md.startswith("---\n")
    front_text = md.split("---\n")[1]
    front = yaml.safe_load(front_text)
    assert front["title"] == "Checkout refactor"
    assert front["session_id"] == "sess-1"
    assert set(front["files"]) == {"checkout.py", "cart.py"}
    assert front["reviewed"] is False


def test_render_digest_empty_sections_say_none_recorded():
    ctx = _ctx_json(modified_files=["a.py"])
    md = render_digest(_SESSION, [{"run_id": "run-1"}], [ctx])
    assert "_none recorded_" in md


def test_render_digest_populates_changed_and_open_sections():
    ctx = _ctx_json(
        modified_files=["a.py"],
        code_correction=CodeCorrectionResult(status="proposed", explanation="Fixed the null check", branch="fix/a").model_dump(),
        feature_plan=FeaturePlanResult(
            status="needs_clarification",
            questions=[{"question": "Which env?", "persona": None}],
        ).model_dump(),
    )
    md = render_digest(_SESSION, [{"run_id": "run-1"}], [ctx])
    assert "Fixed the null check" in md
    assert "Which env?" in md


def test_render_digest_tolerates_missing_or_bad_context_json():
    md = render_digest(_SESSION, [{"run_id": "run-1"}, {"run_id": "run-2"}], [None, "not json"])
    front = yaml.safe_load(md.split("---\n")[1])
    assert front["files"] == []
    assert "_none recorded_" in md


def test_compute_expires_at_default_six_months():
    assert compute_expires_at("2026-08-10T00:00:00").startswith("2027-02-10")


def test_compute_expires_at_explicit_months():
    # Jan 31 + 1 month clamps to Feb's last day (2026 is not a leap year), not March 3.
    assert compute_expires_at("2026-01-31T00:00:00", retention_months=1) == "2026-02-28T00:00:00"


def test_compute_expires_at_env_override(monkeypatch):
    monkeypatch.setenv("SESSION_DIGEST_RETENTION_MONTHS", "1")
    assert compute_expires_at("2026-08-10T00:00:00").startswith("2026-09-10")
