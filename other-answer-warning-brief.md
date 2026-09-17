# Implementation brief — "Other" answers on interview questions: save + warn when no interface exists

**Audience:** a coding tool session (Code lane, local VS Code extension) implementing this
end-to-end. Everything here is verified against the tree as of 2026-09-17.
**Governing decisions:** [ADR 0148](docs/decisions/0148-every-asked-enum-field-offers-other-and-free-text-matching-is-whole-word.md)
(amends [ADR 0147](docs/decisions/0147-deployment-model-is-derived-from-a-local-connect-flow-never-asked.md) §4),
spec [phase-b/41](docs/constitution/specs/phase-b/41-repos-in-settings-ai-led-understanding-on-product/spec-plan.md).

## 1. The requirement, in one sentence

When an admin answers an AI-led interview question with **"Other" + free text**:

1. **The answer always saves** — no 422, no dead end, for every choice question the
   interview can ask (DONE and verified — see §3; do not rebuild).
2. **The platform warns at answer time what the answer won't do** — for fields whose
   value code selects a connector/interface that does not exist for what was typed:
   ⚠️ *"we don't have a connector for that yet"*; for captured-but-unwired fields:
   ℹ️ *"nothing reads this answer yet"* (DRAFTED in the tree but **unverified** — see §4;
   verify, fix, and finish).

## 2. Why (context the implementer needs)

The interview's enum-backed questions exist exactly where the answer **plugs into an
interface** — code dispatches on the stored code (`query_observability`'s frozen
azure/aws/gcp/supabase dispatch; the cloud-binding flows). A free string cannot drive a
dispatch, so the value at rest must be a code ("labels at the surface, codes at rest" —
ADR 0147 §3). ADR 0147 §4 claimed every asked enum field had an `"other"` member so typed
text always had somewhere to land; that was false for three fields, fixed by ADR 0148.

Verified runtime-reader audit (2026-09-17):

| Field | Selects | Reader today |
|---|---|---|
| `cloud_provider` | cloud connector family | **wired** — `cloud_query.py`, `git_credentials.py`, `infra_audit.py`, `sre_digest.py` |
| `observability_provider` | observability adapter | **wired** — `agent_core/integrations/observability/base.py::query_observability` (frozen dispatch) |
| `ticketing_system` | ticketing interface (intent) | **no runtime reader** — `consumed_by` names intent, not wiring |
| `notification_channel` | delivery interface (intent) | **no runtime reader** — `agent_monitoring/notifications.py` never reads it |
| `deployment_model` | runtime routing | **never asked** — `asked: false`, derived at connect (ADR 0147 §2) |

Hence two warning messages, not one: a missing connector ("not available *yet*") is a
different fact from "not wired at all."

## 3. Part 1 — already implemented and verified (do NOT redo)

Shipped and covered by tests (`uv run pytest` — 675 passed / 12 skipped / 1 known
pre-existing failure `test_org_runtime_config.py::test_get_defaults_when_unconfigured`,
unchanged from the 668-passed baseline):

- `agent_core/ontology/product_ontology.v3.json` — `"other"` added to
  `observability_provider`, `ticketing_system`, `notification_channel`; `aliases` map
  added (`"cloud logging"` → `gcp_error_reporting`, `"ado"` → `azure_dev_ops`, …).
- `agent_core/ontology/loader.py` — `Field.aliases` (validated: keys ⊆ `enum_values`).
- `agent_monitoring/api/_helpers.py::_normalize_enum_free_text` — **whole-word**
  matching over `enum_values` + `option_labels` + `aliases`; terms <2 chars never match
  (the old raw-substring match let `deployment_model`'s code `"a"` absorb any sentence
  containing the letter "a" — silently storing a wrong value); `"other"` fallback;
  friendly `ValueError` preserved for the `asked: false` fields.
- Guard test `tests/agent_core/test_product_ontology.py::test_every_asked_enum_field_in_v3_offers_other`
  (fails if any asked enum field in v3 lacks `"other"`; `produced_by` item field exempt)
  + `tests/agent_monitoring/test_enum_free_text_normalization.py` (5 behavior tests).
- Interview prompt: `system.md` → `prompt_version: 3` (model must never list the literal
  `"other"` member itself); skills `observability/ticketing/team-tools.md` → version 2,
  lists re-synced.
