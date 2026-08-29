"""org_members.role — binary admin|member org role (phase-b/10 unit S1, task 01)

Adds a `role` column to `org_members` (`NOT NULL DEFAULT 'member'`, DB
`CHECK (role IN ('admin','member'))`), per ADR 0045 / VD1. The `0002` migration's
"No role column (D6)" note is superseded: ADR 0037 made persona-slot assignment an
admin act, so an admin role is now a prerequisite for the stakeholder graph.

Backfill (VD2): the earliest-joined member of each org becomes `admin` — tie-broken
by `user_id` so the result is deterministic when two rows share `created_at`.
Everyone else stays `member`. Prod is effectively empty, so the blast radius is nil;
the rule is written down so it is not re-decided per environment.

`platform_roles` (ADR 0017) is untouched (VD7).

Revision ID: 0014_org_member_roles
Revises: 0013_audit_reports
Create Date: 2026-08-29

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "0014_org_member_roles"
down_revision = "0013_audit_reports"
branch_labels = None
depends_on = None

_BACKFILL = sa.text(
    """
    UPDATE org_members SET role = 'admin'
    WHERE (org_id, user_id) IN (
        SELECT m.org_id, m.user_id
        FROM org_members m
        JOIN (
            SELECT org_id, MIN(created_at) AS min_created
            FROM org_members GROUP BY org_id
        ) f ON f.org_id = m.org_id AND f.min_created = m.created_at
        WHERE m.user_id = (
            SELECT MIN(m2.user_id) FROM org_members m2
            WHERE m2.org_id = m.org_id AND m2.created_at = m.created_at
        )
    )
    """
)


_SQLITE_RECREATE_WITH_CHECK = [
    """
    CREATE TABLE org_members_new (
        org_id TEXT NOT NULL REFERENCES orgs(id),
        user_id TEXT NOT NULL REFERENCES users(id),
        created_at TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'member' CHECK (role IN ('admin', 'member')),
        PRIMARY KEY (org_id, user_id)
    )
    """,
    "INSERT INTO org_members_new (org_id, user_id, created_at, role) "
    "SELECT org_id, user_id, created_at, role FROM org_members",
    "DROP TABLE org_members",
    "ALTER TABLE org_members_new RENAME TO org_members",
]

_SQLITE_RECREATE_NO_CHECK = [
    """
    CREATE TABLE org_members_new (
        org_id TEXT NOT NULL REFERENCES orgs(id),
        user_id TEXT NOT NULL REFERENCES users(id),
        created_at TEXT NOT NULL,
        PRIMARY KEY (org_id, user_id)
    )
    """,
    "INSERT INTO org_members_new (org_id, user_id, created_at) "
    "SELECT org_id, user_id, created_at FROM org_members",
    "DROP TABLE org_members",
    "ALTER TABLE org_members_new RENAME TO org_members",
]


def upgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        # Alembic's batch recreate would not carry a column added earlier in the
        # same run into the new table DDL, so recreate by hand. `org_members` is
        # tiny and its schema is fixed (migration 0002).
        op.execute("ALTER TABLE org_members ADD COLUMN role TEXT NOT NULL DEFAULT 'member'")
        for stmt in _SQLITE_RECREATE_WITH_CHECK:
            op.execute(stmt)
    else:
        op.add_column(
            "org_members",
            sa.Column("role", sa.Text(), nullable=False, server_default="member"),
        )
        op.create_check_constraint(
            "ck_org_members_role", "org_members", "role IN ('admin', 'member')"
        )

    op.execute(_BACKFILL)


def downgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        for stmt in _SQLITE_RECREATE_NO_CHECK:
            op.execute(stmt)
    else:
        op.drop_constraint("ck_org_members_role", "org_members", type_="check")
        op.drop_column("org_members", "role")
