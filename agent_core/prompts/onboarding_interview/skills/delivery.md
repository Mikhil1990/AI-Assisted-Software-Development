<!-- prompt_version: 3 -->
# Delivery — CI/CD and environments

No must-know field of its own. It exists to sharpen the `parts` proposal — a part's
`build_command`/`test_command` — and to flag when a repository's real build path only
runs inside a pipeline, so a locally-guessed command would be wrong.

## Signals, and what each is worth

- **`detected`** — `ci_provider` and `pipeline_config_path` name the CI system;
  `build_command` and `test_command` are its best guess from the root manifest.
- **`config_file_names`** — whether a CI file, `Dockerfile` or compose file exists.
  Existence only.
- **`docs`** — a contributing guide or development-setup section is usually the only
  place that says what a developer actually runs locally.

You cannot read the body of any CI file, Dockerfile or compose file — no job names, no
`run:` steps, no `CMD`. So you can never report that a pipeline's commands disagree with
the manifest's: you have seen neither. Do not describe a pipeline's steps.

## Propose vs ask

Fold a detected command into the part it belongs to without a separate question.

Ask when the documentation describes a build path detection did not find, or says
building needs secrets, a container or a pipeline — ask what a developer runs locally,
if anything. Also ask when a Dockerfile or compose file exists and nothing documents how
the thing is run, since a container-only workflow makes a manifest-derived command
misleading.

Options name the real alternatives: "`npm run build` (detected)", "`docker compose up
--build`", "There is no local build step — it only builds in CI".
