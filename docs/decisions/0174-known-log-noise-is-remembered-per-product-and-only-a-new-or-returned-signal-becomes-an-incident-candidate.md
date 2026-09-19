# 0174. Known log noise is remembered per product and only a new or returned signal becomes an incident candidate

**Status:** Accepted
**Date:** 2026-09-19
**Unit:** U8 — incidents versus known noise · spec
[phase-b/48](../constitution/specs/phase-b/48-incidents-versus-known-noise/spec-plan.md) ·
stream `agent-context`
**Widens:** [temp-backlog](../architecture/workflows/temp-backlog.md) item 4 — the `incident_records`
table stays "a plain log, human-written" (decided 2026-09-19); this ADR decides what is worth logging
and showing at all. Supersedes nothing.

## Context

Many warnings and errors in logs are **already known and not corrected**. They are not incidents, but
nothing in the system remembers them: `agent-cli logdigest` (unit A12, ADR 0126) is one-shot and
stateless by construction (ADR 0068 VD1), so every run re-shows every chronic error; `_collapse`
merges repeats only inside one window and forgets between runs. If chronic noise is surfaced as an
incident it (a) shows the same thing again and again, (b) wastes attention — "people right now might
want nothing to do with it" — and (c) fills the incident memory with noise. Two failures make noise
expensive: a wrong incident cited by Incident Learning (ADR 0125) contaminates every future change on
those files, and a changed incident corpus re-drafts baseline §11 and stales a human signature
(ADR 0136). Separately, a customer product with **no telemetry integration** still produces logs —
they sit in the cloud platform's central store — and no window read exists for any provider except
App Insights (`logdigest.py`: "--provider … has no window query yet").

Everything here stays push-triggered and pull-enriched, never polled (ADR 0068); deterministic code
computes and an LLM only explains (ADR 0006); only a person decides (ADR 0035, 0151).

## Decision

**§1 — Three kinds, computed per product per run.** For each signature (§2) of each product, code
classifies exactly one of:

- **Noise / known issue** — a signature in the store whose state is `known` (§3). Shown quieted
  (§8); never offered as an incident candidate, no matter how its rate changes.
- **New signal** — a signature never recorded shown for this product before.
- **Returned signal** — a signature whose state is `fixed` that appears again. This is the one
  exception to never-seen-only: a regression is the one already-seen thing worth breaking the quiet
  rule for.

New and returned signals are **incident candidates**. Only a human pressing "Record incident" ever
creates an incident (already decided 2026-09-19); the candidate is what that form offers.

**§2 — The signature.** Deterministic normalisation, then an exact match on the signature:

> signature = (masked message template, service/logger, exception type, top stack frame)

Masking replaces numbers, GUIDs, quoted strings, file paths and timestamps with placeholders before
matching — `"payment failed for order 8841"` and `"…8842"` are one signal. Deliberately **not**
matched: ids, timestamps, paths, counts, user emails. We match the melody, not the recording. The
LLM never decides new-vs-known (ADR 0006); it may explain a signal after code has classified it.

**§3 — States, and who moves them.** `shown → known → fixed`, per product:

- **`shown`** is recorded automatically by any digest run that displays a signature — a fact
  ("this was shown at time T"), not a decision; this is what makes run 2 stop offering run 1's list.
- **`known`** ("won't fix now") and **`fixed`** (with a fix reference: PR/commit) are human-only.
- **Reopened** is not a state — it is §1's returned-signal rule firing when a `fixed` signature
  reappears; the run links it to the signature's history.
- **Dropped:** `snoozed` (with no re-surface triggers it has no job) and `acknowledged`
  (indistinguishable from `known` once nothing re-surfaces).

**No trend detection, no rate-based re-surface triggers** (owner, 2026-09-19: "unnecessary compute
waste" — verified: no trend code exists anywhere in `agent_core/`; the one spec mentioning it,
phase-3/04, never built it). A known error that gets 100× worse **stays quiet**; the only way a
signal resurfaces is a changed signature (which is then a new signature) or a returned fix. Changing
this requires a new ADR.

**§4 — Who marks `known`, and the mark's scope.** The mark is **org-wide per product** — one shared
state, not per person (tenancy is the org, ADR 0067; a per-person mark re-shows the same noise to
every new person, the attention-waste this unit kills). Who may mark: **any member holding a
technical persona slot (Tech Lead, SRE/Ops, DevOps, Infrastructure) or an org admin**. Marking is a
judgment, not configuration mutation (ADR 0045 does not gate it); non-technical roles see marks but
cannot move them. A PAT/token never decides — a mark needs a browser session (ADR 0151).

