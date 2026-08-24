# Phase 2 — Implementation Log

Dated entries only. Append; never rewrite an earlier entry. See
[docs/constitution/specs/phase-2/](../constitution/specs/) for the specs this log tracks.

---

### 2026-08-24 — phase-2/03 (Ticketing Intake), Mode A then task 01

**Mode A (decision session).** All six of phase-2/03's spec-local decisions (D1–D6) closed with
the user — see the spec's **Verified Decisions** section for the full table and rationale. D4 (is
this the job queue's first automatic submitter) was recorded as
[ADR 0024](../decisions/0024-ticketing-webhook-is-first-auto-submitter-to-job-queue.md) rather than
only in the spec, because it sets a pattern [phase-4/03](../constitution/specs/phase-4/03-scheduled-audit-runner/spec-plan.md)
and [phase-1/07](../constitution/specs/phase-1/07-serverless-webhook-adapters/spec-plan.md)'s own
item 12 gap can reuse. The spec's three `tasks/` files predated this session and still branched on
the open decisions ("only if Decision 3 puts write-back in v1") — rewritten in place against the
resolved text; the pre-existing draft was not implemented as-is. Spec status flipped to *decisions
closed 2026-08-24; ready to schedule*. Full detail in
[direction-wedge.md](direction-wedge.md)'s dated entry.

**Mode B, task 01 (Implementation Plan steps 1–3): normalized `Ticket` and ADO Boards client —
done and verified.**

- Test baseline before first edit: `uv run pytest` — **98 passed**.
- Files touched: `agent_core/models/ticket.py` (new — the `Ticket` pydantic model from the spec's
  Data Contract, plus an `is_thin` computed property for Verified Decision D5, not persisted),
  `agent_core/integrations/ado_boards.py` (new — `get_ticket(key_or_url, organization=None,
  project=None) -> Ticket`, following `github_api.py`'s module-function/`requests`/`RuntimeError`
  conventions; credentials resolved only via `agent_core.secrets.default_resolver().resolve("ado-pat",
  env_var="ADO_PAT")`, matching the precedent in
  `cloud_deployment/agent_serverless/adapters/azure_functions.py:122`), `tests/agent_core/test_ado_boards.py`
  (new — added after asking the user per K7, since the task's own step 5 calls for an offline
  fixture and there is no live ADO board to verify against otherwise; user confirmed).
- Evaluation criteria — all five met and verified:
  - `Ticket` carries no provider-specific field outside `provider`/`raw` — verified by
    `Ticket.model_fields.keys()` (`id, key, title, body, acceptance_criteria, labels, url,
    provider, raw`).
  - A real ADO work-item id/URL round-trips into a populated `Ticket` — verified by
    `test_get_ticket_round_trips_from_url` and `test_get_ticket_accepts_bare_id_with_org_project`
    against an anonymized fixture shaped like a real `GET .../_apis/wit/workitems/{id}` response.
  - Acceptance criteria normalize to a list from ADO's custom field — verified by
    `test_acceptance_criteria_normalize_to_a_list` (ADO's single HTML blob field splits into three
    list entries).
  - No credential is read from anywhere but `SecretResolver` — verified by grep: the only
    `os.environ.get` calls in `ado_boards.py` are for `ADO_ORGANIZATION`/`ADO_PROJECT`, which are
    identifiers, not secrets; the PAT is read exclusively through `_resolve_pat()`.
  - Exactly one provider exists in `agent_core/integrations/` after this task — verified by `ls`
    (`ado_boards.py` only).
- Test count after: `uv run pytest` — **105 passed** (98 + 7 new, no regressions).
- Nothing decided outside the recorded set above — D1–D6 already closed the open questions this
  task would otherwise have had to make assumptions about.
- **Map not updated this session, on purpose.** `agent_core/integrations/ado_boards.py` follows
  the codebase's existing `integrations/*` wildcard edge (already documented in
  [map/02-module-graph.md](../constitution/product/map/02-module-graph.md) — same lazy
  `agent_core.secrets` import pattern as `github_app.py`/`azure_functions.py`), so no new module
  edge exists to record. But nothing in the running system calls `get_ticket` yet — there is no
  webhook receiver, no `enqueue_job()` wiring, no env var actually read outside tests. Recording
  `ADO_PAT`/`ADO_ORGANIZATION`/`ADO_PROJECT` in the map now would describe a feature that isn't
  live. Deferred to task 02's session, when the receiver actually wires this client into a runtime
  path — that is the point the map should reflect it.
