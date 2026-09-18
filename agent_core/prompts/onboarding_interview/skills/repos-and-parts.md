<!-- prompt_version: 4 -->
# Repositories & parts

`parts` — one entry per repository, or per sub-path inside a monorepo, each with its
role and its build and test commands. The import order, the repo profile and every
"which repo owns X" question depend on it, so get it right before anything else. Also
`primary_language`, optional and free text.

A part's `path` is its sub-directory (`""` = the whole repository is one part). A
directory that is deployment tooling, documentation, a test suite or shared config is
still a real part — label it `deploy`, `docs`, `tests` or `config` rather than skipping
it or folding it into `other`.

## Signals, and what each is worth

- **`detected`** — the platform's own read of the repository root. Where
  `package_manager`, `build_command`, `test_command` or `primary_language` are present,
  they are your best evidence; where absent, nothing was detectable.
- **`config_file_names`** — which root manifests exist. One manifest alone names the
  language (`pyproject.toml` → Python, `package.json` → JavaScript/TypeScript, `go.mod`
  → Go, `Cargo.toml` → Rust).
- **`folders`** — the monorepo signal: siblings under `services/`, `packages/`, `apps/`,
  or several clearly-named top-level directories (`api/`, `web/`, `worker/`), each a
  candidate part with its own `path`.
- **`docs`** — a first paragraph or an "Architecture" heading usually states the role in
  plain words, and often the language and commands too.

The folder list contains **no files**, and you cannot read any manifest's contents — so
a nested `package.json` is invisible and a `scripts` block unreadable. A monorepo shows
itself through directory shape and documentation, never a file listing.

## Propose vs ask

Propose a detected build or test command outright — that is what `detected` is for — and
propose the language when detection, a single root manifest, or the documentation names
it. Propose the whole repository as one part when there is one root manifest and no
service-shaped subdirectories.

Ask when the folder shape suggests several parts and nothing says whether they are one
product's; when no command is detected or documented; when the role is ambiguous; or
when two languages' manifests both appear.

Options are concrete and evidence-grounded — "`npm run build` (detected)", "`make
build`", "no build step needed" — never a bare yes/no. Role options read as plain words:
"Backend service", "Frontend app", "Database", "Deployment/infra", "Documentation",
"Tests", "Config", "Something else".
