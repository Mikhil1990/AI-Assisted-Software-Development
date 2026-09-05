"""founder_links — the founder-link mint/consume token (unit P8, ADR 0091,
spec phase-b/36 `tasks/02`)

Org founding is founder-link-only: the product owner mints a single-use, 7-day-TTL,
email-bound token for one customer email, and consuming it (at `/auth/founder/{token}`,
folded into the OIDC callback) founds that customer's org with the signer as its admin.
This migration adds the one table the mint/consume pair reads and writes.

`token` is the primary key — an opaque, CSPRNG-minted string (`auth.py::new_founder_token`),
never derived from `email` or anything guessable (VD2: a bearer link is the whole risk
this design avoids, so the token itself must not be predictable either). `email` is
lowercased at write time (VD11). `consumed_at`/`consumed_by_user_id` are nullable and set
together, exactly once, by `db.consume_founder_link`'s atomic
`UPDATE ... WHERE consumed_at IS NULL` — that `WHERE` clause is what makes a second
consume attempt a no-op rather than a race (VD3).

No index beyond the primary key: mint/consume both look up by `token` alone, and this
table is never listed or joined.

Revision ID: 0039_founder_links
Revises: 0038_aws_grant_regions
Create Date: 2026-09-05

"""
from alembic import op
import sqlalchemy as sa

revision = "0039_founder_links"
down_revision = "0038_aws_grant_regions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "founder_links",
        sa.Column("token", sa.Text(), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("minted_by", sa.Text(), nullable=False),
        sa.Column("minted_at", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.Text(), nullable=False),
        sa.Column("consumed_at", sa.Text(), nullable=True),
        sa.Column("consumed_by_user_id", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("token", name="pk_founder_links"),
    )


def downgrade() -> None:
    op.drop_table("founder_links")
