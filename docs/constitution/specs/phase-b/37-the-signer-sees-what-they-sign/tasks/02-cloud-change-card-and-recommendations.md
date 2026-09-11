# Task 02 — The `cloud_change` card, and recommendations on every card

**Spec:** [The signer sees what they sign](../spec-plan.md) · unit **S7** · session **2 of 3** (alone)
**Migration:** none. No new route, no backend change (VD1). The proposal and the recommendations are
already stored and already readable.

## ⚠️ Before you start

- **`tasks/01` is built** — `src/components/Markdown.tsx` and `src/components/UnifiedDiff.tsx` exist
  and its Evaluation Criteria were verified. If not, stop.
- **What the SRE / Ops approver sees today is a title and a PR link** — verified 2026-09-11.
  `POST /api/cloud-proposals` (`agent_monitoring/api/_app.py` ~2157) stores
  `patch_data = {summary, proposal, pr_url, assignee_is_substitute}`, where `proposal` is
  `ChangeProposal.to_dict()` (`agent_core/cloud_ops/proposal.py:51-160`: `summary`, `rationale`,
  `risk`, `risk_level`, `commands[{cloud, argv, purpose}]`, `expected_check[{argv, expect}]`,
  `iac_patch`, `rollback`, `kind`). `agent-cli infra-verify` later merges its result in as
  `patch_data.verification` (`_app.py` ~2216–2232) — **read what `post_cloud_verification` sends
  before rendering it**; do not guess its keys. `Approvals.tsx` has **no** branch for the type and
  `copy.ts` has **no** title for it.
- **This card renders what is stored — nothing more** (VD5). No per-resource add/change/destroy view,
  no before→after, no dependency graph: `ChangeProposal` has none of that data, and producing it is
  unit **R18** (an agent and inventory change). A task that starts inferring resources from `argv`
  has built R18 badly inside S7.
- **The platform never runs a command** ([ADR 0057](../../../../../decisions/0057-cloud-operations-is-a-read-and-propose-track-the-org-iam-is-the-write-gate.md)).
  Commands render as copyable text for a human to run in their own terminal — the existing
  `src/components/ConnectCloud/CopyBlock.tsx` is that control; reuse it, do not write a second one.
- **Recommendations: surface what exists, add nothing** (VD6). `GET` and `POST
  /api/approvals/{id}/recommendations` exist (`_app.py` ~3762/3773; `409` once resolved, ADR 0062).
  The SPA has `addRecommendation` but no GET wrapper, and renders recommendations only inside
  `Dossier.tsx::RecommendationsBlock` (lines 162–226) from the dossier detail's map. **No threading,
  no replies, no edit or delete, no post-resolution comments.** The `planning_question` thread is not
  a precedent for this (ADR 0113 §6).
- **Read before writing:** ADR 0113 §1/§2/§6; the spec's **VD1, VD5, VD6, VD10** and **Review Notes
  1, 2, 5, 6, 7**; `src/members.ts` (the shape of the last component lifted out of `Dossier.tsx`);
  `src/copy.ts` (`APPROVAL_TITLE`, `DECISION`).

## Steps

1. **Record the baselines** (`uv run pytest`, `npx vitest run`, `npx tsc --noEmit`,
   `npm run build`, `npm run test:visual`) and compare them with the counts `tasks/01`'s log entry
   recorded. Say so if they differ.
2. **Copy and types.** `APPROVAL_TITLE.cloud_change` plus a `CLOUD_CHANGE` block in `copy.ts`
   (headings, the "we never run these — you run them in your own terminal" line, verification labels,
   the approve label and reason hint). A `CloudChangePayload` type in `types.ts` mirroring the stored
   shape above.
