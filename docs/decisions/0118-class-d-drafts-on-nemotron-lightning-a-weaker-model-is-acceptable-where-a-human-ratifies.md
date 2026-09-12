# 0118. Class D drafts on Nemotron Lightning — a weaker model is acceptable where a human ratifies

**Status:** Superseded by [0119](0119-class-d-returns-to-glm-5p3-flash-the-8000-token-ceiling-stays.md) — class D is `glm-5p3-flash` again (Nemotron's ~2× verbosity left the saving on the input leg alone, for a much weaker drafter). **§2's `max_tokens` 8000 and §3's retirement of class-D default-inheritance both survive** and are re-decided in 0119 §2–§3; the measurements below stand as the record of why Nemotron was tried.
**Date:** 2026-09-12

Amends [ADR 0116](0116-the-workload-class-table-is-repinned-onto-live-fireworks-slugs-qwen3p7-plus-does-not-exist.md)'s
**class-D row only**. Classes A, A′, B, C and E are untouched, and ADR 0116 otherwise stands.

## Context

[ADR 0116](0116-the-workload-class-table-is-repinned-onto-live-fireworks-slugs-qwen3p7-plus-does-not-exist.md)
put every non-code class on `glm-5p3-flash` because it was the cheapest slug that resolved. It did not
ask whether each class needed a model that good. Class D is the one where the answer is plainly no:
**every class-D output is a draft a human ratifies before it counts** — the arc42 baseline sections
([ADR 0048](0048-baseline-section-text-is-drafted-by-an-input-gated-llm-pass-in-the-runtime.md),
ratified section by section per [ADR 0047](0047-the-baseline-is-stored-per-section-versioned-by-content-hash-and-ratified-section-by-section.md),
and only a human decision ratifies at all, [ADR 0035](0035-only-human-decisions-ratify-each-persona-has-a-decision-queue.md))
and the session digest. A weaker draft costs a reviewer a little more attention; it cannot reach a
customer unreviewed.

NVIDIA Nemotron 3.5 Lightning 30B A3B scores far lower on general reasoning (~24 on the Artificial
Analysis Intelligence Index, against ~57 for GLM 5.3 Flash). **That is why it is rejected for class A
and class C** — class A reasons over a repository and class C's output is parsed and branched on by a
fail-closed path, and neither has a human in the loop to catch a weak answer. Class D has one.

Published serverless pricing, per 1M tokens, input / cached-input / output (read 2026-09-12):

| Model | Standard |
|---|---|
| GLM 5.3 Flash | $0.15 / $0.03 / $0.50 |
| NVIDIA Nemotron 3.5 Lightning 30B A3B | **$0.05 / $0.01 / $0.20** |

3.0× cheaper input, 3.0× cheaper cached input, 2.5× cheaper output — the ratios hold as briefed.

**The slug in the brief does not exist.** `nemotron-3p5-lightning-30b-a3b`, and two other plausible
spellings, each return HTTP 404. The registry (`GET /v1/models`, 26 serverless models) gives the real
one: **`accounts/fireworks/models/nemotron-lightning-3p5-30b-a3b`** — `lightning` before the version,
not after. ADR 0116 was written about exactly this failure mode; the lesson it drew (probe, don't
transcribe) is what caught it, and the registry listing is a better instrument than probing guesses
one at a time.

Both class-D keys route purely through `cli_config.load_config`'s per-agent override — verified across
`cli/onboard.py`, `cli/dossier.py`, `agents/product_import.py` and `cli/docs_ops.py`. **Neither has a
hardcoded model constant.** The two constants that exist (`packet_shape_review.SHAPE_REVIEW_MODEL`,
`skill_compiler.SKILL_COMPILE_MODEL`) are class **C** and are deliberately not touched here.

## Decision

**1. Class D is `accounts/fireworks/models/nemotron-lightning-3p5-30b-a3b`.**

| Class | Agent keys | Model |
|---|---|---|
| **D — document drafting for human ratification** | `baseline_deriver`, `session_digest` | `accounts/fireworks/models/nemotron-lightning-3p5-30b-a3b`, `max_tokens` 8000 |

Config-only: two entries in `llm.agents` in `config/local.json` and `config/config.example.json`.
No code changed.

**2. Class D raises `max_tokens` to 8000, and that is part of this decision, not a tuning detail.**

Nemotron is roughly twice as verbose as GLM 5.3 Flash on the same input. Measured on the real
`baseline/01` prompt, five samples each at the inherited `max_tokens` of 4000:

| Model | Parsed the contract JSON | Silent fallback | Output tokens |
|---|---|---|---|
| `nemotron-lightning-3p5-30b-a3b` | 4/5 | **1/5** | 2291, 2117, **4000**, 2233, 2089 |
| `glm-5p3-flash` | 5/5 | 0/5 | 1226, 1151, 1235, 1020, 1644 |

The failure hit `output_tokens == 4000` exactly: it was **truncation**, not malformed output. That
matters because `baseline_deriver._parse_derived` calls `json.loads` on the whole reply and, on
failure, **falls back to using the raw response as the section prose with `realized_by=[]`** — no
exception, no bad exit code, just a section whose realization edges are gone and whose text is a
truncated JSON fragment, handed to a human to ratify. At `max_tokens` 8000 the same prompt parsed
**6/6**, with a maximum observed output of 3,665 tokens. Shipping the model without the cap would have
introduced a ~20% silent-corruption rate on the one artefact this class exists to produce.

**3. The process-wide default stays `glm-5p3-flash` and is no longer class D's model.**

ADR 0116 kept the rule that *"an agent added without an entry lands in class D"* by setting the
default to class D's model. That rule is **retired here.** Three live agent keys have no class row —
`onboarding_interview`, `repo_profile_deriver`, `connector_remediation` — and moving them onto a
model chosen for its ratification safety-net would be wrong: `connector_remediation` in particular is
a fail-open, customer-facing explanation pass ([ADR 0083](0083-connector-remediation-is-a-bounded-hosted-llm-pass-that-never-writes-to-a-customer-cloud.md))
with no human ratification step at all.

So the default is now a **deliberate middle**, not an alias for the cheapest class: an unclassified
agent lands on `glm-5p3-flash`, which is safe if unexciting, and the way to get Nemotron's price is to
be classified into D on purpose. This is the only part of this ADR that changes something ADR 0116
asserted, and it is why this is an amendment rather than a config edit.

Rejected: **class D on the Nemotron 3 Ultra preview** ($0.60/$0.12/$2.40 — four times GLM's input
price, for drafts a human rewrites anyway); **moving the default to Nemotron with class D** (§3);
**raising `max_tokens` globally** (classes A/B/C showed no truncation, and a larger ceiling on a
class-A prompt is a cost risk, not a safety one).

## Consequences

- **The headline output saving does not net out at 2.5×.** Nemotron emits ~2× the tokens, so on output
  it is only ~1.2× cheaper in practice (mean 2,546 tokens × $0.20 vs 1,255 × $0.50). The saving is real
  but it comes from the **input** leg — for a baseline section at ~20k input tokens, roughly $0.0015 a
  call against $0.0036, about 2.4× overall. Quote the input ratio, not the output ratio.
- **Draft quality was not measured, only parseability.** Nothing here compares the *prose* Nemotron
  writes against GLM's. The bet is structural — a human ratifies — not evidential, and this ADR should
  not be cited as showing the drafts are as good.
- **`_parse_derived` is still the one JSON parser in the repo without substring extraction**, and it
  fails silently by design (ADR 0048 §1's output-contract extension). The cap fixes this instance;
  the fragility is untouched and would resurface for any verbose model. Not fixed here — it is a
  behaviour ADR 0048 chose.
- **The registry is the instrument for slug checks**, not the pricing page and not a guessed spelling:
  `GET /v1/models` returned 26 serverless models and the correct name in one call, after three probes
  of the briefed spelling had 404'd.
- Per-agent spend remains unobservable (`cost_usd` is `None`, [ADR 0046](0046-cost-and-prompt-version-telemetry-what-v1-captures-and-its-deliberate-gaps.md) §1),
  so the figures above are arithmetic on published prices plus measured token counts, not billed spend.
