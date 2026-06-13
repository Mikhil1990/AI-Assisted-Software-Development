# Task 03: run_check.py Script

**Spec:** [Local Script Runner](../spec-plan.md)  
**Depends on:** Tasks 01–02

---

## Steps

1. Add `run_check.py` + `requirements-run-check.txt` (`requests`) to guinea pig fork.
2. Implement argparse: `--local`, `--base`, `--dry-run`.
3. Git diff: `git diff origin/{base}...HEAD` (PR mode) or working tree (local mode).
4. Call `pu_context.build(modified_paths)`.
5. Load prompts from `AGENTS_PROMPTS_DIR` or bundled copy in fork.
6. POST to Fireworks; write Markdown to stdout and `impact-report.md`.
7. Retry once on HTTP 429.

---

## Evaluation Criteria

- [ ] `--dry-run` makes zero HTTP requests
- [ ] Successful run writes valid Markdown with Severity + API + DB sections
- [ ] Exit codes match spec plan
