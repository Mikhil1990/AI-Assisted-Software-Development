# Spec Plan: Product Constitution Bootstrap

**Status:** `built` · `product-rules.md` is read on every run by four agents

**Phase:** 0 — Bootstrapping  
**itemList:** #4 (Product Constitution Storage)  
**Depends on:** Spec 01 (guinea pig), Spec 02 (`codebase-map.json`)  
**Blocks:** Spec 05 (PU Agent context in `run_check.py`), all Phase 1 agent prompts

---

## Implementation Status (reviewed 2026-08-23)

**✅ Delivered as planned**, and the artifact this spec defines turned out to be the most
widely consumed thing in the platform — `product-rules.md` is read by Product Understanding on
every single run, by Change Impact, Code Correction and Feature Planning.

| # | Requirement | Status | Evidence / deviation |
|---|---|---|---|
| 1 | Git-native storage at `constitution/product/product-rules.md` (D-07 Option A) | ✅ Built | Decision holds; no CMS was ever needed |
| 2 | Required section set, incl. Always Do / Ask First / Never Do guardrails | ✅ Built | |
| 3 | eShop template | ✅ Built | `templates/eshop-product-rules.md` |
| 4 | Linked to `codebase-map.json`, not duplicating it | ✅ Built | The two-artifact split held up |
| 5 | Written by `agent-cli deploy` during onboarding | ✅ Built | `scripts/bootstrap_repo.py` |
| 6 | AI-assisted authoring with human review (D-09) | ✅ Built | |
| 7 | Rules updated automatically from incidents | ❌ Not built | The loop's missing feedback edge — [phase-3/05-policy-guardrail-flow](../../phase-3/05-policy-guardrail-flow/spec-plan.md) |
| 8 | Rule extraction is semantic | ❌ Not built | Substring matching — precise but brittle to rewording |

---

## Problem

The Product Understanding Agent needs a **Product Constitution** — repo-specific rules, architectural boundaries, and knowledge pointers — merged with the structural codebase map. This is the long-term "cognitive memory" referenced in [`objective.md`](../../../../vision/objective.md) for the Product Understanding Agent.

Phase 0 requires an **initial** constitution authored from Core Constitution + guinea pig evidence, not a full ingestion pipeline.

---

## Existing System Fit

### Core Constitution (this meta-repo)

Source guardrails from:

- `constitution/01-simplicity-guardrails.md`
- `constitution/05-repo-fit.md`
- `constitution/02-technology-decision-constitution.md`
- Domain files as relevant to guinea pig stack (`10-backend.md`, `20-api.md`, `30-data.md`)

### Product Constitution (guinea pig fork)

Target path: **`constitution/product/product-rules.md`** in the **guinea pig repository** (itemList #4 **Option A — Git-native**, recommended).

Structural map reference:

- **`codebase-map.json`** at guinea pig **repo root** (D-05/D-08 verified) — product constitution links to it, does not duplicate it
- Optional: `constitution/product/memory-index.md` — human-readable index pointing to map sections

Do **not** use database/blob storage in Phase 0.

---

## Functional Behavior

### Authoring workflow (Constitutional Discovery → Synthesis lite)

1. Inspect guinea pig repo structure (backend layout, frameworks, test patterns).
2. Derive product-specific rules from evidence + Core Constitution adaptation.
3. Document **Knowledge architecture**: where models, routes, schemas, migrations live.
4. Define guardrail categories for this product:

| Category | Purpose |
|----------|---------|
| **Always Do** | Safe autopilot actions (e.g. read-only graph queries, follow existing import style) |
| **Ask First** | Risky but sometimes needed (e.g. schema field renames, new dependencies) |
| **Never Do** | Forbidden (e.g. new microservices, parallel ORM, breaking API without migration plan) |

5. Cross-reference `codebase-map.json`: list key entities and endpoints the PU Agent must prioritize when scoping PR diffs.

### Consolidated Product Memory Map

Single logical artifact combining:

- Structural map (from Spec 02)
- Product rules (`product-rules.md`)

PU Agent Phase 0 behavior (specified fully in Spec 05):

> Given modified file paths from a git diff, extract matching nodes from the map + applicable constitutional rules → minimal context payload.

---

## Required Sections in `product-rules.md`

1. **Product Overview** — one paragraph: what the guinea pig app does
2. **Repository Layout** — backend root, key folders
3. **Knowledge Map** — pointer to `codebase-map.json` + top 5 critical files/chains
4. **Data & Schema Rules** — model naming, migration expectations
5. **API Rules** — routing conventions, auth patterns
6. **Guardrails** — Always Do / Ask First / Never Do tables
7. **Change Impact Hints** — known high-risk patterns (e.g. "renaming Pydantic fields breaks routers importing them")

## Refined template (eShop)

Constitutional Discovery output for **dotnet/eShop** is pre-drafted at:

[`templates/eshop-product-rules.md`](templates/eshop-product-rules.md)

Copy to guinea pig fork as `constitution/product/product-rules.md` after human review. Update high-risk file paths once `codebase-map.json` exists on the fork.

---

## Open Decisions — VERIFY BEFORE IMPLEMENTATION

| ID | Question | Options | Recommended |
|----|----------|---------|-------------|
| D-07 | Constitution location | A: Git in guinea pig `constitution/product/`, B: External DB | **A** |
| D-08 | Map file placement | Same as D-05 from Spec 02 | **Repo root `codebase-map.json`** ✓ |
| D-09 | Authoring method | A: AI-assisted interview (Discovery mode), B: Manual template fill | **A** with human review |

---

## Infra/Operational Requirements

- Files committed to guinea pig fork
- Versioned via git; no separate CMS

---

## Risks

- Constitution too generic — fails to help CIA trace real breaking changes → mitigate with Change Impact Hints from actual guinea pig code review.
- Duplicating entire Core Constitution into product rules → only adapt relevant slices.

---

## Implementation Plan

1. [`tasks/01-inspect-guinea-pig.md`](tasks/01-inspect-guinea-pig.md)
2. [`tasks/02-author-product-rules.md`](tasks/02-author-product-rules.md)
3. [`tasks/03-merge-memory-map.md`](tasks/03-merge-memory-map.md)

---

## Constitutional Alignment

| Constitution | Alignment |
|--------------|-----------|
| **Coding Tool Prompt — Discovery Mode** | Inspect before authoring; progressive questions |
| **Simplicity** | One markdown file + one JSON map — no knowledge DB |
| **Product Understanding Agent doc** | Phase 0 = static constitution + map; ingestion pipelines deferred |

---

## Verified Decisions

| ID | Decision | Verified by | Date |
|----|----------|---------------|------|
| D-07 | Git-native `constitution/product/` in guinea pig fork | Spec | 2026-06-13 |
| D-08 | Repo root `codebase-map.json` | User | 2026-06-13 |
| D-09 | Template at `templates/eshop-product-rules.md` + human review | Agent | 2026-06-13 |

---

## Success Criteria

- [ ] `constitution/product/product-rules.md` exists in guinea pig fork with all 7 required sections
- [ ] Guardrails table has ≥3 entries per category
- [ ] At least 3 "Change Impact Hints" reference real files from codebase map
- [ ] Human reviewer sign-off recorded in Verified Decisions (D-09)
