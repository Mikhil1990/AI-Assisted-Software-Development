# Task 02: Clone and Verify Guinea Pig Repository

**Spec:** [Guinea Pig Repository Setup](../spec-plan.md)  
**Depends on:** Task 01

---

## Objective

Clone the fork locally and confirm the backend/API layer is usable for Phase 0 workflow testing.

---

## Steps

1. Clone fork to agreed local path (**D-03**).
2. Install .NET 9 SDK per upstream README. Docker optional for Phase 0 graph work.
3. Verify build (lighter than full AppHost run):
   - `dotnet build src/eShop.Web.slnf` or build individual service projects under `src/`
4. Record in team notes:
   - Default branch name (`main`)
   - Service scan root: `src/` (e.g. `Catalog.API`, `Ordering.API`, `Basket.API`)
   - Command used to verify (build exit code 0)
5. Confirm repo contains inspectable artifacts for graph generation:
   - Domain/model types in service projects
   - Minimal API / controller endpoints
   - gRPC/protobuf definitions and cross-project references

---

## Evaluation Criteria

- [ ] `git remote -v` points to team fork, not upstream only
- [ ] At least one verification command exits 0 (tests or lint)
- [ ] Backend root path documented for Spec 02 graph scan scope
- [ ] No modifications to guinea pig code in this task (clean baseline)

---

## Out of Scope

- Creating `test/breaking-change` branch (Spec 04)
- Running graphify or constitution authoring
