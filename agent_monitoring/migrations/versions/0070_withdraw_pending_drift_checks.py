"""withdraw_pending_drift_checks — the close no longer opens a drift check, so the ones
still pending can never be answered (ADR 0250 §4).

Data only, no schema change. Every `pending` `drift_check` approval becomes
`withdrawn` / `stale` — the status and decision a superseded section sign-off already uses
(`withdraw_stale_section_signoffs`). The request then leaves the Inbox, and the benchmark
reads the row as `not_classified`. Downgrade is a no-op: the rows cannot be told apart from
any other withdrawn row, and re-opening an unanswerable card is not wanted.

Revision ID: 0070_withdraw_pending_drift_checks
Revises: 0069_section_claim_checks
Create Date: 2026-10-03

"""
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa

revision = "0070_withdraw_pending_drift_checks"
down_revision = "0069_section_claim_checks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.get_bind().execute(
        sa.text(
            "UPDATE approvals SET status = 'withdrawn', decision = 'stale', "
            "reason = 'Withdrawn: the close no longer asks this question (ADR 0250)', "
            "resolved_at = :now, resolved_by = NULL "
            "WHERE type = 'drift_check' AND status = 'pending'"
        ),
        {"now": datetime.now(timezone.utc).isoformat()},
    )


def downgrade() -> None:
    pass
