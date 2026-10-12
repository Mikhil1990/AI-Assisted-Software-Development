"""change_log — the change record database triggers write (ADR 0266; spec phase-b/99 tasks/04).

One row per insert, update or delete on the tables an open page shows, written by an AFTER
trigger in the same transaction as the change. A write from any process — a web request or an
`agent-cli` job subprocess — is recorded the same way. The org change stream reads it
(`list_changes_since`) and prunes rows older than 1 hour (`prune_changes`).

`_TRIGGERS` is ADR 0266 §3. Both dialects build their triggers from it, so the SQLite and
Postgres branches always name the same tables (ADR 0007 lockstep). A run session with no
request writes nothing (request 12 #9). A table added to a page's read later needs its trigger
in a new migration; a later SQLite migration that recreates one of these tables must re-create
its three triggers.

Revision ID: 0074_change_log
Revises: 0073_repo_docs_choices
Create Date: 2026-10-12

"""
from alembic import op

revision = "0074_change_log"
down_revision = "0073_repo_docs_choices"
branch_labels = None
depends_on = None

# (table, kind, org expression, key expression, WHEN condition or None). `{r}` is NEW, or OLD on DELETE.
_TRIGGERS = [
    ("dossiers", "request", "{r}.tenant_id", "{r}.id", None),
    ("dossier_learnings", "request", "{r}.tenant_id", "{r}.dossier_id", None),
    ("dossier_notes", "request", "{r}.tenant_id", "{r}.dossier_id", None),
    ("feature_scores", "request", "{r}.tenant_id", "{r}.dossier_id", None),
    ("sessions", "request", "{r}.org_id", "{r}.dossier_id", "{r}.dossier_id IS NOT NULL"),
    (
        "dossier_persona_delegations",
        "request",
        "COALESCE((SELECT d.tenant_id FROM dossiers d WHERE d.id = {r}.dossier_id), '')",
        "{r}.dossier_id",
        None,
    ),
    ("packets", "request", "{r}.tenant_id", "{r}.subject_id", "{r}.subject_type = 'dossier'"),
    ("approvals", "request", "{r}.tenant_id", "''", None),
    ("recommendations", "request", "{r}.tenant_id", "''", None),
    ("repo_connections", "repo", "{r}.org_id", "{r}.id", None),
    ("jobs", "job", "{r}.tenant_id", "{r}.job_id", None),
]

_OPS = [("INSERT", "NEW"), ("UPDATE", "NEW"), ("DELETE", "OLD")]

_SQLITE_NOW = "strftime('%Y-%m-%dT%H:%M:%fZ', 'now')"
_POSTGRES_NOW = "to_char(now() AT TIME ZONE 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS.MS\"Z\"')"


def _insert(kind: str, org: str, key: str, r: str, now: str) -> str:
    return (
        'INSERT INTO change_log (org_id, kind, "key", changed_at) '
        f"VALUES ({org.format(r=r)}, '{kind}', {key.format(r=r)}, {now});"
    )


def _trigger_name(table: str, op_name: str) -> str:
    return f"change_log_{table}_{op_name.lower()}"


def upgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        op.execute(
            """
            CREATE TABLE change_log (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                org_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                "key" TEXT NOT NULL DEFAULT '',
                changed_at TEXT NOT NULL
            )
            """
        )
        op.execute("CREATE INDEX idx_change_log_org_seq ON change_log (org_id, seq)")
        for table, kind, org, key, when in _TRIGGERS:
            for op_name, r in _OPS:
                when_sql = f" WHEN {when.format(r=r)}" if when else ""
                op.execute(
                    f"CREATE TRIGGER {_trigger_name(table, op_name)} AFTER {op_name} ON {table}"
                    f"{when_sql} BEGIN {_insert(kind, org, key, r, _SQLITE_NOW)} END"
                )
    else:
        op.execute(
            """
            CREATE TABLE change_log (
                seq BIGSERIAL PRIMARY KEY,
                org_id TEXT NOT NULL,
                kind TEXT NOT NULL,
                "key" TEXT NOT NULL DEFAULT '',
                changed_at TEXT NOT NULL
            )
            """
        )
        op.execute("CREATE INDEX idx_change_log_org_seq ON change_log (org_id, seq)")
        for table, kind, org, key, when in _TRIGGERS:
            op.execute(
                f"CREATE FUNCTION change_log_{table}() RETURNS trigger LANGUAGE plpgsql AS $$\n"
                "BEGIN\n"
                "  IF TG_OP = 'DELETE' THEN\n"
                f"    {_insert(kind, org, key, 'OLD', _POSTGRES_NOW)}\n"
                "  ELSE\n"
                f"    {_insert(kind, org, key, 'NEW', _POSTGRES_NOW)}\n"
                "  END IF;\n"
                "  RETURN NULL;\n"
                "END;\n"
                "$$"
            )
            for op_name, r in _OPS:
                when_sql = f" WHEN ({when.format(r=r)})" if when else ""
                op.execute(
                    f"CREATE TRIGGER {_trigger_name(table, op_name)} AFTER {op_name} ON {table}"
                    f" FOR EACH ROW{when_sql} EXECUTE FUNCTION change_log_{table}()"
                )


def downgrade() -> None:
    sqlite = op.get_bind().dialect.name == "sqlite"
    for table, _kind, _org, _key, _when in _TRIGGERS:
        for op_name, _r in _OPS:
            if sqlite:
                op.execute(f"DROP TRIGGER IF EXISTS {_trigger_name(table, op_name)}")
            else:
                op.execute(f"DROP TRIGGER IF EXISTS {_trigger_name(table, op_name)} ON {table}")
        if not sqlite:
            op.execute(f"DROP FUNCTION IF EXISTS change_log_{table}()")
    op.execute("DROP INDEX IF EXISTS idx_change_log_org_seq")
    op.execute("DROP TABLE IF EXISTS change_log")
