"""org_cloud_grants — the delegated cloud step: a signed single-purpose capability and
its wait state (unit R14, ADR 0082 §3, spec phase-b/32 `tasks/02`)

The org admin who signs up is frequently not the person who holds cloud access — a
contractor, or a separate infrastructure team on a change-ticket schedule. ADR 0082 §3
lets the admin hand the cloud step to that person by a signed, single-purpose, expiring
link that requires no account and authorizes exactly one thing: complete this grant for
this org. It is the first capability in the product that is not an org session.

Seven nullable text columns, all delegation state for the one active link per grant:

- ``delegation_jti``          the current link's id; matched against the token's ``jti``
                              on every request. NULL = no active delegation. Clearing it
                              (revoke) or overwriting it (re-issue) kills the old link
                              within the same request cycle — the token's own ``exp`` is
                              only the outer bound.
- ``delegation_recipient``    who the admin says they sent it to (free text — we do not
                              send the mail; the admin copies the link). Shown in the
                              wait state so a hand-off that stalled is distinguishable
                              from one that was ignored (ADR 0082 §3).
- ``delegation_issued_by``    the admin's user id — recorded, but actions taken under the
                              link are attributed to the link, not to them (ADR 0082 §3).
- ``delegation_issued_at`` / ``delegation_expires_at``   the window.
- ``delegation_opened_at``    first time the recipient loaded the grant under the link;
                              NULL until then.
- ``delegation_revoked_at``   set when the admin revokes; a revoked link explains itself
                              and offers nothing else.

``audience`` and ``external_id`` are untouched here and by every delegation operation — a
re-issued link never re-mints them (ADR 0082 §1, spec VD2).

Revision id kept short (the Postgres ``alembic_version.version_num`` is ``VARCHAR(32)``;
see ``0033``'s note — this does not deepen that).

Revision ID: 0035_cloud_grant_delegation
Revises: 0034_grant_preflight
Create Date: 2026-09-04

"""
from alembic import op
import sqlalchemy as sa

revision = "0035_cloud_grant_delegation"
down_revision = "0034_grant_preflight"
branch_labels = None
depends_on = None

_COLUMNS = (
    "delegation_jti",
    "delegation_recipient",
    "delegation_issued_by",
    "delegation_issued_at",
    "delegation_expires_at",
    "delegation_opened_at",
    "delegation_revoked_at",
)


def upgrade() -> None:
    for name in _COLUMNS:
        op.add_column("org_cloud_grants", sa.Column(name, sa.Text(), nullable=True))


def downgrade() -> None:
    for name in reversed(_COLUMNS):
        op.drop_column("org_cloud_grants", name)
