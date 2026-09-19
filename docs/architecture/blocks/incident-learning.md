# Block: Incident Learning Agent

*Level 3 of [../05-building-block-view.md](../05-building-block-view.md). Code:
`agent_core/agents/incident_learning.py`.*

## Purpose

Turn postmortems into structured history that Change Impact Analysis can cite. This is the block
that makes the loop a *loop* — an incident permanently changes what future analyses warn about,
rather than only being logged.

## Trigger

Runs before Change Impact Analysis in every `impact`/`correct` pipeline. No LLM call.

## Inputs

`<repo>/incidents/*.md` — markdown with YAML frontmatter (`title`, `date`, `severity`, `files`,
`commit`, and — unit A8, spec [phase-3/08](../../constitution/specs/phase-3/08-postmortem-observability-enrichment/spec-plan.md),
[ADR 0124](../../decisions/0124-a8-enriches-postmortems-in-place-it-does-not-wait-on-a2.md) —
optional `observability_provider`/`observability_ref`/`observability_binding`), plus
`ContextBus.modified_files` to match against, plus — unit A9, spec
[phase-3/09](../../constitution/specs/phase-3/09-graph-assisted-incident-correlation/spec-plan.md),
[ADR 0125](../../decisions/0125-incident-correlation-widens-to-one-hop-graph-adjacency-with-a-per-file-match-basis.md)
— its own `CodebaseMap(repo_root / "codebase-map.json")` load (missing file or zero edges: graph
matching contributes nothing, no exception).

## Output — `ContextBus.past_incidents`

A list of `IncidentRecord`: `title`, `date`, `severity`, `summary`, `files`, `commit`,
`postmortem_path`, `matched_files`, `match_basis`, `enrichment`.

## Algorithm

1. `_parse_postmortem()` reads each file's frontmatter. **A postmortem with no frontmatter is
   skipped with a warning** — the frontmatter is the contract, not the prose.
2. Resolve affected files two ways: the explicit `files:` list, or `_files_from_commit()` —
   `git show --name-only <commit>` — when only a commit is given.
3. Intersect against the diff's modified files by exact path, then basename, then — unit A9 —
   one graph hop via `CodebaseMap.trace_dependencies([f], max_depth=1)` when the file matched
   neither of the first two; `matched_files` is what makes an incident *relevant to this change*
   rather than merely present in history. `match_basis` records which of the three basis values
   applied to each matched file, so a reviewer (or the correction LLM) can see whether a match is
   an exact hit or only a structural neighbour — surfaced, never a stricter `correct` gate
   (ADR 0125 §4).
4. **When a matched postmortem names `observability_provider`/`observability_ref`** (unit A8):
   build a `TenantEnvironment` in-process (no `org_id`, no tenant-registry lookup — mirrors
   `agent_core/cli/_common.py::_tenant_env_for_cloud`) and make one bounded
   `agent_core.integrations.observability.query_observability` call — never a sweep, never
   scheduled. On success, `IncidentRecord.enrichment` carries `ObservabilitySignal.to_postmortem_dict()`,
   kept apart from the human-authored `summary`. A missing/invalid provider or ref, or an
   unreachable adapter/credential, degrades to a blind-spot line instead of raising — the same
   mechanism as an unresolvable `files`/`commit`.
5. **Store-backed history (unit U8, ADR 0174 §8).** When `AGENT_PRODUCT_ID` (and `AGENT_ORG_ID`,
   default `local`) name a product and the monitoring store opens, incidents come from
   `agent_core.logs.store.load_agent_view` — the one loader: mirrored `incidents/**` plus
   app-recorded rows, deduped — instead of the folder, and every `known` (unfixed) log signal
   whose stack frame or message names a changed file is emitted as an `IncidentRecord` with
   `kind="known_unfixed"` and `marked_by`. Change Impact words it "known unfixed error here
   (marked by X, date)" — never as a past incident. No store → the folder read above, unchanged.
6. Emit records; Change Impact Analysis cites them and reports blind spots for files with no
   incident data.

## HITL

No approval. Its output is what gives a persona the "last time this changed, it caused a 3-hour
outage" sentence that makes a merge decision meaningful instead of abstract.

## Known gaps

- **Local markdown only.** PagerDuty/Opsgenie/Sentry/Datadog ingestion is deliberately deferred
  until a customer needs it — see [../03-context-and-scope.md](../03-context-and-scope.md).
- Silent-skip on missing frontmatter means a team can add postmortems that never take effect and
  get no signal beyond a log line.
- No decay or weighting: a 2019 incident counts the same as last month's.
