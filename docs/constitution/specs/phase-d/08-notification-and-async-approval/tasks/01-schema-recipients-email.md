# Task 01 — Preferences schema, recipient resolution, email delivery

**Spec:** [08 — Notification & Async Approval](../spec-plan.md)
**Covers Implementation Plan steps:** 1 (schema), 2 (recipient resolution), 3 (delivery record,
threading/dedupe), 4 (email channel)
**Not covered here:** step 7 (digest scheduler), step 8 (PR rejection write-back), step 9
(preferences UI) — `tasks/02`. Steps 5–6 (Slack app + signed callback) are out of scope for this
spec's v1 per Verified Decision D1 and are not in either task file.

---

## ⚠️ Before you start

- **Read the spec's Verified Decisions D1–D6 in full** before touching code. The shape that matters
  most here: **v1 is notify-and-link only.** There is no approve/reject action anywhere in this
  task — email delivery is a message with a link into the app, nothing more. Do not build a
  callback, a signature check, or an identity-mapping table; those only exist to secure an
  actionable path, and D1 closed that path for v1.
- **Only email is routed per user in v1** (D2). Slack stays exactly as it is today
  (`agent_core/integrations/slack.py`, `agent_monitoring/notifications.py`'s existing
  `notify_approval_created`) — do not add per-user Slack routing, a Slack app, or OAuth in this
  task. The existing Slack call can gain a deep link appended to its message text (cheap, no schema
  change) but that is optional polish, not this task's point.
- **D3 means there is no new identity-linking table or flow.** The recipient's email *is*
  `users.email` (already on the table since [migration 0002](../../../../../../agent_monitoring/migrations/versions/0002_identity_tables.py)).
  If you find yourself designing a "verify this address" step, stop — that is solving a problem D3
  already closed.
- **Schema changes go through Alembic**, per [ADR 0019](../../../../../decisions/0019-alembic-is-the-schema-change-mechanism-for-both-backends.md) —
  do not hand-edit `db_sqlite.py`/`db_postgres.py` `CREATE TABLE` blocks the way pre-Alembic code
  did. Follow the pattern in `agent_monitoring/migrations/versions/0002_identity_tables.py` and
  `.../0005_actor_attribution.py`: one new revision file, `op.create_table`/`op.add_column`, a real
  `downgrade()`. Both backends are covered by the same revision — that is the point of ADR 0019.
- **`db_sqlite.py`/`db_postgres.py` still need the new functions** (create preference, list
  recipients, record a delivery) even though the tables themselves come from Alembic now — mirror
  the existing pattern (e.g. `create_approval` in both files with identical signatures).
- Read `agent_monitoring/notifications.py` and `agent_core/integrations/slack.py` in full first —
  both are short, and the "never raises, no-ops without config" tolerance in `notifications.py`'s
  docstring is a standard this task must preserve for the new email path too.
- Record the test baseline before your first edit: `uv sync --extra dev --extra monitoring && uv
  run pytest`.

---

## Steps

