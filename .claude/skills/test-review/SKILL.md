---
name: test-review
description: code-simplify's counterpart over tests/ — asks the same two questions of the suite that code-simplify asks of the source. Half 1 (gaps) names behaviour in scope with no assertion behind it. Half 2 (weight) names existing tests that do not earn their keep — tautologies, mock-only assertions, duplicates, impl-detail lock-in, trivial or mergeable tests — the suite already feels too large and a green test that could never fail is worse than no test. Analysis only — writes a report and a ledger line per area to .audit-reports/, never writes, edits or deletes a test (K7). Use for "test coverage", "what isn't tested", "tests owed", "did we test this", "too many tests", "are these tests useful", "delete tests", "test bloat", or as step 2 of the maintenance loop.
---

# Test review — coverage that's missing, and tests that don't earn their keep

**First:** read the *Ground rules* in [../README.md](../README.md) — rule 2 (analysis only; no
`apply` mode; this skill never writes, edits, moves or deletes a test file, and never proposes a
test for code-simplify to write either — K7 bans adding tests unasked, and a *removal* proposal is
an even bigger call, so both halves stop at a report), rule 11 (CONFIRMED / PLAUSIBLE — the weight
half in particular is bar-gated by it, see §2) and rule 12 (**cap: state it, default ~12 test files
or one package, matching code-simplify's default** — name the rest under *Left unexamined*). The
report at `.audit-reports/test-review/<date>-<scope>.md` names every gap and every removal
candidate for a human, or a later `/tech-change` session, to actually act on.

**This is not a coverage-gap skill.** It has two equally-required halves: what behaviour has no
assertion behind it (§1), and which existing tests do not earn their keep (§2). A run that reports
only gaps has done half the job — say so in the report header (§4) so it's visible which half(s) a
given run actually covered. The weight half exists because the suite is large enough that the user's
standing concern is real: a test that is green but could never fail buys false confidence and still
has to be maintained forever.

## 0. Scope — the two halves scope differently

The gap half is diff-driven, same as every other maintenance skill: on `today` (default) or
`since:<ref>`, it covers behaviour that changed in scope (§*Scope argument* in `../README.md`).

The weight half is **not** diff-driven by default. Today's diff touches almost none of the suite's
~14,000 existing test lines (77 files, 576 `def test_` functions, pytest reports more via
`@pytest.mark.parametrize`) — re-run these three to get today's real numbers, don't trust cached
ones:

```bash
find tests -name 'test_*.py' | wc -l
grep -rh 'def test_' tests --include='*.py' | wc -l
git ls-files 'tests/**' | grep '\.py$' | xargs wc -l | tail -1
```

A chained daily run that only looked at the diff would report gaps forever and never once look at
the suite's accumulated weight — the half the user actually asked for. So on `today` or
`since:<ref>`, the weight half covers **the test files that cover the source in scope, plus the next
un-reviewed test area from the ledger** (`../README.md`'s *ledger ranking*: never-seen first, then
longest-ago), so every run chips at the backlog even on a narrow diff.

`path:tests/<subdir>` and `full` run the weight half alone over that subtree — one package per run,
same cap as the gap half.

Frontend tests are in scope too: `agent_monitoring/frontend/src/**/*.test.tsx` (vitest, co-located
with the component — e.g. `Nav.test.tsx` next to `Nav.tsx`; re-run `find agent_monitoring/frontend/src
-name '*.test.tsx'` for the current list, they get added). `"test": "vitest run"` in
`agent_monitoring/frontend/package.json` is the signal to cite for a frontend baseline.

## 1. Half 1 — what is not covered

For every behaviour that changed in scope, name the assertion that does not exist. This repo's
concrete triggers:

- **A new or changed store function** — is it exercised against both `db_sqlite` and the
  `db_postgres` twin (S5, ADR 0007)? Read `tests/agent_monitoring/test_packets.py` and
  `test_cloud_grants.py` first: the real pattern here is **not** two live-backend runs. A
  `..._sqlite` test runs against a real `tmp_path` sqlite connection; the Postgres twin is either
  (a) a live-PG test that self-skips via `pytest.skip(...)` unless `DATABASE_URL` /
  `SUPABASE_DB_URL` is set — meaning it never actually runs in this environment — or (b) a
  "query shape" test against a fake cursor that only proves the SQL string is well-formed, not that
  Postgres accepts it. **Both are legitimate given no live PG in CI, but both are weaker than they
  look — say so explicitly when citing one as "covered"; don't count a self-skipping test as
  verified coverage.** A store function with a sqlite test and no Postgres twin at all (neither
  form) is a real gap — check `db_sqlite.py` against `db_postgres.py` for the missing mirror too
  (`repo_audit.py mirror` does this mechanically).
- **A new or changed `/api/*` route** — is there a test for the unauthenticated case (`test_no_credential_is_401`
  in `test_auth_boundary.py` is the pattern), and one for a different org's id (tenant isolation,
  ADR 0067 — `test_pat_for_other_org_cannot_read_that_org` is the pattern; `test_org_roles.py`,
  `test_packet_routes.py`, `test_execution_mode.py`, `test_runtime_tenant_config.py` all carry this
  shape too)? A route with only a happy-path test — using the `client` fixture's default
  `override_identity` from `tests/agent_monitoring/conftest.py` and nothing else — is a gap.