- **Next session starts at task 02** (`tasks/02-webhook-receiver-and-submit.md`, Implementation
  Plan steps 4–6): the webhook receiver, trigger-state filtering, and `enqueue_job()` submission
  (D2, D4, D5's thinness signal). Nothing left to settle first — D1–D6 are closed and task 01's
  client is in place for the receiver to call.

---

### 2026-08-24 — phase-2/03 (Ticketing Intake), task 02

**Mode B, task 02 (Implementation Plan steps 4–7): webhook receiver + `enqueue_job()` submission
— done and verified.**

- Test baseline before first edit: `uv run pytest` — **105 passed** (matches the count task 01's
  entry recorded).
- Files touched:
  - `agent_core/models/tenant.py` — `TenantConfig.github_installation_id` made `Optional[int] =
    None` (an ADO-only tenant has no GitHub installation), plus new `ado_organization: Optional[str]`
    and `ado_project: Optional[str]`. Additive; `TenantConfig`/`TenantRegistry` are not in
    `product-rules.md` §7's seam list and the only three importers (`models/tenant.py`,
    `tenant_registry.py`, `azure_functions.py`) were checked before the change — no ADR needed.
  - `agent_core/tenant_registry.py` — new `TenantRegistry.lookup_by_ado_project(project)`,
    following the shape of `lookup_by_repo`/`lookup_by_installation`. Keyed off project name, not
    org name: real ADO Boards service hook payloads carry `System.TeamProject` but not the
    organization name (unlike GitHub's `repository.full_name`), so org name lives on the matched
    `TenantConfig.ado_organization` instead and is passed to `ado_boards.get_ticket()`.
  - `cloud_deployment/agent_serverless/adapters/ado_boards_webhook.py` (new) —
    `validate_ado_signature` (constant-time compare of the full `Authorization` header against a
    configured shared secret — ADO service hooks use HTTP Basic Auth on the subscription, not
    GitHub's HMAC body signature) and `AdoBoardsWebhookHandler.handle_request(body_bytes,
    authorization_header)`: validate → parse → filter to `eventType == "workitem.updated"` and
    the configured trigger state (`ADO_TRIGGER_STATE` env var, default `"Ready for Spec"`, D2) →
    resolve tenant → fetch+normalize the ticket via `ado_boards.get_ticket` → fold D5's thinness
    signal into the `--request` text (no second flag-mapping layer, per step 6) →
    `enqueue_job("plan", argv, org_id=tenant.tenant_id)`. This is a new adapter for a new webhook
    source (ADO work-item events), not a per-cloud fork of `GitHubWebhookHandler`'s PR-event logic
    — product-rules.md §7 item 7's seam is about the latter, so no ADR was needed here either; the
    task's own step 1 asks it to be "modelled on" `handle_request`, not to extend that class.
  - `cloud_deployment/agent_serverless/local_runner.py` — new `simulate_ado_webhook()` (step 7),
    dispatched via `python local_runner.py ado`; exercises the trigger transition, a non-trigger
    event, and an invalid signature, all offline (the ticket fetch fails gracefully with no
    `ADO_PAT`/network, same as any real fetch failure — the handler returns an error dict rather
    than raising).
  - `config/tenants.example.json` — added `ado_organization`/`ado_project` to the example tenant.
  - `tests/cloud_deployment/test_ado_boards_webhook.py` (new — added after asking the user per K7,
    since `cloud_deployment` has zero existing pytest coverage of any webhook adapter and the
    task's Evaluation Criteria need an external signal; user confirmed). Imports `agent_serverless`
    via a `sys.path` insert of `cloud_deployment/` — that package is a separate `uv`-managed
    project (its own `pyproject.toml`, not part of the main dev install; see
    `cloud_deployment/README.md`), so this is the only way to exercise it from the main suite
    without a second `uv pip install -e .`.
- Evaluation criteria — all seven met and verified, each by its own test in
  `test_ado_boards_webhook.py` (see the task file's checklist for the exact mapping); "nothing
  executes synchronously" verified structurally (`grep` shows no agent import in the handler
  module) rather than by a runtime assertion.
- Test count after: `uv run pytest` — **111 passed** (105 + 6 new, no regressions).
- Nothing decided outside D1–D6 (already closed) plus one implementation-shape choice not covered
  by them: how to resolve an ADO tenant, since ADO payloads don't carry an org name the way GitHub
  payloads carry `full_name`. Resolved by keying `TenantRegistry` lookup off project name and
  carrying org name on the tenant config — recorded here and in `map/01-feature-map.md`/
  `05-surface-map.md`, not as a new ADR (additive, contained blast radius, not a listed seam).
- Map updated: `map/01-feature-map.md` F10's Gap line (queue's first automatic submitter is now
  live) and F11 (new `AdoBoardsWebhookHandler` paragraph, explicitly noting no deployed HTTP
  endpoint exists yet); `map/05-surface-map.md`'s "Other surfaces" table and env-var table
  (`ADO_PAT`, `ADO_TRIGGER_STATE`).
- **Not verified / explicitly deferred:** no Azure Functions v2 `@app.route` entrypoint was added
  — task 02's Steps stop at the local simulator (step 7), so there is no deployed path to smoke-test
  against a real ADO board; this mirrors task 01's ADO client, which also has no live-board
  verification available in this environment.
- **Next session starts at task 03** (`tasks/03-writeback-and-linkage.md`, Implementation Plan
  step 8 plus D6): write the resulting spec back as a ticket comment/attachment (D3), and thread
  `Ticket.key`/`Ticket.url` through so the eventual PR references the ticket (D6). Record the
  pre-work test baseline (`uv run pytest` — expect 111 passed) before the first edit.