1. **Migration** (`agent_monitoring/migrations/versions/000X_notification_preferences.py`,
   `down_revision` pointing at the current head):
   - `notification_preferences(user_id FK, org_id FK, event_type TEXT, channel TEXT, frequency
     TEXT, created_at TEXT)` — composite primary key `(user_id, org_id, event_type, channel)`. No
     row for a user/event/channel means "use the default" (D4), so an empty table is a valid,
     working state — do not seed defaults into rows.
   - `notification_deliveries(id TEXT PRIMARY KEY, approval_id TEXT FK nullable, run_id TEXT FK,
     user_id TEXT FK, channel TEXT, external_ref TEXT nullable, status TEXT, sent_at TEXT)`.
     `external_ref` exists for future channels that need a message/thread id to update (Slack,
     once D1's deferred work happens) — email in this task can leave it null or store the
     Message-ID, either is fine, but do not build threading logic around it yet: a single run's
     several approvals become **one email**, not a thread of several, see step 3.
2. **`db_sqlite.py` / `db_postgres.py`** — add, identical signatures in both files:
   - `get_notification_preference(conn, user_id, org_id, event_type, channel) -> Optional[str]`
     (returns frequency or `None` for "use default")
   - `upsert_notification_preference(conn, user_id, org_id, event_type, channel, frequency)`
   - `list_org_member_emails(conn, org_id) -> list[tuple[user_id, email]]` — reuses `org_members` /
     `users` from migration 0002; this is the D5 "everyone in the org" resolution, there is no
     other filter to apply
   - `record_notification_delivery(conn, id, approval_id, run_id, user_id, channel, external_ref,
     status, sent_at)`
3. **Recipient resolution + dedupe** (`agent_monitoring/notifications.py`):
   - Replace the single-webhook assumption in `notify_approval_created` with: resolve the org from
     the run, resolve recipients via `list_org_member_emails`, and for each recipient look up their
     `event_type="approval"` preference (default: immediate, per D4) before sending.
   - **One run, one email per recipient, not one per approval.** If a second approval on the same
     run arrives before the first email would have been superseded, this is where "one run = one
     thread" (the spec's Contracts section) becomes, for email, "one open notification per
     (run_id, user_id) gets its body updated/resent, not duplicated" — check
     `notification_deliveries` for an existing undelivered/recent row for that `(run_id, user_id)`
     before inserting a new one. Do not build a generic pub/sub or queue for this — a direct
     SELECT-then-INSERT is enough at this scale, per the anti-bloat limits in
     `99-execution-enforcement.md`.
   - Preserve the existing behavior: never raise, log and continue on any delivery failure, and the
     function still no-ops cleanly when nothing is configured (no SMTP config → skip email, exactly
     like Slack's `slack_client_from_env() -> None` no-op today).
4. **Email channel** (`agent_core/integrations/email.py`, new file — justified: there is no
   existing email-sending code anywhere in `agent_core/integrations/`, and every existing connector
   in that directory is one file per channel, e.g. `slack.py`, `confluence.py`):
   - `email_client_from_env() -> Optional[EmailClient]`, no-op (`None`) unless SMTP config
     (`SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, optional `SMTP_USER`/`SMTP_PASSWORD`) is set — mirrors
     `slack_client_from_env()` exactly.
   - `EmailClient.send(to: str, subject: str, body: str) -> bool` using stdlib `smtplib`/`email` —
     no new dependency; the spec's own text calls email "the only channel that needs no prior
     integration," which includes not adding an SDK for it.
   - Message body includes the label (reuse `_LABELS` from `notifications.py`), the run id, the PR
     url if present, and a deep link into the app (`{APP_BASE_URL}/inbox` or the specific approval
     route if [04](../../04-workspace-shell-and-navigation/spec-plan.md) has one — check
     `agent_monitoring/frontend/src/` routes before inventing a path).

---

## Evaluation Criteria

- `uv run pytest` passes with the same or higher count than the recorded baseline; no existing test
  regresses.
- A fresh `alembic upgrade head` (both a clean SQLite file and a throwaway Postgres, per the
  precedent in [ADR 0007](../../../../../decisions/0007-storage-backend-router.md)'s verification
  note) creates `notification_preferences` and `notification_deliveries` with the columns above, in
  both backends, from the same revision file.
- With `SMTP_HOST` unset, `notify_approval_created` for a run with an org and members completes
  without raising and without sending anything — verified by calling it directly and asserting no
  exception and no row appended to `notification_deliveries` with `status="sent"`.
- With SMTP env vars pointed at a local test SMTP sink (e.g. Python's `smtpd`/`aiosmtpd` or a
  mailhog-style container, operator's choice), triggering `notify_approval_created` for an org with
  two members produces exactly two delivered emails, each containing the run id and a link.
- Calling `notify_approval_created` twice in quick succession for the same `run_id` before either
  delivery is considered stale produces **one** delivered email per recipient, not two — proving
  the dedupe check in step 3.
- A user with an explicit `notification_preferences` row of `frequency="digest"` for
  `event_type="approval"` does **not** receive an immediate email (digest delivery itself is
  `tasks/02`'s scheduler — this criterion only proves the preference is read and honored as "not
  immediate," not that a digest is ever sent).
- `git diff --stat` shows changes confined to: one new migration file, `db_sqlite.py`,
  `db_postgres.py`, `db.py` (the new functions need adding to its explicit re-export list, same as
  every prior schema addition), `notifications.py`, one new `agent_core/integrations/email.py`, and
  a one-call-site wiring change in `api.py`'s existing `_approve_patch_approval` to pass
  `conn`/`org_id` into the already-existing `notify_approval_created` call. **No new routes** —
  this task ships no callback and no API surface, per D1.
