# Statements — request 08

Every statement the owner makes about this request, prompted or not, in their exact words, the
same session. Capture is not filtering: the owner strikes noise at read-back. **No other table may
live in this file**: the gate reads every row that starts with a number.

**Row format (parsed by `scripts/hooks/request_gate.py`):**

- `#`: a sequential integer. Never renumber rows.
- `verbatim`, in one of three forms:
  - exact words: `"<exact words>"`
  - a picked option: `"<label>" — pick to "<question>"; option text: "<option text>"`
  - rebuilt from memory or a paraphrase: `reconstructed — confirm: <words> (<path:line>)`
- `outcome`: `landed <file#section>` · `deferred <why>` · `rejected <why>` · `struck` (the owner
  called it noise) · empty until dispositioned.
- `read-back`: `✓ YYYY-MM-DD` once the owner has confirmed the row. Empty until then.

A spec under this request may not be `decisions-closed` or `built` while any row lacks an outcome
or a ✓.

## Read-back message (one per request, before any spec flips)

For each row: the verbatim text, where it landed (`file#section`), and the sentence as recorded
there. The owner confirms or corrects every row in one reply.

| # | date | verbatim | outcome | read-back |
|---|---|---|---|---|
| 1 | 2026-10-01 | "Refer to CLAUDE.md. Decider session, Mode A (decision only, no code, no specs, no ADR prose), stream `agent-context`, for request 08 (B3: the spec carries a checkable list — findings #14 and #15). Follow docs/constitution/requests/decider.md exactly." — followed by the session rules (handover of B2/B1 by name without touching B2's files; read request 08's three files only; "If the decision depends on them, ask for the proddb check rather than assuming"; four decisions to close — criteria source vs the direct-submit path, named risk → criterion / case / both, what "checkable" means and who sees a gap, refuse / warn / pass labelled with §12 still needing a non-empty list; guardrail ADRs 0208, 0217, 0221, 0114, 0212, 0230, 0202, 0152, 0238, 0239, 0209; other workflows must not change behaviour; prefer existing fields over a new packet key; no tests, no commit; reply under 10 lines) | landed evidence.md#need-more-evidence (NME-1…6) — no contract yet: request.md is missing (owner to state the scenario via the opener) and the proddb UNKNOWNs decide C1, C2, C4 (read back by #3) | ✓ 2026-10-01 |
| 2 | 2026-10-01 | "see demo tests not happening check evidence from databse using prod db file others not required for you to execute these please complete need more evidence first" | landed evidence.md#need-more-evidence — NME-1…6 answered from the read-only proddb snapshot; demo and tests not run (handover: B1 A13/N8 already accepted by owner, B2's stay with request 07) (read back by #3) | ✓ 2026-10-01 |
| 3 | 2026-10-01 | "tick all for done scenario check b3 @docs/status/product-brain-and-repo-docs-correction.md point 14 and 15 for requests" | landed statements.md read-back ✓ on #1–#2; request.md#objective (B3, findings #14/#15); Scenario / Shown on / Walk proposed by the decider from B3 (contract.md#scenario), awaiting your tick (read back by #6) | ✓ 2026-10-01 |
| 4 | 2026-10-01 | "earlier evidence move it to right place then" | landed evidence.md — the NME-1…6 answers moved into KNOWN (tagged by NME number); SCENARIO TODAY filled against the proposed scenario; UNKNOWN emptied with pointers; CONFLICTING marked resolved; NME items now point to KNOWN (read back by #6) | ✓ 2026-10-01 |
| 5 | 2026-10-01 | "we ran earlier also evidence session see where it went" | landed the earlier evidence session's output is the evidence worker's sections of this request's evidence.md (Gathered 2026-10-01, claude-sonnet-5-5). It wrote no ledger entry (`docs/status/agent-context.md` has none for request 08), and nothing else was found (read back by #6) | ✓ 2026-10-01 |
| 6 | 2026-10-01 | "tick each create prompt to write specs but i though we already wrote specs i am confused" | landed statements.md read-back ✓ on #3–#5; contract.md#scenario and request.md Scenario / Shown on / Walk ticked; answer: specs so far are request 06 (phase-b/87) and 07 (phase-b/88), request 08 has a contract only; writer prompt given in chat (read back by #9) | ✓ 2026-10-01 |
| 7 | 2026-10-01 | "Refer to CLAUDE.md. Writer session, docs lane, stream agent-context, for request 08 (B3: the spec carries a checkable list — findings #14/#15). Follow docs/constitution/requests/writer.md exactly. Read request 08's request.md, statements.md, evidence.md and contract.md; expand the contract, never re-decide it. Write: one ADR (next free number) for C2 only, amending ADR 0208 §2's risk-entry shape ({risk, why, source} gains criterion); one spec under docs/constitution/specs/phase-b/ (next free number) with a **Request:** [08-spec-carries-checkable-list] line, Verified Decisions for C1, C3, C4, C5, C7, and two task files in two sessions (session A: Analysis prompt, risk parser, Claude Code direct submit; session B: the §11 risks card and the test-coverage card), no migration; a new unit in docs/roadmap/unit-catalog.md; and C6's dated correction line in docs/status/product-brain-and-repo-docs-correction.md. Every contract acceptance row (A1–A8, N1–N5) must map to an Evaluation Criterion; give the coverage table. Link the spec in request.md's Steps. Do not touch request 07's files, spec phase-b/88 or ADR 0239. No code, no tests (K7), no commit. Reply in under 10 lines; next step: "build spec <NN> session A"." | landed docs/decisions/0240-…md (C2); specs/phase-b/89-the-spec-carries-a-checkable-list/spec-plan.md (VD1–VD10, Contract coverage 13 rows) + tasks/01, tasks/02; request.md#steps-specs-under-this-request; roadmap/unit-catalog.md (U46); status/product-brain-and-repo-docs-correction.md 2026-10-01 entry (C6) (read back by #9) | ✓ 2026-10-01 |
| 8 | 2026-10-01 | "dont run any tests" | landed no tests run in this writer session; specs/phase-b/89 Start here keeps the owner's full `uv run pytest` once at the end (read back by #9) | ✓ 2026-10-01 |
| 9 | 2026-10-01 | "yes for all go ahead" | landed statements.md — read-back ✓ on #6–#8, and the ✓/outcome cells of #1–#5 and #8 put in the gate's format (content unchanged) | ✓ 2026-10-01 |
| 10 | 2026-10-01 | "Refer to CLAUDE.md. Mode B implementation session, stream agent-context, for unit U46 — spec phase-b/89 (request 08), session A: tasks/01 only." — followed by the session's file limits and verification brief | landed specs/phase-b/89 `tasks/01` built (phase-b log 2026-10-01 entry, "phase-b/89 … session A") | ✓ 2026-10-01 |
| 11 | 2026-10-01 | "dont run any tests if any speficic test you need to verify run only that and try to finish everything ven if verification is not possible" | landed no test run in session A; criteria 3–4 checked against captured bodies, not a live `serve` — named in the same log entry; the full `uv run pytest` stays with the owner at the end | ✓ 2026-10-01 |
| 12 | 2026-10-01 | "forget tests do all ticks and lets move on" | landed statements.md ✓ on #10–#12; tests dropped for session A, its unverified items stay named in the log | ✓ 2026-10-01 |
| 13 | 2026-10-01 | "Skill asks + loose parse (Recommended)" — the skill asks for both `## Acceptance Criteria` and `## Risks` (each risk names its criterion); the parser accepts any case and numbered bullets, and keeps risks — pick to "Claude Code direct submit keeps acceptance criteria only on an exact heading and drops risks. What should happen?" | landed spec phase-b/89 VD11; feature-planning SKILL.md Step 3, plugin 0.6.17 | ✓ 2026-10-01 |
