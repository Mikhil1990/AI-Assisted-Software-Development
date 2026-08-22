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
`commit`), plus `ContextBus.modified_files` to match against.

## Output — `ContextBus.past_incidents`

A list of `IncidentRecord`: `title`, `date`, `severity`, `summary`, `files`, `commit`,
`postmortem_path`, `matched_files`.

## Algorithm

1. `_parse_postmortem()` reads each file's frontmatter. **A postmortem with no frontmatter is
   skipped with a warning** — the frontmatter is the contract, not the prose.
2. Resolve affected files two ways: the explicit `files:` list, or `_files_from_commit()` —
   `git show --name-only <commit>` — when only a commit is given.
3. Intersect against the diff's modified files; `matched_files` is what makes an incident
   *relevant to this change* rather than merely present in history.
4. Emit records; Change Impact Analysis cites them and reports blind spots for files with no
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
