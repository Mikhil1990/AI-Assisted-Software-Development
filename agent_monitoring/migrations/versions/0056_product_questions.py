"""product_questions — the AI-led interview's clarifying questions (unit U3, ADR 0140
§2/§4, spec phase-b/41 tasks/03), and `product_profiles.last_understood_at`.

One row per question the model asked and was unsure about (ADR 0140 §2), across the
three moments `repo｜cross_repo｜new_repo` (ADR 0140 §2, VD12). A question with
`fact_key` set answers a v3 must-know field and is written through
`ingest_profile_answer` on answer (VD8) so the existing admin-only write-through check
stays the single gate; a question with no `fact_key` is free-form and feeds
`_product_input_document`'s "Clarifications" block on answer (VD9). `options_json` is
2-5 strings, truncated/dropped by the interview module itself before the question ever
reaches this table (VD11) — this migration does not enforce that count, the same way no
migration in this codebase enforces an ontology shape at the DB layer.

`status` starts `open`; a person's answer or dismissal moves it to `answered` /
`dismissed` and stamps `answered_by`/`answered_at`. "I don't know" is `answered` with
both `answer_option` and `answer_text` null (VD8) — distinct from a dismissed question,
which a person chose to set aside rather than answer.

`product_profiles.last_understood_at` (nullable timestamp) is set by every pass (repo,
cross-repo, fit) — VD12 — and compared against each repo's `last_reindexed_at` to drive
the "code changed since we last understood your product" banner (VD14, `tasks/04`'s
job, not built here).

Additive only: no change to `product_profile_answers`, `repo_connections`, `approvals`,
or any existing table's other columns.

Revision ID: 0056_product_questions
Revises: 0055_product_profiles_ontology_v3
Create Date: 2026-09-16

"""
from alembic import op
import sqlalchemy as sa

revision = "0056_product_questions"
down_revision = "0055_product_profiles_ontology_v3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "product_questions",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("product_id", sa.Text(), nullable=False),
        sa.Column("moment", sa.Text(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("options_json", sa.Text(), nullable=False),
        sa.Column("fact_key", sa.Text(), nullable=True),
        sa.Column("source_repo_ids_json", sa.Text(), nullable=False),
        sa.Column("evidence", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False, server_default="open"),
        sa.Column("answer_option", sa.Text(), nullable=True),
        sa.Column("answer_text", sa.Text(), nullable=True),
        sa.Column("answered_by", sa.Text(), nullable=True),
        sa.Column("prompt_version", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("answered_at", sa.Text(), nullable=True),
    )
    op.create_index("idx_product_questions_tenant", "product_questions", ["tenant_id"])
    op.create_index("idx_product_questions_product", "product_questions", ["product_id"])
    op.create_index("idx_product_questions_status", "product_questions", ["product_id", "status"])

    with op.batch_alter_table("product_profiles") as batch_op:
        batch_op.add_column(sa.Column("last_understood_at", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("product_profiles") as batch_op:
        batch_op.drop_column("last_understood_at")

    op.drop_index("idx_product_questions_status", table_name="product_questions")
    op.drop_index("idx_product_questions_product", table_name="product_questions")
    op.drop_index("idx_product_questions_tenant", table_name="product_questions")
    op.drop_table("product_questions")
