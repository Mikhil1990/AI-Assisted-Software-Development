# 0119. Class D returns to GLM 5.3 Flash; the 8000-token ceiling stays

**Status:** Accepted
**Date:** 2026-09-12

Supersedes [0118](0118-class-d-drafts-on-nemotron-lightning-a-weaker-model-is-acceptable-where-a-human-ratifies.md)
and restores [ADR 0116](0116-the-workload-class-table-is-repinned-onto-live-fireworks-slugs-qwen3p7-plus-does-not-exist.md)'s
**class-D model**. Classes A, A′, B, C and E are untouched.

## Context

[ADR 0118](0118-class-d-drafts-on-nemotron-lightning-a-weaker-model-is-acceptable-where-a-human-ratifies.md)
moved class D (`baseline_deriver`, `session_digest`) from `glm-5p3-flash` to
`nemotron-lightning-3p5-30b-a3b` on a structural argument: every class-D output is a draft a human
ratifies, so a weaker model is an acceptable trade for a ~2.4× saving. It said so explicitly in its
own Consequences — **"draft quality was not measured, only parseability"** — and it measured the
verbosity cost: Nemotron emits roughly twice the output tokens of GLM 5.3 Flash on the same prompt
(mean 2,546 against 1,255 over five samples each).

That verbosity is what undoes the trade. The headline price ratios are 3.0× input, 3.0× cached input,
2.5× output, but at 2× the tokens the output leg nets out at only ~1.2×, so **the entire realised
saving comes from the input leg** — about $0.0015 against $0.0036 for a ~20k-token baseline section.
Against that, the class pays with a model scoring ~24 on the Artificial Analysis Intelligence Index
where GLM 5.3 Flash scores ~57, on the one artefact the class exists to produce, in prose no one has
compared. A reviewer's attention is the scarce resource in a ratification queue, and twice the words
from a weaker drafter spends more of it than the input leg saves.

ADR 0118's reasoning is not being called wrong. Its bet was named as structural rather than
evidential, and this ADR is the decision that the bet is not worth taking.

## Decision

**1. Class D is `accounts/fireworks/models/glm-5p3-flash` again.**

| Class | Agent keys | Model |
|---|---|---|
| **D — document drafting for human ratification** | `baseline_deriver`, `session_digest` | `accounts/fireworks/models/glm-5p3-flash`, `max_tokens` 8000 |

Config-only: two entries in `llm.agents` in `config/local.json` and `config/config.example.json`.
No code changed. Verified by resolving all twenty live agent keys through `cli_config.load_config`
and printing the result — classes A, A′, B, C and E are byte-identical to ADR 0116's table.

**2. `max_tokens: 8000` stays, and it is a ceiling rather than spend.**

ADR 0118 raised it for Nemotron's verbosity, but it is not priced: output is billed on tokens emitted,
and GLM 5.3 Flash was measured at 1,020–1,644 output tokens on the real `baseline/01` prompt, never
once truncating at 4,000. Dropping back to 4,000 would therefore save nothing and would re-narrow the
margin in front of a real failure that ADR 0118 discovered:
`baseline_deriver._parse_derived` runs `json.loads` on the whole reply and, on failure, **uses the raw
response as the section prose with `realized_by=[]`** — no exception, no non-zero exit, just a baseline
section with its realization edges gone and a truncated JSON fragment as its text, queued for a human
to ratify. The ceiling is free insurance against the one path in this repo where a truncated reply is
silently indistinguishable from a good one.

This inherits, and does not fix, ADR 0118's standing observation that `_parse_derived`'s silent
fallback is the real fragility (a behaviour [ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md) §1 chose).

**3. [ADR 0118](0118-class-d-drafts-on-nemotron-lightning-a-weaker-model-is-acceptable-where-a-human-ratifies.md) §3 is upheld, not reverted: the process-wide default does not re-acquire class-D inheritance.**

With class D back on `glm-5p3-flash` the default and class D use the same slug again, so ADR 0116's
rule that *"an agent added without an entry lands in class D"* could be restored. It is not.
ADR 0118 §3's reasoning was never about which model class D used — it was that the three live
unclassified keys (`onboarding_interview`, `repo_profile_deriver`, `connector_remediation`) must not
auto-follow a class whose safety argument does not cover them; `connector_remediation` in particular
is a fail-open, customer-facing pass ([ADR 0083](0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md))
with no ratification step at all. That reasoning is independent of class D's model and survives this
revert intact.

So the coincidence of slugs is a coincidence. **The default is a deliberate middle; an unclassified
agent inherits no class.** The next time class D moves, the unclassified keys stay where they are.

Rejected: **reverting `max_tokens` to the inherited 4000** (§2 — saves nothing, re-narrows a silent
corruption path); **restoring the class-D inheritance rule** (§3 — it would re-arm exactly the silent
fan-out ADR 0118 caught); **keeping Nemotron and capping its verbosity with a prompt instruction**
(unmeasurable without the prose comparison neither ADR ran, and an instruction is not a bound).

## Consequences

- **The class table is back to ADR 0116's model column in full.** ADR 0116's class-D row is no longer
  amended; its Status line points here. ADR 0118 is superseded, and its decision text stands as the
  record of why Nemotron was tried.
- **`max_tokens` 8000 is now carried for a different reason than it was introduced.** It is no longer
  a Nemotron workaround but a standing guard on `_parse_derived`. If `_parse_derived` ever gains
  substring extraction and a hard failure, the ceiling can fall back to the inherited default.
- **The Nemotron measurements are not wasted and should not be re-run.** ADR 0118 records the
  parseability table, the truncation signature, the real slug, and the registry-over-guesswork lesson.
  What was never measured — draft prose quality — is still unmeasured, and is what any future attempt
  to move this class must produce first.
- **Nothing outside the two config files and the ADRs states class D's model**, so no `map/` row, doc
  section or test changes. Per-agent spend stays unobservable (`cost_usd` is `None`,
  [ADR 0046](0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md) §1).
