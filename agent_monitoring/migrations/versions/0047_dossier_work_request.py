"""dossiers gain the work request: work_kind, request_text, requested_by
(unit D15, ADR 0104 §1/§2, spec phase-d/23 `tasks/02`)

Three additive, nullable columns on `dossiers` — same shape as `0045_approval_decision`'s
plain `ADD COLUMN` pair:

- `work_kind`     — one of the nine vocabulary values (`_helpers.WORK_KINDS`), or `NULL`
  for a dossier opened before this task, or opened by an ingress that has not yet had a
  human set one (ADR 0104 §1/VD4 — nothing computes this).
- `request_text`  — the requester's free-text write-up.
- `requested_by`  — the user id of whoever raised the request.

**No backfill.** A dossier opened before this task has no write-up and never will;
inventing one would be a fabricated record. Every existing row keeps working with all
three columns `NULL`.

Revision ID: 0047_dossier_work_request
Revises: 0046_feature_scores
Create Date: 2026-09-07

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0047_dossier_work_request"
down_revision = "0046_feature_scores"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("dossiers", sa.Column("work_kind", sa.Text(), nullable=True))
    op.add_column("dossiers", sa.Column("request_text", sa.Text(), nullable=True))
    op.add_column("dossiers", sa.Column("requested_by", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("dossiers") as batch_op:
        batch_op.drop_column("requested_by")
        batch_op.drop_column("request_text")
        batch_op.drop_column("work_kind")
