# tasks/02 — mark-known route, Record-incident form, log-profile drafting, reader wording, §11 echo

**Stream `agent-context`. No migration.** Touches `agent_monitoring/api/` (mark-`known` and
record-incident routes, wiki scope filter), `agent_monitoring/frontend/` (mark/record/profile
surfaces), `agent_core/agents/incident_learning.py` (known-unfixed wording), `agent_core/sre_digest.py`
(loader swap), and the §11 echo path in the baseline authored-section flow. Depends on tasks/01's
store, loader and migration.

## ⚠️ Before you start

- Read [ADR 0174](../../../../../decisions/0174-known-log-noise-is-remembered-per-product-and-only-a-new-or-returned-signal-becomes-an-incident-candidate.md)
  in full (§4, §5, §8, §9 decide this task), the spec's §Verified Decisions (VD5, VD6, VD8–VD11) and
  §Review Notes. **Closed, not choices:** org-wide mark, technical-persona + admin only (VD5);
  candidates-only Record-incident form (VD4, VD8); LLM-drafted profile requiring a person's confirm
  (VD6); known-unfixed wording distinct from past-incident wording (VD9); §11 echo opt-in only,
  §11's input digest untouched (VD5, VD12).
- Read `docs/architecture/blocks/incident-learning.md`, ADR 0125 and
  `agent_core/agents/incident_learning.py` before touching wording.
- Read the §11 derivation path (`product_import._connection_incident_files`, ADR 0136) so the echo
  provably bypasses it — the echo is an authored §11 edit, not a derivation input.
- Read phase-b/46 VD10's wiki-scope hiding in `agent_monitoring/api/` — copy that filter for
  `scope="log-profile"`.
- Confirm `git status` clean or record the diff baseline; `uv sync --extra dev --extra monitoring &&
  uv run pytest` and report the count (inherit tasks/01's recorded number). Do not add tests (K7).

## Steps

1. **Mark-`known` route.** `POST …/signals/{id}/state` (state `known`｜`fixed` + optional
   fixed_reference + the §11-echo checkbox): gated to technical persona slots (Tech Lead, SRE/Ops,
   DevOps, Infrastructure) + org admin; org-wide per product (VD5). The route writes through the
   tasks/01 store functions only. A PAT-authenticated call is rejected (ADR 0151).
2. **Record-incident form.** The dossier's "Record incident" action prefills from the digest's
   candidate list (new/returned only — a `known` signal is never offered); the POST writes
   `incident_records` through the store (`source="app"`); mirror dedupe rides the loader's
   title+date rule.
3. **Log-profile drafting.** The product's settings surface gets "Draft log profile": one bounded,
   low-effort LLM pass over the product brain + §07's stored log-capture findings + the code map's
   service names (VD6), producing watch terms (pattern + why) and parser overrides as a **draft**;
   the person confirms/edits → the `scope="log-profile"` wiki row is written with `origin="authored"`;
   dismiss → nothing is written. Explicit `max_tokens` ceiling; a truncated reply raises, never
   stores a partial draft (ADR 0122).
4. **Incident Learning wording.** A diff touching a file with a `known` (unfixed) signal renders
   "known unfixed error here (marked by X, date)"; past-incident wording unchanged (VD9). Both read
   the tasks/01 loader — no second copy of store logic.
5. **§11 echo.** Tickling the checkbox appends one authored §11 line (signal template, who marked,
   date) through the normal authored-section path — the SRE/Tech Lead signature stales because a
   person spoke. The derivation digest (ADR 0136) gains no input; nothing automatic writes §11.
6. **SRE digest swap.** `agent_core/sre_digest.py` reads incidents through the one loader (mirror +
   app rows, deduped) instead of the raw folder read.
7. **Activity/Home surfaces.** Candidates and recorded incidents appear under "what was found"
   (ADR 0163); known noise never does. Known signals are visible only in the digest and the signals
   list behind the collapsed line.

## Evaluation Criteria

Verify with the running app against a test org/product and a fixture product with recorded signals;
real HTTP and screen output, not belief.

1. **Baseline unchanged.** `uv run pytest` before and after gives identical counts (no tests added). Report both.
2. **Marking is gated.** A member without a technical persona slot → 403; a PAT call → rejected; a
   technical-slot holder and an admin → the row's state moves, org-wide (a second browser sees it).
3. **Candidates only.** The Record-incident form lists a `known` signal **never**; a new and a
   returned signal both offered; a recorded incident appears in `incident_records` with
   `source="app"`.
4. **Draft requires a person.** The drafting pass's output is stored as a draft only; nothing takes
   effect until confirm; dismiss writes **0** rows. A truncated draft reply raises and stores nothing.
5. **Profile invisible to wiki.** `GET /api/wiki` shows no `scope="log-profile"` row.
6. **Wording differs.** A diff on a file with a `known` signal shows the known-unfixed line; a diff
   on a file with a past incident shows the past-incident line; both come from the one loader.
7. **§11 echo is opt-in and human-only.** Unticked checkbox → §11's content, digest and signature
   unchanged after a mark; ticked → one authored line, signature stale; the derivation digest's
   inputs are byte-identical before/after both.
8. **No known noise in Activity.** After marking 3 signals known, Activity's "what was found" shows
   no known-signal rows.
9. **Diff scope.** `git diff --stat` shows only the files named in the header, plus the `map/` docs
   the `docs_sync` hook names.

## Close the loop

Append one dated entry to `docs/status/phase-b-implementation-log.md` (Steps 1–7 done, each criterion
with its signal, test counts, files). Update the `map/` rows the `docs_sync` hook names (`map/01`
surface rows, `map/02` edges, `map/05` § contract rows). **Flip the spec-plan Status line** to
`built` only when this task's criteria are all verified — and regenerate the status tables via the
Stop hook, never by hand.