- Docs: ADR 0148 (new), ADR 0147 header "Amended by" note, `map/04-data-contracts.md`
  § product profiles, ledger entry in `docs/status/frontend-ux.md`.

## 4. Part 2 — the warning: drafted in the tree, UNVERIFIED — verify, fix, finish

These edits already exist in the working tree. **A pytest run was aborted mid-verification
and `tsc`/`vitest` never ran.** Read each, verify it compiles and behaves, fix what's
broken, and complete anything missing. Do not assume it works.

### 4.1 Backend — `agent_monitoring/api/_helpers.py`

- New constant + helper:
  - `_CONNECTOR_BACKED_ENUM_FIELDS = frozenset({"observability_provider", "cloud_provider"})`
  - `_other_answer_warning(field_key)` → connector-backed fields get
    `"Saved — we don't have a connector for that yet, so incident enrichment and cloud reads won't use it until one is built."`;
    everything else gets `"Saved — noted as info; nothing reads this answer yet."`
- `ingest_profile_answer` — after `db.upsert_profile_answer`, when
  `field.enum_values and value == "other" and not unknown`, returns
  `{**row, "warning": _other_answer_warning(field.key)}` (additive key; `value` there is
  the post-normalization value).
- `answer_product_question` — captures `ingested.get("warning")` from the fact-write
  path and merges it into the resolved question row:
  `resolved = {**resolved, "warning": warning}` when set. The POST
  `/api/products/{id}/questions/{qid}/answer` response therefore carries `warning`
  only on an "other"-landed enum answer; every other response is byte-identical.

### 4.2 Frontend — `agent_monitoring/frontend/src`

- `src/api.ts::answerProductQuestion` — return type is now
  `Promise<ProductQuestion & { warning?: string }>` (doc comment cites ADR 0148).
- `src/pages/Product.tsx`:
  - `handleAnswerQuestion` → `Promise<string | null>`: captures `res.warning ?? null`
    (still `await reloadJourney(productId)` first — the question leaves the queue either
    way; the warning must survive the refresh).
  - `ProductUnderstandingCard`'s `onAnswer` prop type → `Promise<string | null>`.
  - `QuestionCard` — new `warning` state; `send()` clears it, stores what `onAnswer`
    resolved with; renders it as
    `<p className="hint" role="status" style={{ color: "#8a6d00", margin: "4px 0 0" }}>`
    between the error block and the settings-row. No new CSS class.

### 4.3 Verification checklist (real signals only — no self-report)

```bash
# backend — expect: all pass except the one KNOWN pre-existing failure
#   test_org_runtime_config.py::test_get_defaults_when_unconfigured (documented in
#   docs/status/frontend-ux.md as pre-existing/unrelated; 675 passed at last full run)
uv sync --extra dev --extra monitoring && uv run pytest

# frontend
cd agent_monitoring/frontend && npx tsc --noEmit && npx vitest run
```

Manual smoke (optional, needs the app running): answer `observability_provider` with
Other → "Cloud Logging" → expect ⚠️ connector message; answer `ticketing_system` with
Other → free text → expect ℹ️ info message; answer any question normally → no warning.
Note: "Cloud Logging" also verifies the alias normalization (`gcp_error_reporting`, no
warning fires).

### 4.4 If the drafted edits are broken or incomplete

Fix within the design: the two-message split keyed on `_CONNECTOR_BACKED_ENUM_FIELDS`;
warning only on `value == "other"` for enum fields; additive response keys only (never a
breaking change to the `ProductQuestion` row shape). If a drafted edit contradicts
something in the tree (e.g. another change landed meanwhile), prefer the tree and
re-read ADR 0148 before deciding.

## 5. Close-the-loop duties (repo law — CLAUDE.md §9)

1. One dated entry appended (never rewrite) in `docs/status/frontend-ux.md` — follow the
   2026-09-17 ADR 0148 entry's shape: what shipped, evaluation criteria + real signals,
   test counts before/after, files touched, what remains unverified.
2. Record the warning decision: amend ADR 0148's header with a dated "**Amended by** this
   session" note (decision mechanism unchanged, warning added) or the ledger entry may
   carry it — do not write a new ADR for an implementation detail of 0148.
3. `map/05-surface-map.md` § Product — only if the rendered warning changes QuestionCard's
   documented anatomy (it adds one status line; update the line-394 area if the hook names it).
4. No new tests unless asked (K7 — the existing suites are the signal). No commit/push
   unless asked (K8). All work on `main` (N18).