- **A new migration** — is there a test that writes and reads back the new column or table (see
  `test_db.py::test_init_db_is_idempotent` for the shape of a migration-adjacent test)?
- **A new guard or branch** — does any existing test actually enter it? A guard nobody's test
  reaches is untested regardless of how green the suite is.
- **A new CLI subcommand or flag** — does any test in `tests/agent_core/cli/` invoke it?
- **A changed SPA component or `api.ts` type** — is there a vitest (`*.test.tsx` co-located with the
  component), and does the type in `types.ts` actually match the route's real JSON shape?
- **A fail-closed path** — `require_admitted_packet`, an approval gate, `TenantRegistryError` — is
  the *refusal* asserted (a 403/503/raise), not just the success path? `test_tenant_registry_fail_loud.py`
  and `test_pat_lookup_db_failure_fails_closed_503` are the pattern to match against.

**The evidence rule.** A behaviour counts as covered only when you can name the test file and the
test function that covers it. "Probably covered by the integration tests" is a gap. Conversely,
before reporting a gap, grep for a test that reaches the behaviour indirectly (through a route test
that happens to exercise the store function, say) and name it if you find one — don't double-count.

## 2. Half 2 — which tests do not earn their keep

Same ladder discipline as code-simplify: stop at the first rung that holds, and every proposal names
the file, the test function, and **what would still fail if that test were gone**. If nothing
would — that is the finding. If you can't answer that question for a candidate, it is not a finding;
drop it or move it to the watch list (see the bar below).

**Tags, one per line:** `<test-file>::<test_fn> <tag> <why>`

