# Task 06 — The runtime context read

**Spec:** [phase-d/30](../spec-plan.md) · **ADR:** [0152](../../../../../decisions/0152-claude-code-reads-one-pinned-context-bundle-submits-drafts-to-the-app-and-pulls-the-work-ready-for-it.md) §1–§2
**Session:** E. **Migration:** none. **New tests:** none unless asked.

---

## ⚠️ Before you start

- Read ADR 0152 §1–§2, VD12, Review Notes 3 and 9.
- Read the existing GET handlers the bundle composes (`_app.py`: repo-profile `:2143`, product baseline
  `:2618`, blocks `:2665`, seams `:2701`, consumers `:2741`, realizations `:2778`, dossier `:4107`,
  handoff `:4323`, required-packets `:4552`) and `agent_core/hosted_client.py`'s module docstring
  (stdlib only) and `get_runtime_tenant_config` (the shape to copy).
- **Compose existing `db.` functions; write no new SQL** unless a join has no function — say which in the log.
- The bundle **never** includes `work_kind` (ADR 0107 §4), the docs mirror, compiled skills or the digest.

## Steps

1. **Server helper** `agent_monitoring/runtime_context.py::build_runtime_context(conn, org_id, repo_connection_id, dossier_id=None) -> dict`
   returning `repo`, `product` (with `absent`), `blocks`, optional `dossier`, and `context_version` per VD12.
   Every list sorted by a stable key before hashing.
2. **Route** `GET /api/runtime/context` (`require_org_identity`, PAT allowed) → `404` for an unknown or
   other-org connection/dossier; the dossier's hand-off only for this connection.
3. **Client** `hosted_client.get_runtime_context(repo_connection_id, dossier_id=None, *, api_url, pat, timeout=10.0)`.
4. **CLI:** `agent-cli context` and `plan-context` gain `--repo-connection-id` / `--dossier-id`; when a
   PAT is configured they call the client, write `repo.repo_profile` to `.sdlc-agent/AGENTS.md` in
   `--repo-path` (ADR 0096 materialization — never committed; add to `.git/info/exclude` as the
   existing materializer does), and include the product sections and blocks in their output. Without a
   PAT they behave as today.
5. **Docs:** `map/05` row for the route and the client; `map/03` native-context flow;
   `docs/status/plugin-packaging.md` only if it lists client calls.

## Evaluation Criteria

1. Scratch script seeding one org, product, two baseline sections, one block with one seam and one
   consumer, a repo profile and a dossier with a hand-off: `GET /api/runtime/context` (PAT) prints a body
   with keys exactly `repo, product, blocks, dossier, context_version`; `product.absent` lists the ten
   missing section numbers.
2. Two consecutive calls → identical `context_version`; after editing one section's text → a different one (print all three).
3. `json.dumps(body)` contains no `"work_kind"` (print the `in` check).
4. A PAT from another org → `404` for the same connection id.
5. Without `dossier_id` → no `dossier` key.
6. `agent-cli plan-context --repo-path <tmp checkout> --repo-connection-id <id>` against the running
   app writes `.sdlc-agent/AGENTS.md` whose content equals the stored repo profile (`diff` exit `0`), and
   `git -C <tmp> status --porcelain` does not list it.
7. `python -c "import ast,sys; t=ast.parse(open('agent_core/hosted_client.py').read()); print(sorted({a.names[0].name.split('.')[0] for a in ast.walk(t) if isinstance(a,(ast.Import,ast.ImportFrom)) and getattr(a,'names',None)}))"`
   shows only standard-library modules.
8. `uv run pytest` count recorded.
