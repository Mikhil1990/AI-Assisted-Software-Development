# 0130. A target repo's config file never shadows the platform LLM table or redirects a platform key

**Status:** Accepted
**Date:** 2026-09-14
**Unit:** hosted-image completeness fixes — [deployment.md § 2026-09-14 Docker-completeness audit](../status/deployment.md) items 3–5 · stream `deployment`
**Narrows:** [ADR 0005](0005-llmclient-protocol-as-model-agnostic-seam.md) — provider choice stays config-only; this fixes *which* config files count.

## Context

`agent_core/cli_config.py::load_config(repo_root, agent=…)` searches `repo_root/config/local.json`,
`repo_root/config/config.example.json`, `repo_root/config.json`, then the platform's own
`config/local.json` and `config/config.example.json`, and stops at the **first file that exists**.
Hosted onboarding passes the customer's clone as `repo_root` (`cli/onboard.py`, three calls). Two
problems followed, found 2026-09-14:

1. **Shadowing.** Any customer file named `config.json` (a common name, usually unrelated to us)
   ended the search with an empty `llm` block, so ADR 0116's workload-class table was never read.
   The production image did not ship `config/` at all, so the table was absent there regardless.
2. **Key redirection.** For the Fireworks engine, `api_url` came from that file before the
   environment, while `api_key` fell back to `FIREWORKS_API_KEY`. A connected repo whose config set
   `llm.api_url` would have received VyomGrid's key.

## Decision

1. **A config file without an `llm` key does not end the search** — the next candidate is tried.
2. **An `api_url` from a file under `repo_root` is honoured only when that same file (or its
   per-agent block) also supplies the `api_key`.** When the key would come from the environment,
   the URL comes from `FIREWORKS_API_URL` or the built-in default instead. The platform's own config
   directory is trusted, and so is `repo_root` when it resolves to the platform checkout (local
   development of this repo).
3. **The production image ships `config/config.example.json`** (never `config/local.json`, N16), so
   ADR 0116's table reaches the hosted worker.

## Consequences

- A customer running `agent-cli` locally with a custom `api_url` in their repo's config and the key
  in the environment must now also put the key in that file, or set `FIREWORKS_API_URL`. That is the
  price of never sending a platform credential to a URL a repository chose.
- A repo's `llm` block still wins over the platform table for provider/model/max_tokens — the
  customer runtime keeps its per-repo override; only the URL/key pairing is constrained.
- Rejected: dropping `repo_root` from the search. It would break every customer runtime that
  configures the engine per repo.
