# Task 01 — The Repo docs tab, the repo dropdown and the address

**Spec:** [phase-b/100](../spec-plan.md) · VD1–VD6, VD10–VD12 · session A (first task) · no migration · SPA only
**Contract:** C1, C3, C4, C5, C11, C12 · acceptance A1, A2, A3

## ⚠️ Before you start

- Read the spec's **Review Notes** 4–8 now; they name the cheap passes of this task's criteria.
- Read `pages/product/RepoDocs.tsx` whole, `pages/Product.tsx:81-170` and `pages/product/Repositories.tsx:100-145`
  before editing (guardrail A2).
- This task leaves today's **flat list** as the left side of the new tab. Task 02 replaces it with the tree.
  Do not build the tree here.
- Build the local stack once, for all three tasks:
  1. `uv run python scripts/proddb.py --keep-db <scratchpad>/prod.db` (needs the owner's `az login`; if it
     prints `App Insights was NOT read` or fails to sign in, stop and tell the owner).
  2. Copy it to `<scratchpad>/c13.db`; point `serve` at the copy (never the original).
  3. Real `uvicorn` with the built SPA (`npm run build` in `agent_monitoring/frontend`), a session cookie from
     `auth.create_session_token` for one **admin** and one **member** of the org that owns personalAgent and
     agentWhatsAppInterface (`select … from org_members`), Playwright chromium.
  4. For A2, insert one extra `repo_connections` row in that org with no read (`last_reindexed_at` NULL,
     `onboarding_state` NULL), remote `https://github.com/example/never-read`.

## Steps

1. `pages/product/Overview.tsx:20`: add `"repo-docs"` to `ProductTab`.
2. `pages/Product.tsx`: add `{ key: "repo-docs", label: "Repo docs" }` to `TABS` directly after `repos`; add
   a `<TabsContent value="repo-docs">` that renders `<RepoDocsTab orgId={orgId} repos={repos} />`.
3. `pages/product/RepoDocs.tsx`: add `export function RepoDocsTab({ orgId, repos })`:
   - reads `repo` and `page` with `useSearchParams` (VD4); writes with `{ replace: true }`;
   - on mount reads `getRepoDocs` for every repo in parallel (VD6) and keeps the results by repo id;
   - renders the "Repository" `<select>` (VD3) with the suffixes, in `repos` order;
   - resolves the defaults of VD5;
   - shows the failed banner and the four empty sentences exactly as `RepoDocs` does today
     (`RepoDocs.tsx:204-219`) for the picked repo;
   - shows the "Read <time>" line of VD11 from the repo's onboarding checklist;
   - when the repo has pages, renders today's flat list (`SECTIONS`, `PageButton`) on the left, wired to
     `page` in the address instead of component state, and `PageView` on the right;
   - with no repos, shows "Connect a repository on the Repositories tab to see its repo docs."
4. `pages/product/Repositories.tsx`: turn the **Repo docs** `Button` into a `<Link>` to
   `/orgs/${orgId}/product?tab=repo-docs&repo=${r.id}` (same label, same `size="sm" variant="secondary"`
   look); delete `docsOpen`, "Hide repo docs" and the in-card `<RepoDocs …/>`; drop the now-unused import.
5. Delete the old `RepoDocs` export if nothing else mounts it (`grep -rn "RepoDocs\b" agent_monitoring/frontend/src`).
6. `npx tsc --noEmit` and `npm run build` in `agent_monitoring/frontend`.

## Evaluation Criteria

1. `npx tsc --noEmit` exits 0; `npm run build` exits 0.
2. `grep -n "docsOpen\|Hide repo docs\|<RepoDocs " agent_monitoring/frontend/src/pages/product/Repositories.tsx` prints nothing.
3. **(A1)** As the admin, on `/orgs/<org>/product?tab=repo-docs`: the tab bar shows exactly 7 tabs and
   "Repo docs" is the 4th, after "Repositories". The "Repository" select lists the 3 connections in
   newest-first order, each as `owner/name`, with personalAgent and agentWhatsAppInterface carrying no suffix.
   Choosing agentWhatsAppInterface changes the address to `?tab=repo-docs&repo=8e67a085-c10a-4612-b476-f54c471001e5`
   and shows its Overview. On the Repositories tab, clicking personalAgent's **Repo docs** lands on
   `?tab=repo-docs&repo=e5f6cc06-24e2-4c6e-8d6b-10de05d89f8d`, and no reader opens inside the card.
4. **(A2)** The `example/never-read` option reads `example/never-read — not read yet`; choosing it shows
   "Repo docs appear after this repository is read" on the right and no page list.
5. **(A3)** Clicking the "Contracts" row sets `page=contracts` in the address. A reload of
   `?tab=repo-docs&repo=e5f6cc06-24e2-4c6e-8d6b-10de05d89f8d&page=folders/backend/app` shows personalAgent
   with that page open (its title, "Written from commit `79971d7`"). The same address with the **member**
   cookie shows the same tab, select and page. Back from a page reached by three row clicks leaves the
   tab in one step (history replace).
6. Opening the Setup tab and coming back to Repo docs drops `repo` and `page` and shows the first repo's Overview.

Log each criterion with its signal (command output, Playwright assertion or screenshot path) before task 02 starts.
