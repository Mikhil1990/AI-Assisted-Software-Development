# Spec Plan: Feature Planning Agent



**Status:** `built` · 2026-08-16 · scoped narrower than Case 4 as originally written

---

## Start here

Feature Planning Agent enables deterministic generation of a spec plan and task file from a plain‑language request document. It reuses the Product Constitution via `plan‑context` to provide a scoped, LLM‑free context, and writes artifacts for the downstream Feature Build agent. The `--request‑file` flag allows real ticket exports to be processed, fixing the usability limitation of prior CLI‑only input. This agent forms the middle of the product‑manager spec engine, leaving intake and approval UI to other components.

---

## Review Notes

Check that `plan-context` really is LLM-free (it backs the native path's cost argument), and
that the produced task file is actually parseable by Feature Build — the two agents' contract
is a file format with no schema enforcing it.

## Success Criteria

- [x] Produces a spec plan and a task file from a plain-language request
- [x] Accepts a request document via `--request-file`
- [x] Deterministic context path makes no model call
- [ ] Run against a real onboarded repo with a real model
- [ ] Automated test coverage

---

---

> Demoted to an acceptance record 2026-09-17 by `scripts/trim_spec_plans.py`; build narration lives in the implementation log, decisions in the linked ADRs, full original in git history.
