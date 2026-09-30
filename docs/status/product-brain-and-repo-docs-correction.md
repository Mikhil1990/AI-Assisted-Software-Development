# Product brain and repo docs correction

Dated ledger. Started 2026-09-30 from a process review of the hosted pre-build flow (request
submitted → spec signed → build), using the test run of request `422e003c` ("Add SMS collector to
Android app", personalAgent). Evidence: a read-only production snapshot, the code, and the
personalAgent git history. No decision is recorded here — decisions go to `docs/decisions/`.

## 2026-09-30 — issues found, most critical first

### A. Product brain and repo docs — the root cause

1. **Everything product setup generates is written from the customer's docs, never from the
   code.** The brain sections (01, 03, 12), the repo profile and the parts are drafted from the
   mirrored repo docs plus the interview answers. The code map is built during setup, but only
   its HTTP endpoints are kept (as seams); nothing describes what the code actually does.
2. **The customer's docs describe the plan, not the code — and setup copies that in.** The
   roadmap, product brief and seed doc claim "one EventSink all collectors emit into", "dropped
   like any other excluded source" (the list holds app package names only), and "backend needs no
   change" (the build had to add `sms` to the backend's allowed sources).
3. **The product brain turns those claims into ratified truth.** The section 12 glossary's
   "EventSink — the single interface… pause, exclusions and persistence in one place" came
   straight from the docs and was ratified with no check against the code. Every later step
   trusted it.
4. **The repo docs lack code facts by design.** The repo profile is drafted from docs only, has
   build and test as "not known", and ADR 0096 keeps folder layout and "what the code does" out
   of it. There is no per-repo document of what the code is.
5. **Parts have no real descriptions.** Section 05 is folder names with boilerplate ("Realizes the
   docs part at `docs`…"). This is why keyword matching pulled agentWhatsAppInterface into the
   request.
6. **The docs-vs-code audit exists but never runs.** The whole-repo audit (ADR 0171, built
   2026-09-19) checks brain claims against the code, but is manual only and has never run for
   this org.
7. **The copy of the repo docs goes stale.** The mirror was last refreshed 2026-09-15, so the
   2026-09-25 run missed the 2026-09-19 doc changes. Refresh on push (`reindex-push`) has never
   run in production because the webhook receiver is not deployed. The stale copy did not cause
   items 2–3: the wrong claims were in the older version too.

### B. The request flow — why it was not caught

8. **The spec does not wait for the intake answers.** The spec was drafted at 22:15:46 and signed
   at 22:16:59; the first intake answer came at 22:18:07. None of the answers reached the spec.
9. **The feature brief is not used as context for the spec.** The brief drafted at intake
   (meaning, touches, decisions needed) is read only by the test-plan draft. The design job
   (`level-2`) is given just the hand-off packet id and the repo — not the brief, not the
   intake answers, not the request's learnings. It plans from the hand-off's feature
   description and part list. The brief even said only personalAgent is touched; the spec
   never saw that. Session digests are not used either: planning looks for them in the
   clone's `session-digests/` folder, but hosted digests are stored in the database.
10. **Design gets nothing from the code either.** Level 2 clones the repo and builds the code map,
   but Product Understanding only follows changed files, and at planning time there are none.
11. **Signing ignores the spec's own open decisions.** The spec was signed while its two decision
    items (banking/payment sender IDs; whether Play distribution allows the SMS permission) were
    open. Neither was ever sent to its owner as a question.
12. **Level 1 ignores the brief's own repo list.** The brief said only personalAgent is touched;
    level 1 matched by keyword and cut a hand-off for both repos.
13. **"Trust your recommendation" means nothing.** Questions carry no options, so there is no
    recommendation to pick. The answer is stored as free text and not recorded as delegation.
14. **The acceptance-criteria field is empty.** `acceptance_criteria: []`; the criteria exist only
    in the spec's prose, so the test plan and the PR review have no list to check against.
15. **Named risks get no criterion or test.** The spec names the closed-app exactly-once risk and
    the revoked-permission risk, then drops both.
16. **Design likely never sees the repo profile.** The planner looks for
    `.sdlc-agent/AGENTS.md` inside the clone; it is not committed, and the clone step does not
    write it. Not fully confirmed.

### C. Smaller, or partly how the test was run

17. **Close lets missing sign-offs through.** The QA question and test coverage were killed as
    "not required"; the request closed with no test plan and section 01 still waiting for review.
18. **Personas drifted.** Product manager and architect were proposed but dropped, business
    stakeholder was added without being proposed, and one person stood in for every role.

## 2026-09-30 — Section A scoped: three units, five ADRs (discovery session, docs lane, stream `agent-context`)

No code, no specs. Request [05](../constitution/requests/05-product-brain-and-repo-docs-from-code/request.md)
opened with the owner's done scenario and 17 verbatim statements.

**Phases** (unit catalog, in Mode A order):

1. **U41 — Repo docs from the code.** Closes A1 (input half), A4, A5. ADRs
   [0231](../decisions/0231-repo-docs-are-a-hosted-per-repo-document-set-about-the-code-separate-from-the-product-brain.md)
   (a hosted per-repo document set, separate from the brain; the repo profile becomes one file of it; ADRs
   only from real decisions), [0232](../decisions/0232-repo-docs-are-a-named-exception-to-adr-0015-described-to-customers-as-a-read-only-mirror.md)
   (named exception to ADR 0015, answers 0135 §4), [0233](../decisions/0233-repo-docs-are-written-by-ai-and-verified-by-code-through-a-link-index-and-part-descriptions-come-from-them.md)
   (AI writes, code verifies through a link index; part descriptions from it; the click re-reads stale
   repos — amends 0141 §3).
2. **U42 — The brain checked against the code before sign-off.** Closes A1 (brain half), A2, A3, A6.
   ADR [0234](../decisions/0234-a-brain-claim-about-the-code-is-checked-against-the-repo-docs-before-sign-off-and-signed-sections-are-re-checked-once.md)
   (flags, not blocks; one-time re-check of signed sections; supersedes 0171 §9 in part).
3. **U43 — A shipped feature updates only what it changed.** Added by the owner this session.
   ADR [0235](../decisions/0235-a-shipped-feature-updates-only-what-it-changed-in-the-repo-docs-and-the-product-brain.md)
   (widens ADR 0154 §2's close pass; built as one with D19).

**A7 is out of scope** (owner, statements #20–#21): U43's update after each shipped request plus the manual Re-read is enough; refresh on every push (unit R1) is not needed for this request.

**Section B boundary (owner confirmed):** which later steps read the repo docs (brief, questions,
design) and how Claude Code receives them is Section B's decision; level 1 improves in U41 only through
the code-derived part descriptions.

**Still open:** the repo docs' structure and contents — U41's first Mode A session (ADR 0231 §6); the
AI pass's caps and workload class (U41 spec); where U42's per-claim marks are stored (U42 spec).

## 2026-09-30 — U42 specified: phase-b/85, ADR 0236 (Mode A, docs lane, stream `agent-context`)

No code. Closes the last "still open" item above (where U42's marks live).

**Two evidence gaps closed** ([evidence.md](../constitution/requests/05-product-brain-and-repo-docs-from-code/evidence.md) § U42 Mode A):

- The audit's extraction prompt emits only claims with a literal target. On §12 it would mark EventSink
  found and never extract the false half.
- personalAgent's repo docs at `5b9fd8a` state, with verified links, that pause is checked in each
  collector and exclusions in the mapper.

**Findings A2/A3 restated:** at HEAD, EventSink exists and both collectors emit into it; only "pause,
exclusions and persistence live in one place" is untrue.

**Decisions** — statements #30–#37 confirmed at read-back: [ADR 0236](../decisions/0236-a-brain-claim-is-checked-by-code-for-names-and-by-ai-citing-repo-docs-lines-for-where-and-how-flagged-signatures-return-on-the-next-understanding-run.md)
amends ADR 0234 §1–§3. The implementation shape is in spec [phase-b/85](../constitution/specs/phase-b/85-the-brain-checked-against-the-code/spec-plan.md) VD1–VD15.

- The acceptance case is the "one place" half.
- Code checks names; AI judges where/how claims only by citing repo-docs lines.
- There is no ship-time job: the next Re-run understanding returns signatures made before their flags.
- Keep-as-a-plan or remove is applied by code, then the new version is signed.

**Schedule:** three sessions (A: `tasks/01`→`02`, migration `0069`; B: `03`→`04`; C: `05`); one
owner-approved test. The unit-catalog U42 done-condition is reworded to the "one place" claim.

**Not verified:**

- The live §12 text in production (`agent-cli proddb` not run).
- How many signed sections the first Re-run will return.
- Class B's quality on citation judgement (measured in session A).

**Next:** Mode B, spec phase-b/85, session A.
