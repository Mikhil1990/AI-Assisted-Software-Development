"""product_profiles + product_profile_answers — the onboarding interview's answer
store (unit D6, ADR 0071 §1/§4/§5).

`product_profiles` is one row per product; a product may span repos (`repo_connections`
rows associate to it in a later task — no FK is added here). `product_profile_answers`
mirrors `baseline_sections` (ADR 0047) deliberately: the same versioned,
content-hash-diffed, `observed`-until-`ratified` shape, one row per `field_key` against
the authored ontology (`agent_core/ontology/product_ontology.v1.json`).

A field whose authoritative home is `org_runtime_config` or `repo_connections` still
gets an answer row here (it records that the field was asked and answered) — the
authoritative value stays where P7/phase-d/01 put it (ADR 0071 §4, Review Note 1).

Additive only: no change to `org_runtime_config`, `repo_connections`, `approvals`, or
any existing table.

Revision ID: 0029_product_profile
Revises: 0028_doc_mirror_files
Create Date: 2026-09-01

"""
from alembic import op
import sqlalchemy as sa

revision = "0029_product_profile"
down_revision = "0028_doc_mirror_files"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "product_profiles",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("org_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("ontology_version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
    )
    op.create_index("idx_product_profiles_tenant", "product_profiles", ["tenant_id"])
    op.create_index("idx_product_profiles_org", "product_profiles", ["org_id"])

    op.create_table(
        "product_profile_answers",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("tenant_id", sa.Text(), nullable=False),
        sa.Column("product_profile_id", sa.Text(), nullable=False),
        sa.Column("field_key", sa.Text(), nullable=False),
        sa.Column("value_json", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("content_hash", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="observed"),
        sa.Column("ratified_against_version", sa.Integer(), nullable=True),
        sa.Column("ratified_by", sa.Text(), nullable=True),
        sa.Column("ratified_at", sa.Text(), nullable=True),
        sa.Column("produced_by", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.UniqueConstraint("product_profile_id", "field_key", name="uq_profile_answer_field"),
    )
    op.create_index("idx_profile_answers_tenant", "product_profile_answers", ["tenant_id"])
    op.create_index(
        "idx_profile_answers_profile", "product_profile_answers", ["product_profile_id"]
    )


def downgrade() -> None:
    op.drop_index("idx_profile_answers_profile", table_name="product_profile_answers")
    op.drop_index("idx_profile_answers_tenant", table_name="product_profile_answers")
    op.drop_table("product_profile_answers")
    op.drop_index("idx_product_profiles_org", table_name="product_profiles")
    op.drop_index("idx_product_profiles_tenant", table_name="product_profiles")
    op.drop_table("product_profiles")