| Tag | Meaning |
|---|---|
| `tautology` | asserts something that cannot fail — a constant equals itself, a dict literal round-trips, a getter returns what the line above just set |
| `mock-only` | asserts the mock, not the code: patches the thing under test, or every meaningful call, so it passes whatever the real code does. 46 of 77 test files mock something (`MagicMock`/`monkeypatch`) — this is the one to look hardest at |
| `duplicate` | a second test whose failure conditions are a subset of another test's. Name both; propose keeping the stronger one |
| `impl-detail` | asserts a private name, call order, or log text that no caller depends on — it fails on refactors and never on bugs |
| `trivial` | tests generated code, a dataclass, a re-export, or a one-line pass-through |
| `merge` | three or more near-identical tests that should be one `@pytest.mark.parametrize` — a shrink, not a deletion (`test_packets.py`'s `test_status_values_round_trip_sqlite` / `test_producer_values_round_trip_sqlite` pair is what an already-good parametrize looks like — cite it as the target shape) |

**Never propose removing:**
- a test that covers a trust boundary, tenant isolation, or an auth/CSRF path (`test_auth_boundary.py`,
  `test_org_admin_enforcement.py`, `test_org_roles.py`, and the unauthenticated/cross-org cases named
  in §1).
- a fail-closed guard test (`require_admitted_packet`, an approval gate, `TenantRegistryError`,
  `test_pat_lookup_db_failure_fails_closed_503`).
- a both-backend parity test (ADR 0007, S5) — the sqlite/postgres pair is the contract; never
  "dedupe" it even if the postgres half only checks query shape or self-skips.
- a migration test, or anything treating a migration as history.
- a regression test that names a bug, an ADR or a spec in its function name or docstring. A
  regression test looking trivial is exactly what a regression test looks like — that is the point,
  not a flaw.

**On a test in one of the categories above:** a `tautology` or `mock-only` call on a security or
fail-closed test is a **gap** finding (the assertion is weak and should be *strengthened* — file it
under §1, name what a stronger assertion would check), never a removal proposal under §2.

**The bar for this half is CONFIRMED-only** (rule 11 already says how to mark; this skill adds that
acting on a removal requires the traced answer to "what would still fail without it" — no trace, no
row in the findings table). A removal proposal that is merely PLAUSIBLE goes in the *Watch* list,
not the *Weight* findings table.

## 3. What this skill never does

- Write, edit, or delete a test, or run `pytest --write`/any command that changes a tracked file
  (rule 2, K7).
- Propose a test for code that `code-simplify`'s report (same `BASE`, if one exists) already
  proposed deleting — read that report first and skip it.
- Propose tests for generated blocks, migrations-as-history, or prompt files (`agent_core/prompts/`,
  K9).
- Report a missing test for unchanged code outside scope.
- Propose a coverage-percentage target. This repo has no coverage tool wired (no `pytest-cov` in
  `pyproject.toml` as of this writing — re-check before assuming); a number is not a finding here.

## 4. Report

Record the current test count for context: `uv sync --extra dev --extra monitoring && uv run pytest
-q 2>&1 | tail -3` (read-only; never act on a failure beyond noting it). For a frontend-touching run
also record `cd agent_monitoring/frontend && npm test 2>&1 | tail -10`.

Write to `.audit-reports/test-review/<YYYY-MM-DD>-<scope-slug>.md` (create the folder if needed) and
print it to chat:

```
## test-review — YYYY-MM-DD — scope: <scope>
Halves run: <gaps | weight | both>
Signals: pytest <N passed> (baseline <B>) · suite <files>/<test fns>/<lines>

### Gaps — behaviour with no assertion
| # | Area | Behaviour | What would go undetected | Test file that should hold it | Assertion, one line | CONFIRMED/PLAUSIBLE |

### Weight — tests that do not earn their keep
| # | Test file::test_fn | Tag | What would still fail without it | Proposal (delete / merge / strengthen) | CONFIRMED |

Covered, verified: <n behaviours in scope, each with the covering test named>
Watch (removal not fully traced, or gap not confirmed): <one line each>
Left unexamined: <what — why> (rule 12)

### Ledger lines appended
<the exact lines written to .audit-reports/test-review/ledger.md>

### Hand-off
would need (gaps): <test files that would gain a case, per finding> · would change (weight): <test files a later session would edit, once approved> · open: <#>
```

The **Covered, verified** line is what makes the report trustworthy — a report that lists only
problems has not shown it looked. Keep it non-empty whenever the gap half ran.

## Ledger

Before picking scope, `tail -20 .audit-reports/test-review/ledger.md`. After writing the report,
append one line per area reviewed. The seven columns, the append-only rule and the `ok`/`watch`/`act`
verdicts are specified once in [../README.md](../README.md) *The ledger* — here an **area is a
source file or package path, keyed the same way as `code-simplify`'s ledger** (a test file is keyed
by the source file it covers, not by its own path, so the two ledgers line up and a source file's
history is readable across both skills).

The history means two different things depending on which half produced the `act`: a source file
that comes back `act` for **gaps** run after run is accumulating untested behaviour — the fix is
writing tests (a later, explicitly-requested session). A source file that comes back `act` for
**weight** run after run is accumulating tests nobody trusts — the fix is removing or strengthening
them. Say which one it is in the report; they are opposite fixes and the ledger alone can't tell them
apart without that note.
