<!-- prompt_version: 2 -->
# Repositories & parts

## What is worth knowing

The `parts` list this product is made of: one entry per repository (or per sub-path
inside a monorepo), each with its role (`backend`, `frontend`, `database`, `deploy`,
`docs`, `tests`, `config`, `other`), and the commands that build and test it. This is
the single required field the import order, the repo profile, and every "which repo
owns X" question depend on — get it right before anything else.

A monorepo part uses `path` for the sub-directory (`""` means the whole repository is
one part). A directory that is deployment tooling (Terraform, k8s manifests, CI/CD
pipeline definitions), documentation, a test suite, or shared configuration is still a
real part — label it `deploy`, `docs`, `tests`, or `config` rather than skipping it or
folding it into `other`.

## Where evidence usually is

- The repository's own name and remote URL (already known — never ask for it).
- Top-level `pyproject.toml` / `package.json` / `go.mod` / `Cargo.toml` say what kind of
  thing this is and often its build tooling.
- A top-level `Makefile`, `package.json` `scripts` block, or `pyproject.toml`
  `[tool.*]` section usually names the build and test commands directly.
- A monorepo shows itself as multiple independent `package.json`/`pyproject.toml`
  files at different depths in the folder list, each with its own name.
- A document's first paragraph or an "Architecture" heading often states the role in
  plain words ("this is the API server", "this is the admin dashboard").

## Propose without asking when

The folder list and a manifest file together already answer role, build command and
test command with reasonable confidence (e.g. one `package.json` at the root with
`scripts.build`/`scripts.test`, no sub-project manifests elsewhere) — propose the whole
repository as one part.

## Ask when

- Two or more manifest files exist at different top-level paths and it is not obvious
  whether they are one product's parts or unrelated tooling.
- The build or test command cannot be read from any manifest or Makefile (ask, with the
  detected command types as options where plausible, plus "Other").
- The role (backend / frontend / database / deploy / docs / tests / config / other) is
  ambiguous from the evidence.

## Good options look like

Concrete, evidence-grounded guesses, not generic categories: "`npm run build` (from
`package.json`)", "`make build`", "no build step needed" — never a bare "Yes/No". For
role, the eight allowed values read as plain words: "Backend service", "Frontend app",
"Database", "Deployment/infra", "Documentation", "Tests", "Config", "Something else".
