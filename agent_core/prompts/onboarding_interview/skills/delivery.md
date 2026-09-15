<!-- prompt_version: 1 -->
# Delivery — CI/CD and environments

## What is worth knowing

How this repository builds, tests, and ships — mainly useful to fill in a part's
`build_command`/`test_command` (repos-and-parts) with more confidence, and to flag when
a repo's real build/test path only runs inside a pipeline (so a locally-guessed command
would be wrong). This topic has no must-know field of its own; it exists to sharpen the
`parts` proposal and to raise a genuine doubt, never to fill a field nobody reads.

## Where evidence usually is

- `.github/workflows/*.yml` — GitHub Actions; job names and `run:` steps are usually
  the real build/test commands, more reliable than a guess from `package.json` alone.
- `azure-pipelines.yml` at the repo root — Azure DevOps Pipelines.
- `.gitlab-ci.yml` at the repo root — GitLab CI.
- A `Dockerfile` or `docker-compose.yml` — env vars and `CMD`/`ENTRYPOINT` lines often
  reveal the real run command and required environment.

## Propose without asking when

A CI config file names the build/test commands explicitly and they agree with (or
refine) what repos-and-parts already proposed — fold them in as the part's commands
without a separate question.

## Ask when

The CI config's build/test steps disagree with what the manifest file suggested, or the
pipeline clearly depends on secrets/environment that make the command meaningless
outside CI (ask what a developer actually runs locally, if anything, rather than
proposing the CI-only command as if it were a local one).

## Good options look like

Name the actual command found in the CI file plus the manifest-derived alternative:
"`npm run build` (from `package.json`)", "`npm run build:ci` (from
`.github/workflows/deploy.yml`)", "There is no local build step" — never a yes/no about
"does this have CI".
