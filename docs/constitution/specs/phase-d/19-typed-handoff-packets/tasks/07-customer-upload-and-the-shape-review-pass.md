# Task 07 — customer upload, and the bounded class-C shape-review pass

**Spec:** [../spec-plan.md](../spec-plan.md) · **Unit:** D10 · **Governing ADR:** [0099](../../../../../decisions/0099-the-typed-packet-is-the-unit-of-agent-to-agent-exchange-provenance-is-first-class.md) §5 · **Migration:** none

## ⚠️ Before you start

- **Session B3 (`tasks/05`+`06`) must be done first**, with its criteria verified.
- Read ADR 0099 §5, and the spec's **Review Note 10** — the shortcut this task must not take.
- Read [ADR 0083](../../../../../decisions/0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md)
  and the code that implements it. **That is the shape to follow**: a bounded hosted pass, not a new
  agent, with a fixed input budget and a structured verdict.
- Read [ADR 0069](../../../../../decisions/0069-agent-llm-routing-is-per-workload-class-fireworks-serves-everything-but-code-generation.md)
  class **C** — structured output on a fail-closed path, temperature 0.0–0.2, grammar mode. This pass is
  class C because a caller parses and branches on its verdict.
- Record `uv run pytest` before your first edit.

## Steps

1. **The upload route.** `POST /api/packets/upload` taking a type, a subject and a document body,
   creating a packet with `producer='customer_upload'`, `produced_by=<user id>`, `status='draft'`.
   Bound the accepted size and reject anything larger with a `413` and a clear message.
2. **The shape-review pass** runs on upload: it receives the uploaded document and the type's **declared
   shape** from `tasks/02`, and returns exactly one of `usable` / `thin` / `missing_fields`, plus the
   list of fields that are missing or thin. Store the verdict on the packet's payload under a reserved
   key — it is review metadata, not document content.
3. **Bounded by construction.** A fixed maximum input, one call, no tool use, no repository access, no
   network reach beyond the model. It is a hosted pass and never runs in a customer's execution runtime.
4. **It informs; it never signs.** A `usable` verdict leaves the packet `draft`. Only
   `POST /api/packets/{id}/sign`, called by a human, moves it to `signed`. There is no auto-sign branch
   and no configuration that creates one.
5. **The verdict feeds yellow.** `thin` and `missing_fields` are two of the three conditions
   `compute_yellow` (`tasks/04`) already reads — this task makes that condition reachable and the test
   that was previously unreachable now runs.
6. **Failure is safe.** If the pass errors or times out, the packet is stored with **no** verdict and the
   feature reads yellow for "unreviewed upload". Storing the document must never depend on the review
   succeeding.
7. **SPA.** The upload control on the dossier's required-packets view, showing the verdict and its field
   list, and the human sign action next to it — visibly a separate action from the verdict.
8. **Docs.** `map/06-public-surfaces.md` gains the upload route; `docs/help/onboarding.md`'s
   declined-step section (from `tasks/03`) gains the upload half; `docs/status/connectors.md` is **not**
   the right home for this and must not be edited.

## Evaluation Criteria

- Uploading a document that satisfies a type's declared shape returns a packet with `producer` =
  `customer_upload` and a `usable` verdict, and that packet's `status` is **`draft`**. Assert the status
  explicitly — this is Review Note 10.
- No code path signs a packet from the review: `grep` every caller of `sign_packet` and show the only
  one is the human route. A test asserts a `usable` upload never reaches `signed` without a sign call.
- Uploading a document missing two declared required fields returns `missing_fields` naming exactly
  those two. Show the verdict object.
- A `thin` or `missing_fields` verdict makes `compute_yellow` return yellow with a reason naming that
  packet; a subsequent `usable` re-upload plus a human signature makes the same call return not-yellow.
- With the model call stubbed to raise, the upload still stores the document, the packet has no verdict,
  and the feature reads yellow for "unreviewed upload". Show all three.
- The pass's config resolves to workload class C — assert the temperature and the model key against
  ADR 0069's class-C row, and assert **no new agent key** was added outside that class.
- An upload above the size bound returns `413` and stores nothing.
- `uv run pytest` at or above the recorded baseline.

## Out of scope

Any admission check — unit **D11**. Decision verbs, recycle, RICE — unit **D12**. A `security`,
go-live/ORR or marketing/CS packet type. Any pass that runs in the customer's execution runtime.

## Close the loop

Session **B4** is this task alone — one dated entry in
`docs/status/phase-d-implementation-log.md`, stream `agent-context` named in it, with Steps, criteria and
real signals, pytest before/after, files touched, `map/06` and `docs/help/onboarding.md` reconciled.
**This is the last task of unit D10** — flip the spec-plan's `**Status:**` line to `built` with the date
and the verified pytest count, and state plainly any criterion across the seven task files that could not
be verified and why.
