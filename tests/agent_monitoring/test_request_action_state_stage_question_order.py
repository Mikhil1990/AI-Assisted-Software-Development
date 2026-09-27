"""Request 04 statement #70 (ADR 0222 §2, unit U40) — the production defect diagnosed in
`docs/status/frontend-ux.md` "2026-09-27 — request page deadlock diagnosed": among several
pending `planning_question` gates for the same live stage, `compute_request_action_state`
must pick the one whose persona ranks first in the ratified sign-off order
(`_signoff_rank`/`_SIGNOFF_ORDER`), never the newest by `created_at` (the order
`list_approvals` hands it in production). `request_sequence` itself is stubbed here — it is
untouched by this fix and exercised elsewhere; this test isolates the one line that changed.
"""
import json
from unittest.mock import patch

from agent_monitoring import db
from agent_monitoring.api import _helpers

from .conftest import SEED_ORG_ID


def _question(approval_id: str, persona: str, created_at: str, dossier_id: str) -> dict:
    return {
        "id": approval_id,
        "type": "planning_question",
        "status": "pending",
        "persona": persona,
        "assigned_to": None,
        "created_at": created_at,
        "patch_data": json.dumps({"dossier_id": dossier_id, "questions": [{"target_stage": "analysis"}]}),
    }


def test_stage_question_pick_is_signoff_rank_not_newest_first(client):
    _, db_path = client
    conn = db.get_connection(db_path)
    try:
        dossier_id = "dos-order"
        dossier = {"id": dossier_id, "claims_json": None, "primary_run_id": None}
        # `list_approvals` orders `created_at DESC` in production — reproduced here so the
        # newest-first bug would surface if the fix regressed: security_compliance is
        # newest, domain_expert is oldest, product_manager (no `_SIGNOFF_ORDER` entry) is
        # in between.
        approvals = [
            _question("sec-1", "security_compliance", "2026-09-27T21:19:59+00:00", dossier_id),
            _question("pm-1", "product_manager", "2026-09-27T21:19:00+00:00", dossier_id),
            _question("de-1", "domain_expert", "2026-09-27T21:18:09+00:00", dossier_id),
        ]
        with patch.object(
            _helpers,
            "request_sequence",
            return_value={"sequenced": True, "steps": [], "live": None, "live_steps": [], "live_stage": "analysis"},
        ):
            next_action, waiting = _helpers.compute_request_action_state(dossier, approvals, conn, SEED_ORG_ID)
        assert next_action == {"item_id": "de-1", "kind": "question"}
        assert waiting is None
    finally:
        conn.close()
