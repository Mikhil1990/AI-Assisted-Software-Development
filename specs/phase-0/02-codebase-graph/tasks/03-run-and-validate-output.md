# Task 03: Run and Validate Codebase Map Output

**Spec:** [Codebase Graph Generation](../spec-plan.md)  
**Depends on:** Task 02

---

## Objective

Prove the generated map is accurate enough for PU Agent scoped context queries.

---

## Steps

1. Run generator against guinea pig backend root.
2. Spot-check 3 manual cases:
   - Pick a model file → confirm `entities` entry and field names
   - Pick a router file → confirm `endpoints` and `edges` to model/service
   - Pick a deeply imported helper → confirm transitive `edges` exist (at least one hop)
3. Record spot-check results in spec plan or task comment (file paths checked, pass/fail).
4. Commit `codebase-map.json` to guinea pig fork (versioned, git-native per itemList #4 Option A).

---

## Evaluation Criteria

- [ ] All success criteria in spec plan met
- [ ] Spot-check table completed (3/3 pass or limitations documented)
- [ ] Map committed to guinea pig repo on a dedicated branch or `main` per team convention

---

## External Verification

- JSON parse: `python -c "import json; json.load(open('<path>'))"`
- Exit code 0 required