**§5 — The per-product log profile.** One product-scoped profile holds (a) **watch terms** —
patterns that mean "this matters here" (e.g. `ERR_INSUFFICIENT_FUNDS`, `queue drain timeout`), each
with a one-line why — and (b) **parser overrides** (§6). It is **drafted by a bounded LLM pass** from
evidence the platform already holds (the product brain, §07's log-capture findings from ADR 0173,
service names from the code map) and **confirmed or edited by a person** — the ADR 0006 + 0035 draft/
ratify pattern. It lives in `wiki_pages` (`scope="log-profile"`, product-keyed, hidden from
`GET /api/wiki`) — the phase-b/46 VD10 precedent. Baseline §07 points at the profile; it never
contains it.

**§6 — Parsing: generic auto-detect plus per-product overrides.** Every product parses out of the box
through `logdigest`'s existing generic parser; the profile overrides only what the generic parser
gets wrong (a line-start regex for an unusual format, extra fields, watch terms, severity remapping).
"Parser logic differs from product to product" is true exactly where it needs to be and nowhere else.

**§7 — Sources in v1, and where they run.** Local files and the App Insights window (both exist),
plus new one-shot window reads of the three clouds' **central log stores**: AWS CloudWatch Logs, GCP
Cloud Logging, Azure Log Analytics tables. Each runs on the developer's laptop with that person's own
cloud sign-in — ADR 0126's pattern (`az login`) generalised to each provider's ambient CLI sign-in.
Read-only, one bounded query per run, no poller. **Hosted raw-log reads are deferred** (they need the
federated R12 path and their own decision). A **raw VM with no agent** has nothing central to read:
the digest degrades with a named note in "Read this first" (the phase-3/10 VD4 pattern), never a
silent empty digest; installing agents is out of scope. The §07 write-up's log-capture capture is
where the platform already records where a product's logs live (ADR 0173).

**§8 — Where each kind shows.**

- **Digest `.md`:** candidates at the top ("New or returned after fix"); **known signals collapse to
  one count line** ("N events across M known signals (quieted) — detail in the JSONL"). A person who
  wants nothing to do with a known issue sees one quiet line; the detail still exists for the agent
  session that digs.
- **"Record incident" form:** offers candidates only (§1). A known signal is never offered, so the
  incident memory cannot refill with noise.
- **Incident Learning on a diff:** a file carrying a *known unfixed* signal gets different wording
  from a *past incident* — "known unfixed error here (marked by X, date)" versus "past incident:
  title" — because they are different information for the person changing that code.
- **Activity / Home "what was found" (ADR 0163):** candidates and recorded incidents only; known
  noise never appears.

**§9 — The boundary with baseline §11.** Known-but-unfixed error = technical debt, but the
known-signal store and §11 stay separate: **nothing automatic ever writes §11 from the store.** The
bridge is opt-in and human — the mark-`known` action carries a checkbox, "also record this as a risk
in §11", which adds a line through §11's normal authored path (Tech Lead owns it; the signature
stales because a person chose to speak). §11's input digest (ADR 0136) is unchanged: a noisy signal
can never churn it or stale a signature by itself.

**§10 — The tables: two, one migration.**

- **`incident_records`** — exactly as decided 2026-09-19: tenant-scoped plain log, both DB backends,
  written only by a person pressing "Record incident", body kept in the incidents frontmatter shape.
  Never machine-written.
- **`signal_records`** — the machine-maintained state store, one row per (product, signature): masked
  template, service, exception type, top stack frame, state, first/last seen, last-shown-at,
  marked-by, fixed reference. The digest **upserts** it on every run; the marking routes update state.
  Tenant-scoped, both backends.

One migration creates both; **one loader** serves every reader (logdigest, Incident Learning, the SRE
digest, the record-incident form) — never five copies.

## Rejected

- **Rate/trend re-surface triggers** (rate up ×N, snooze expiry) — owner's call: unnecessary compute
  waste; also phase-3/04's lesson that trends on sparse data are noise dressed as signal.
- **Per-person known marks** — re-shows noise per person; defeats the purpose.
- **Known signals auto-feeding §11** — churns §11's digest and stales the Tech Lead signature on
  noise (the ADR 0136 failure).
- **Per-product parsing required before anything parses** — a setup wall for products with plain
  logs; generic-first has no wall.
- **Reading raw VMs / installing agents** — out of scope; named-warning degradation instead.
- **A2 inbound alert route, any poller** — unchanged rejections (ADR 0068, 0072).
- **Static/code warnings (lint, deprecations, TODO) in v1** — a different source with a second
  ingestion pipeline; overlaps the whole-repo audit's territory (ADR 0171). Own unit, own ADR, later.

## Consequences

- `logdigest` gains cross-run memory by reading the store at run time — while staying one-shot and
  stateless itself (ADR 0068 VD1 unchanged); the memory lives server-side.
- The first digest run for a product records everything shown; the second run already knows what was
  shown. Noise decay takes one run, not one per signature.
- `incident_records` is now offered a pre-filtered input: candidates only, so what Incident Learning
  cites (ADR 0125) stays signal.
- Code-side warnings need their own unit and boundary against ADR 0171 before they can enter any
  store.