3. **The `isCloudChange` branch in `Approvals.tsx`**, in this order: the summary as the lead; the
   risk level as a `Chip` beside the risk text; the rationale through `<Markdown>`; each command in a
   `CopyBlock` with its purpose; the read-only checks the platform will run afterwards (`argv` →
   `expect`); `iac_patch` through `<UnifiedDiff>` when present; the rollback through `<Markdown>`;
   the recorded `verification`, if any, as passed/failed with its detail; the existing
   substitute-assignee wording when `assignee_is_substitute`; and the raw `proposal` JSON behind a
   `Disclosure` with `open={false}`.
4. **Do not change which verbs `DecisionActions` shows** for `cloud_change`. Read
   `resolve_approval_decision` and find out what `recycle` does on a `cloud_change` row (its
   `patch_data` carries no `packet_id`). If it can only fail, **record that in the log as a finding**
   and leave the verb set alone — a verb-visibility change is not this spec.
5. **Lift `RecommendationsBlock`** into `src/components/RecommendationsBlock.tsx`, and add
   `fetchRecommendations(approvalId)` to `api.ts` for the existing GET route. Props: the approval, an
   **optional** `recommendations` list, `membersById`, `onAction`. Given the list, it renders it;
   without one, it fetches its own. Pending: list plus the add form; resolved: list only, no form. A
   failed post (a `409` after someone resolved it) shows in the component's error banner. Its inline
   `style={{}}` become classes on the A6 scale.
6. **Render it on every Inbox card**, after the artifact and before `DecisionActions`, for every
   gate type. `Dossier.tsx` imports the lifted component and keeps passing its dossier-detail map, so
   the Dossier page adds **no** per-gate request.
7. **Story fixtures:** a `cloud_change` card with two commands, an `iac_patch` and a `verification`;
   stub the recommendations GET in the story so at least one pending and one resolved card show a
   recommendation. Inspect the visual diff, then re-baseline.
8. **Close the loop:** `map/05` § Web UI — a `cloud_change` card slab, and the recommendations slab
   now saying Inbox **and** Dossier; `hitl-decision-model.md` row 11 — the card half moves from ⬜ to
   ✅ with a dated note; every section the `docs_sync` hook names; **one** entry in
   `docs/status/phase-b-implementation-log.md` (stream `frontend-ux`), including step 4's finding.

## Evaluation Criteria

1. **The card shows the proposal.** Paste the rendered `cloud_change` story card's text: the summary,
   the risk level, **exactly** as many `CopyBlock`s as the fixture has commands, every check, the
   `iac_patch` as a two-sided diff (added and removed lines distinguished), the rollback, and the
   verification result. The raw-JSON `<details>` has **no** `open` attribute.
2. **It has a name.** `grep -n "cloud_change" src/copy.ts` shows the `APPROVAL_TITLE` entry, and the
   card's title is not `APPROVAL_TITLE_DEFAULT`.
3. **Nothing executes.** No `fetch`/`request` call anywhere in the branch sends a command's `argv`;
   paste the branch. `git diff --stat -- agent_monitoring/api agent_monitoring/db.py agent_monitoring/db_sqlite.py agent_monitoring/db_postgres.py agent_core`
   ⇒ empty.
4. **One `RecommendationsBlock`.** `grep -rn "function RecommendationsBlock" src` ⇒ **exactly one**
   hit, in `src/components/`. `Dossier.tsx` imports it.
5. **Every Inbox card has it, and it behaves.** Paste the story: a pending card shows its
   recommendation **and** the add form; a resolved card shows its recommendation and **no** form.
   Paste the stubbed `409` rendering as an error, not a crash.
6. **The Dossier page makes no new requests.** Paste the `Dossier.tsx` call site showing the
   `recommendations` prop passed from the dossier-detail map.
7. **Frontend signals.** `npx tsc --noEmit` clean; `npx vitest run` equals the baseline, no test file
   edited or added; `npm run build` exits `0`; `npm run test:visual` — the pre-re-baseline failure
   list names only cards this task changed, and passes after.
8. **`uv run pytest`** equals the baseline (no Python touched).
9. **Step 4's finding is recorded** in the log entry — what `recycle` does on a `cloud_change` row,
   by the code path that decides it.
