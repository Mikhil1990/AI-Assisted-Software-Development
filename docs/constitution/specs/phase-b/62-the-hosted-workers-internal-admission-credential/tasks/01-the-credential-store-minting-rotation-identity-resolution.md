# Task 01 — The credential store, minting, rotation, identity resolution

**Spec:** [phase-b/62](../spec-plan.md) · **ADR:** [0191](../../../../../decisions/0191-the-hosted-worker-admits-packets-with-a-platform-minted-internal-credential-one-per-org-never-a-persons-pat.md)
**Session:** 1 (first of two; `tasks/02` starts only after every criterion below is verified).
**Migration:** one — `internal_service_credentials` (VD1). **New tests:** none unless the user asks (K7).

---

## ⚠️ Before you start

- Read ADR 0191 §1–§3 and §5 in full, and the spec's **VD1–VD3, VD5**, **Review Notes 1, 2, 3**.
- Read the existing `api_tokens` shape end to end before writing anything new: `auth.py:327-338`
  (`hash_api_token`, `generate_api_token`), `db_sqlite.py:4523-4569` and `db_postgres.py:4417-4467`
  (the five store functions, identical names/signatures), and their re-export in `db.py`'s two
  alphabetical import blocks. **Copy this shape; do not invent a different one.**
- Read `get_identity` in full (`agent_monitoring/api/_helpers.py:5515-5577`) and
  `_require_assigned_or_substitute` (`:1792-1809`) — the new branch inserts between the bearer
  branch (`:5551-5575`) and the `401` fallback (`:5577`); the persona checks already guard on
  `identity.user_id and ...`, so `user_id=None` needs no new guard there — verify this by reading,
  not by assuming.
- Read `_consume_founder_link()` in `agent_monitoring/api/_app.py` (org creation at `:356`) and
  confirm `api_create_org` (`:397`) is still the dead 403 stub it was at spec-writing time — if it
  has changed, stop and say so before hooking anything.
- **This task does not touch the orchestrator, `packet_admission.py`, or `doctor`** — that is
  `tasks/02`. Minting and rotation are written as pure store/auth functions here; `tasks/02` is what
  calls them at dispatch.

## Steps

1. **`pyproject.toml`:** add `cryptography>=42.0.0` as a direct dependency (K2, user-confirmed) —
   it is already resolved transitively via `PyJWT[crypto]>=2.8.0` at v49.0.0 in `uv.lock`; `uv lock`
   should show no version change, only a new direct entry.
2. **Migration `NNNN_internal_service_credentials.py`** (number = highest file in
   `agent_monitoring/migrations/versions/` at session start, plus one — paste the starting `ls`
   before writing it): `op.create_table("internal_service_credentials", id (Text, PK),
   org_id (Text, unique, not null), name (Text, not null), token_hash (Text, not null),
   token_encrypted (Text, not null), prefix (Text, not null), expires_at (Text, not null),
   rotated_at (Text), created_at (Text, not null), revoked_at (Text))` + an index on `org_id`.
   `upgrade()`/`downgrade()` follow `0063_dossier_learnings.py`'s exact shape (module docstring,
   revision/down_revision block, plain `op.create_table`/`op.create_index` — no `batch_alter_table`
   needed since this is a new table, not an ALTER). Verify `upgrade` → `downgrade` → `upgrade` on
   SQLite, printing the schema each way; run the same on Postgres if a local instance is reachable,
   else say so plainly in the implementation log rather than claiming it.
