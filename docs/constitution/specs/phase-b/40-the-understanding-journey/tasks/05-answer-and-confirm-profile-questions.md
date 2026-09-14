# U2 · tasks/05 — Answer and confirm profile questions on Product

**Session B — second.** `tasks/04`'s criteria must be verified first.

## ⚠️ Before you start

- Read ADR 0134 §3 and the spec's VD5, VD6 and Review Note 2.
- **Closed:** answers post `produced_by: "interview"`; *Confirm* posts the suggested value as a person's
  answer and **approves nothing**; settings-writing questions are read-only for members (the server
  already refuses them — `tasks/03`). Remove phase-b/39 VD8's "answering here is not built yet" line in
  this task — it becomes untrue.
- Read `pages/Settings/ProductProfilePanel.tsx` (now on Product), `api.ts` `fetchOntology` /
  `fetchProductProfile` / `fetchProfileCompleteness`, the ontology field types in
  `product_ontology.v2.json` (`string`, enums, `record_list`, …), and the `GET …/products/{id}/profile`
  response (answers with `produced_by`).

## Steps

1. `api.ts`: `postProfileAnswer({product_profile_id, field_key, value?, unknown?})` → `POST
   /api/profile/answers` with `produced_by: "interview"`.
2. In the profile section, per category: unanswered required questions first, then `auto` suggestions,
   then optional. One input per field type present in v2; `record_list` as repeatable rows of its item
   fields. "I don't know" posts `unknown: true`.
3. An `auto` answer: "Suggested: *value*" + **Confirm** (same value) + **Change** (opens the input).
4. A field with `writes_through_to == "org_runtime_config"`: members see the value read-only with "An admin
   answers this one." A 403 from the server shows that text too, never a raw error.
5. After each save, refetch completeness and the strip's inputs (the stage may advance).
6. Remove the VD8 honesty line; keep the Inbox link for "awaiting your signature".

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | Answering a required question moves progress | local run: answer one required field → network shows 201 with `produced_by: "interview"`; completeness `answered` +1 (before/after JSON) |
| 2 | Confirm turns a suggestion into a counted answer | stub or real `auto` row → Confirm → row `produced_by: "interview"`, same value; progress +1 |
| 3 | Confirm approves nothing | network log during Confirm contains no `POST /api/approvals/*/approve`; `grep -n approveApproval pages/Product.tsx` → no output |
| 4 | Member sees settings questions read-only | member screenshot; forcing the post (devtools) → 403 rendered as the plain sentence |
| 5 | `record_list` (`repositories`) can be answered | screenshot + 201 body with a two-item list |
| 6 | Completing a category opens its sign-off, and the strip says *Sign the profile* | after the last required answer in a category: `GET /api/approvals` shows a pending `profile_ratification`; strip screenshot |
| 7 | VD8 line gone | `grep -rn "not built yet" agent_monitoring/frontend/src/pages/Product.tsx agent_monitoring/frontend/src/pages/Settings/ProductProfilePanel.tsx` → no profile-answering line |
| 8 | Build and tests | `npm run build` exit 0; `npx vitest run` count; close session B in the log |
