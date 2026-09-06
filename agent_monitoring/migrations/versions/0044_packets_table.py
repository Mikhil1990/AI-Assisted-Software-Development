"""packets: the typed hand-off envelope, dossier_handoffs folded in and dropped
(unit D10, ADR 0099 §1/§2/§3, spec phase-d/19 `tasks/01`)

**The only migration in this spec.** One `packets` table with a `type` discriminator
replaces the single-purpose `dossier_handoffs` (revision `0042`): every row folds in as
`type='repo_handoff'`, `subject_type='dossier'`, `subject_id=<dossier_id>`,
`repo_connection_ids=[<repo_connection_id>]`, `signed_against=<section_05_version>`,
`producer='agent'`, `status='signed'`. `dossier_handoffs` is then dropped — leaving the
two tables side by side was considered and rejected (ADR 0099 §3, VD4).

`downgrade()` restores `dossier_handoffs` byte-for-byte: `signed_against` becomes
`section_05_version` again, and every other `packets` row (there are none yet — no other
type is created before `tasks/02`) is simply left in `packets`, which is then dropped.

Revision ID: 0044_packets_table
Revises: 0043_repo_profile
Create Date: 2026-09-06

"""
import json
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa

revision = "0044_packets_table"
down_revision = "0043_repo_profile"
branch_labels = None
depends_on = None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def upgrade() -> None:
    bind = op.get_bind()

    op.create_table(
        "packets",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("producer", sa.Text(), nullable=False),  # agent | customer_upload | absent
        sa.Column("produced_by", sa.Text(), nullable=True),
        sa.Column("signed_by", sa.Text(), nullable=True),
        sa.Column("signed_at", sa.Text(), nullable=True),
        sa.Column("signed_against", sa.Integer(), nullable=True),
        sa.Column("subject_type", sa.Text(), nullable=False),
        sa.Column("subject_id", sa.Text(), nullable=False),
        sa.Column("repo_connection_ids", sa.Text(), nullable=False),  # JSON array
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("supersedes", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),  # draft|signed|superseded|withdrawn
        sa.Column("created_at", sa.Text(), nullable=False),
    )
    op.create_index(
        "idx_packets_subject", "packets", ["tenant_id", "subject_type", "subject_id", "type"]
    )
    op.create_index("idx_packets_type_status", "packets", ["tenant_id", "type", "status"])

    rows = bind.execute(
        sa.text(
            "SELECT id, tenant_id, dossier_id, repo_connection_id, document_json, "
            "section_05_version, created_at FROM dossier_handoffs"
        )
    ).fetchall()
    for row_id, tenant_id, dossier_id, repo_connection_id, document_json, section_05_version, created_at in rows:
        bind.execute(
            sa.text(
                """
                INSERT INTO packets
                    (id, tenant_id, type, version, producer, produced_by, signed_by,
                     signed_at, signed_against, subject_type, subject_id,
                     repo_connection_ids, payload_json, supersedes, status, created_at)
                VALUES
                    (:id, :tenant_id, 'repo_handoff', 1, 'agent', NULL, NULL,
                     :signed_at, :signed_against, 'dossier', :subject_id,
                     :repo_connection_ids, :payload_json, NULL, 'signed', :created_at)
                """
            ),
            {
                "id": row_id,
                "tenant_id": tenant_id,
                "signed_at": created_at,
                "signed_against": section_05_version,
                "subject_id": dossier_id,
                "repo_connection_ids": json.dumps([repo_connection_id]),
                "payload_json": document_json,
                "created_at": created_at,
            },
        )

    op.drop_index("idx_dossier_handoffs_dossier", table_name="dossier_handoffs")
    op.drop_table("dossier_handoffs")


def downgrade() -> None:
    bind = op.get_bind()

    op.create_table(
        "dossier_handoffs",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("dossier_id", sa.Text(), nullable=False),
        sa.Column("repo_connection_id", sa.Text(), nullable=False),
        sa.Column("document_json", sa.Text(), nullable=False),
        sa.Column("section_05_version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.UniqueConstraint(
            "dossier_id", "repo_connection_id", name="uq_dossier_handoff"
        ),
    )
    op.create_index("idx_dossier_handoffs_dossier", "dossier_handoffs", ["dossier_id"])

    rows = bind.execute(
        sa.text(
            "SELECT id, tenant_id, subject_id, repo_connection_ids, payload_json, "
            "signed_against, created_at FROM packets WHERE type = 'repo_handoff' "
            "AND subject_type = 'dossier'"
        )
    ).fetchall()
    for row_id, tenant_id, dossier_id, repo_connection_ids, payload_json, signed_against, created_at in rows:
        repo_connection_id = json.loads(repo_connection_ids)[0]
        bind.execute(
            sa.text(
                """
                INSERT INTO dossier_handoffs
                    (id, tenant_id, dossier_id, repo_connection_id, document_json,
                     section_05_version, created_at)
                VALUES (:id, :tenant_id, :dossier_id, :repo_connection_id, :document_json,
                        :section_05_version, :created_at)
                """
            ),
            {
                "id": row_id,
                "tenant_id": tenant_id,
                "dossier_id": dossier_id,
                "repo_connection_id": repo_connection_id,
                "document_json": payload_json,
                "section_05_version": signed_against,
                "created_at": created_at,
            },
        )

    op.drop_index("idx_packets_type_status", table_name="packets")
    op.drop_index("idx_packets_subject", table_name="packets")
    op.drop_table("packets")
