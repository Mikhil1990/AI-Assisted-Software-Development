# Task 02 — The product wiki: five authored pages, one compiled slot, and the nine skills seeded

**Spec:** [phase-d/27](../spec-plan.md) · unit **D18** · stream `agent-context`
**Governing ADR:** [0112](../../../../../decisions/0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md) §6, §7, §8
**Migration:** **one** — `0050_wiki_pages`. The spec's second and last. **Never in the same session as
`tasks/01`'s `0049`.**
**Session:** **B**, this task alone — the migration is why it is not grouped with `01`.

## ⚠️ Before you start

- Read [ADR 0112](../../../../../decisions/0112-skills-are-compiled-from-completed-work-one-product-digest-one-product-wiki-per-agent-unsigned-skills.md)
  §6, §7 and §8, and the spec's **VD3, VD4, VD9, VD10, VD12** and **Review Notes 2, 7**.
- Confirm `0049_experience_entries` is at head (`uv run alembic current`). This task's
  `down_revision` is `"0049_experience_entries"`.
- Record the baseline `uv run pytest` count and compare it with what `tasks/01` recorded on close.
- Read the nine `claude_plugin/skills/*/SKILL.md` and
  [future-activities.md](../../../../../vision/future-activities.md) §B2's page list — VD9 is the
  closed form of it.
- **Settled, do not re-open:** one wiki per product (VD3 — no agent-partitioned wiki); the six page
  kinds and which five are authored (VD9); nothing is signed (VD10); `org_id ≡ tenant_id` (VD12).
- **The compile does not exist yet.** This task seeds and exposes; `tasks/03` writes.

## Steps

1. **Write `agent_monitoring/migrations/versions/0050_wiki_pages.py`** (`down_revision =
   "0049_experience_entries"`), creating one table `wiki_pages`:

   | Column | Type | Notes |
   |---|---|---|
   | `id` | Text, PK | |
   | `tenant_id` | Text, not null | the only scope (VD12) |
   | `scope` | Text, not null | `product` for pages 1–6; `agent:<agent_key>` for a compiled skill (VD4) |
   | `page_key` | Text, not null | `who_signs｜always_ask_never｜feature_lifecycle｜recurring_skills｜brain_pointer` for pages 1–5; `learned:<work_kind>` for page 6; `skill` when `scope` is `agent:<key>` |
   | `origin` | Text, not null | `authored` or `compiled`. **Pages 1–5 are `authored`; nothing may write a `compiled` row for those five `page_key`s** (VD9) |
   | `body_md` | Text, not null | |
   | `version` | Integer, not null | bumped on every write |
   | `input_digest` | Text, nullable | the compile's no-op gate, same shape as `sessions.input_digest` (ADR 0049 §3) |
   | `updated_at` | Text, not null | ISO-8601 UTC |
   | `updated_by` | Text, nullable | a user id for `authored`; the pass identifier for `compiled` |

   Unique index on `(tenant_id, scope, page_key)`; index on `(tenant_id, origin)`.
   `downgrade()` drops the table. **No `signed_by`, `signed_at` or `signed_against` column** — a
   compiled skill is `observed` and unsignable (VD10). **No `stale` column** — an `observed` object can
   never be stale ([ADR 0035](../../../../../decisions/0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md)).

2. **Add a structural guard, not a prompt instruction** (Review Note 2). A module-level frozen constant
   — `AUTHORED_PAGE_KEYS` — names the five, and the write path **raises** when asked to store
   `origin='compiled'` against one of them. This is the enforcement VD9 requires; a prompt telling a
   model not to touch them is not.

3. **Add store functions to both backends** and export through `agent_monitoring/db.py`:
   `upsert_wiki_page`, `get_wiki_page`, `list_wiki_pages(conn, org_id, *, scope=None, origin=None)`,
   `delete_wiki_page`.

4. **Seed on first use, per tenant.** When a tenant has no `wiki_pages` rows, create the five
   `authored` product pages with the short starter text VD9 names — *who must sign* · *Always / Ask /
   Never that apply everywhere* · *how a feature opens and closes* · *recurring skills that apply
   everywhere* · *where the brain lives*. The fifth is **a pointer, never a copy** of the brain
   (§B2's standing prohibition). **No `learned:<kind>` page is seeded** — a kind never observed has no
   page (VD9).

5. **Seed the nine skills.** One `scope='agent:<key>'`, `page_key='skill'`, `origin='authored'` row per
   `claude_plugin/skills/*/SKILL.md`, `body_md` the file's current text. These are **the seed and are
   overwritable by the compile** (VD10, D-7) — record that in the module docstring so no later
   implementer treats them as a protected floor.

6. **Read routes only.** `GET /api/wiki/pages` (optional `scope`, `origin` filters) and
   `GET /api/wiki/pages/{scope}/{page_key}`, tenant-scoped through the existing identity path. Plus
   `PUT` for the five **authored** product pages only, admin-gated per
   [ADR 0045](../../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md).
   **No approval is created by any route here, and no route may be reachable from an approvals queue**
   (VD10).

7. **Reconcile the docs the hook names**; add the `map/04-data-contracts.md` row for `wiki_pages` and
   the `map/05-surface-map.md` rows for the new routes. No new tests (K7); run the suite.

## Evaluation Criteria

1. `alembic upgrade head` → `downgrade -1` → `upgrade head` round-trips on SQLite. Paste exit codes.
2. `.schema wiki_pages` shows the ten columns and both indexes, and **contains none of**
   `signed_by`, `signed_at`, `signed_against`, `stale` — assert with a grep whose output is empty
   (VD10).
3. `AUTHORED_PAGE_KEYS` has exactly five members, and a direct call storing `origin='compiled'` against
   each of the five raises. Demonstrate one of the five raising, with the traceback line (Review Note 2).
4. On a fresh tenant, `GET /api/wiki/pages` returns **exactly 14 rows** — five `scope='product'`
   `authored` pages plus nine `scope='agent:<key>'` skill rows — and **zero** `learned:` pages and
   **zero** `origin='compiled'` rows. Paste the counts.
5. The nine agent keys in `wiki_pages` match `ls claude_plugin/skills/` exactly; show both lists.
6. Each of the nine seeded `body_md` values is byte-identical to its `SKILL.md`. Show a diff producing
   no output for at least three, and the comparison method for all nine.
7. `grep -rn "create_approval\|approvals" agent_monitoring/api/<the new route module>` returns
   **nothing** (VD10).
8. `PUT` on a `learned:<kind>` or an `agent:<key>` page returns a 4xx — paste the status.
9. `uv sync --extra dev --extra monitoring && uv run pytest` — report the real count against the
   baseline recorded in Before-you-start.