3. **Store functions**, same names/signatures in both `db_sqlite.py` and `db_postgres.py`, added
   under a new `# --- Internal service credentials (ADR 0191, unit R21) ---` section comment
   mirroring the `api_tokens` one:
   - `create_internal_service_credential(conn, cred_id, org_id, name, token_hash, token_encrypted, prefix, expires_at) -> None`
   - `get_internal_service_credential_by_org(conn, org_id) -> Optional[dict]` (the live, non-revoked row)
   - `get_internal_service_credential_by_hash(conn, token_hash) -> Optional[dict]` (unexpired, non-revoked — mirrors `get_api_token_by_hash`'s `WHERE token_hash = ? AND revoked_at IS NULL` plus an expiry check, since this table has no `touch_api_token`-style last-used column to skip)
   - `revoke_internal_service_credential(conn, cred_id) -> None` (sets `revoked_at`)
   - `list_all_orgs(conn) -> List[dict]` — does not exist today (checked: no bare "list every org"
     function in `db_sqlite.py`); needed by `tasks/02`'s `doctor` check. Add it here, alongside the
     other org functions (`create_org`/`get_org` at `:1476-1486`), as `SELECT * FROM orgs`.
   Add all five names to both alphabetical import blocks in `db.py` (postgres block from `:17`,
   sqlite block further down) — same names in both, per the router pattern.
4. **`auth.generate_internal_credential(org_id: str) -> tuple[str, str, str, str]`** (returns
   `(plaintext, prefix, token_hash, token_encrypted)`): `secrets.token_urlsafe(32)` prefixed with a
   distinct marker — confirm it does not collide with `API_TOKEN_PREFIX = "agtp_"` (suggest
   `vgi_`) — hash via the existing `hash_api_token` (reused, not reimplemented), encrypt the
   plaintext via `Fernet(key).encrypt(plaintext.encode())` where `key` comes from
   `agent_core.secrets.default_resolver().resolve("internal-credential-encryption-key",
   env_var="INTERNAL_CREDENTIAL_ENCRYPTION_KEY")` (no `tenant_env` — platform-wide, mirroring
   `git_credentials.py:97-101`'s `github-app-private-key` read). 90-day `expires_at` from `_now()`.
5. **A single mint-or-rotate resolver**, `auth.resolve_internal_credential(conn, org_id) ->
   str` (returns the current plaintext): reads `db.get_internal_service_credential_by_org`; if
   missing, expired, or `expires_at` within 7 days ⇒ mint fresh via step 4, `db.revoke_internal_service_credential`
   on the old row's id (if one existed) immediately after the new row lands (immediate cutover,
   VD3 — no window where both are live), `db.create_internal_service_credential` for the new row,
   return its plaintext (only ever known at mint time — decrypt-at-injection reads
   `token_encrypted` for an unexpired row that did **not** just get minted this call). Otherwise
   decrypt and return the existing row's `token_encrypted` via `Fernet(key).decrypt(...)`.
   **This one function is both the lazy-mint backfill (VD5) and the rotation path (VD3) — no
   separate mechanism, per the ADR's own wording.**
6. **Mint at org creation:** call `auth.resolve_internal_credential(conn, new_org_id)` (discarding
   the return value — the row landing is what matters) right after `db.add_org_member` in
   `_consume_founder_link()` (`_app.py:356`), inside the same `try` the org creation already runs
   in. Do **not** touch `api_create_org` (`:397`) — it is a dead stub.
7. **`get_identity`'s third branch** (`agent_monitoring/api/_helpers.py`, between the bearer block
   ending `:5575` and the `401` fallback at `:5577`): hash the bearer token with the same
   `auth.hash_api_token`, look it up via `db.get_internal_service_credential_by_hash` inside the
   same fail-closed `try/except -> 503` shape the bearer branch uses, and on a match return
   `Identity(org_id=row["org_id"], user_id=None, email=None, auth_source="internal")` — no
   `db.get_user` call (there is no user to fetch). On no match, fall through to the existing `401`.
8. **Map row (corrected location, per the spec's two corrections):** in `map/05-surface-map.md`,
   add a short prose note near the "Deliberately unauthenticated routes" section (`:1590-1615`)
   describing the internal-credential auth path as a third, differently-authenticated caller class
   (scoped to `GET /api/packets/{packet_id}` today — the one route the admission read actually
   calls), and add the `INTERNAL_CREDENTIAL_ENCRYPTION_KEY` row to the "Environment variables"
   table (`:1542` onward, alongside `GITHUB_APP_PRIVATE_KEY`'s row style).

## Evaluation Criteria

Verify with a scratch script under the scratchpad using a temp SQLite DB, printing each result.

1. `alembic upgrade head` → schema of `internal_service_credentials` printed → `alembic downgrade -1`
   → table absent, printed → `alembic upgrade head` again → schema printed, identical to the first.
2. `create_internal_service_credential` → `get_internal_service_credential_by_org` round-trips every
   column; `get_internal_service_credential_by_hash` finds it by hash; `revoke_internal_service_credential`
   then makes both lookups return `None`/absent. Run against SQLite; run against Postgres if a local
   instance is reachable, else print "Postgres round trip not run — no local instance" verbatim in
   the log.
3. `auth.resolve_internal_credential` on a fresh org mints a row (print the row, minus plaintext,
   plus the returned plaintext's length); called again immediately returns the **same** plaintext
   (no unnecessary remint); called against a hand-crafted row with `expires_at` 3 days out re-mints,
   and the old row's `revoked_at` is set (print before/after `internal_service_credentials` rows for
   that org — exactly one non-revoked row after rotation).
4. `get_identity` given a bearer token equal to a minted plaintext returns
   `Identity(org_id=..., user_id=None, auth_source="internal")`; given a revoked one's old plaintext,
   falls through to `401`. Print both `Identity` reprs / the 401.
5. A persona-gated route (pick one, e.g. `_require_assigned_or_substitute` called directly with the
   internal `Identity` against a real dossier row) raises `DossierGateForbidden` — not an unguarded
   `AttributeError` or a 500 — because `identity.user_id` is falsy at every comparison. Print the
   raised exception's type and message.
6. `uv run pytest` — count recorded; this task adds no new tests (K7).
