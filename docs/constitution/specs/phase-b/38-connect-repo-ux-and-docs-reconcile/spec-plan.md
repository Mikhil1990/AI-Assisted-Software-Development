# Spec Plan: The connect-repo experience, and the docs that disagree with it

**Phase:** b — Platform & hosted surfaces (historical grouping; phases are retired —
[ADR 0041](../../../../decisions/0041-phases-are-replaced-by-a-flat-catalog-of-independent-units.md))
**Unit:** X1 — first external org connected and running —
[roadmap/unit-catalog.md](../../../../roadmap/unit-catalog.md)
**Stream:** `stakeholder-sync`
**Depends on:** [phase-b/29](../29-provider-agnostic-repo-access/spec-plan.md) / unit X3 —
**hard dependency, built.** The clone path, the `GIT_ASKPASS` injection and the per-provider
credential adapters this flow feeds all come from there; without them an installation id would
have nothing to resolve into. Also [phase-b/10](../10-governance-and-rbac/spec-plan.md) / S1
(admin gates configuration), [phase-b/12](../12-retire-anonymous-local-path/spec-plan.md) / P1
(hosted auth, and the `/auth/callback` precedent this callback follows),
[phase-d/13](../../phase-d/13-onboarding-interview/spec-plan.md) / D6 (the prerequisite
checklist this flow must keep truthful).
**Sibling, and the pattern to follow:** [phase-b/32](../32-guided-connect-experience/spec-plan.md)
/ unit R14 — *the guided connect experience*, built 2026-09-04, for **cloud grants**. Same page,
same persona, same milestone. Its shape is not optional precedent here: two connect flows on one
Settings screen that look nothing alike is its own defect.
**Governing ADRs:**
[ADR 0127](../../../../decisions/0127-repo-access-runs-through-one-vyomgrid-owned-github-app-an-accepted-exception-to-the-credential-free-posture.md)
(**read in full before this spec** — it is this spec's Mode A output) ·
[ADR 0070](../../../../decisions/0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md)
(one clone path, local-first; §4's opt-in is what this makes reachable) ·
[ADR 0082](../../../../decisions/0082-the-connect-flow-is-a-durable-delegable-server-side-record.md)
(the connect-flow shape) ·
[ADR 0032](../../../../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md)
(sole issuer — the callback is a surface, never a second issuer) ·
[ADR 0045](../../../../decisions/0045-the-org-admin-role-gates-configuration-and-is-the-first-substitute-approver.md)
(admin gates configuration mutation) ·
[ADR 0078](../../../../decisions/0078-customer-cloud-access-is-federated-and-credential-free-one-issuer-three-trust-grants.md)
(the posture ADR 0127 §3 deliberately does *not* extend to code — read it so the exception is
implemented as an exception, not copied as a pattern)

**Status:** `built` · 2026-09-14 · unit X1 · tests 669 · all five task files built
([ADR 0127](../../../../decisions/0127-repo-access-runs-through-one-vyomgrid-owned-github-app-an-accepted-exception-to-the-credential-free-posture.md),
VD1–VD7, [ADR 0128](../../../../decisions/0128-the-install-callback-proves-the-installation-belongs-to-the-caller-through-github-user-authorization.md)) — **A** `tasks/01`+`02`
(the App and its id, migration `0051`), **B** `tasks/03` (the flow; first live install 161611809),
**C** `tasks/04`+`05` (local mode announces a missing PAT; help pages describe what shipped), all
2026-09-14. **The spec is built; unit X1 is not achieved** — that needs a real external org to
complete a connection unaided. Still unverified: Postgres run of `0051`; the inline mint clicked in a
browser (verified through its API call only).

---

## Why this spec exists

A real onboarding attempt by someone who is not the author — the X1 case — stalled at
**Settings → Connected repos**. Three separate shipped defects were found in the same walk, and
they share one root: nobody has looked at the repo-connect experience end to end since
local-first was adopted.

1. **The product's own help tells the customer to click a button the product does not render.**
   Both help pages say *"Click **Install GitHub App**"*; the connect form is a dropdown, a URL box
   and a Connect button. Both pages compile into `helpContent.generated.ts` and are served in-app
   at `/app/help` — so the false instruction ships inside the product.
2. **Hosted mode is built everywhere a customer cannot reach.** The route validates
   `execution_mode`, the prerequisite checklist has a hosted branch, and the credential adapter
   mints installation tokens — but the SPA never sends the field and nothing ever produces an
   installation id.
3. **Local mode hands out a command that fails quietly.** `local_onboard_command` omits
   `AGENT_PLATFORM_PAT`; without it `cli/onboard.py` sets `report_over_http = False` and spools.
   The onboard appears to succeed locally while the dashboard stays empty — and the help page's
   troubleshooting table blames the wrong repository.

This spec closes all three, and is the unit that decides whether a customer who is not the author
can connect a repository unaided.

---

## Verified Decisions

**VD1 — A UI-driven hosted install flow is in scope, and we build it in full.**
Not a docs-only correction and not a retreat to local-only. ADR 0127 §1. The rejected branches —
cutting hosted mode, and exposing `execution_mode` without an install flow — are named in the ADR;
neither is available to a task file.

**VD2 — One VyomGrid-owned public GitHub App; we hold its private key.** ADR 0127 §1/§3. The App
is a platform secret pair in `vyomgriddashboardkv`, *not* a per-tenant value. The customer-owned
App path is **not** built here (ADR 0127 § Alternatives rejected); §1's fallback ordering leaves
it possible later, and a task may not pre-build for it.

**VD3 — One-click for GitHub only; the other three providers stay on PAT-via-secret-store.**
ADR 0127 §5. What changes for GitLab / Azure DevOps / Bitbucket is that the form states what each
needs instead of presenting four providers as interchangeable. **Building a wizard for the other
three is out of scope** and a task that reaches for one has misread §5.

**VD4 — The installation id is per connection, with an org-level fallback.**
`repo_connections.github_installation_id`, migration `0051`; `_github_adapter` prefers it and falls
back to `org_runtime_config.github_installation_id` so existing rows are unaffected. ADR 0127 §2.
Refusing a second install, and last-write-wins, are both rejected in the ADR.

**VD5 — The callback is bound to its org by a signed, single-purpose, expiring `state` token**,
minted from the existing `auth.py` primitive family (`create_cloud_template_token` /
`create_cloud_delegation_token` are the pattern), admin-gated, granting no session. ADR 0127 §4.
**Do not invent a new token primitive** and do not reuse the session cookie as the org binding.

**VD6 — Local mode is repaired at all three places the failure can be caught:** the command
carries the export line, the panel can mint a token inline (reusing `TokensSection`'s existing
mint call — not a second implementation), and `agent-cli onboard` warns loudly on stdout when it
is reporting to nothing. The CLI half is what makes the failure self-diagnosing from CI and from
a second machine, and is not droppable as "the SPA already covers it".

**VD7 — The callback proves the installation belongs to the caller, and accepts `update` too**
(decided 2026-09-14, at the start of `tasks/03`). [ADR 0128](../../../../decisions/0128-the-install-callback-proves-the-installation-belongs-to-the-caller-through-github-user-authorization.md).
The `installation_id` in the callback URL is forgeable and our App key mints tokens for any
installation, so the state alone would let one org's admin attach another customer's install. The
App uses OAuth-during-install; the callback swaps the one-time `code` for a user token (used once,
never stored) and requires the id in `GET /user/installations`. `setup_action` `update` is accepted
alongside `install` — this **narrows Review Note 4's fifth rejection** to "neither install nor
update", because rejecting `update` strands the second repository from an already-installed
account. The rejected alternatives (no check, a freshness check, an account-name match) are in the ADR.

---

## Start here

The task files are grouped into **three named sessions**. That grouping is the session unit
(CLAUDE.md §2) — do not silently take more than a group.

| Session | Task files | Why grouped | Migration |
|---|---|---|---|
| **A — the App and its id** | `tasks/01`, `tasks/02` | 01 is real-world registration + secrets and writes almost no code; 02 is the schema it feeds. Neither is verifiable without the other. | `0051` (in `02`) — **the session's one migration** |
| **B — the flow** | `tasks/03` | The callback route, the signed state, and the rebuilt connect form. The heaviest task; it owns one new inbound surface and must not share a session. | none |
| **C — local mode and the record** | `tasks/04`, `tasks/05` | Both are about telling the truth to the same customer at the same moment: the command that failed quietly, and the pages that misdescribed it. | none |

**Session A cannot complete without work outside this repository** (registering the App,
populating two Key Vault secrets). `tasks/01` states that as an evaluation criterion rather than
letting session B discover it.

**Test baseline:** `669 passed` at synthesis. Run
`uv sync --extra dev --extra monitoring && uv run pytest` before the first edit of every session
and report a differing count rather than absorbing it.

---

## Review Notes

These are the regressions that pass a naive reading of the success criteria. Read them now.

1. **A green test suite proves nothing about session A.** Every criterion in `tasks/01` that
   matters is external — an App that exists, two secrets that resolve, a callback URL registered
   against the right host. A task that reports "tests pass" for session A has verified the wrong
   thing; ADR 0127 § Consequences says so and the task file names the real signals.

2. **The org-level fallback must be exercised, not merely written.** `tasks/02`'s
   easy failure is an adapter that prefers the per-connection column and is only ever tested with
   that column set. The row shape that must keep working is the existing one: per-connection
   `NULL`, org-level id present. If that path is not covered by an existing test, say so in the
   log rather than adding one unasked (K7).

3. **"Provider-honest" is not "provider-discouraging".** VD3's intent is that a GitLab admin
   learns what their path needs *before committing*, not that the form makes three providers look
   broken. A connect form that renders GitHub as the real option and the rest as a degraded
   footnote has overshot §5 and misrepresents ADR 0070 §1, which is untouched.

4. **The callback must fail closed on every missing piece.** Absent `state`, expired `state`,
   wrong `purpose`, a caller who is not an admin of the bound org, `setup_action` other than an
   install, and an `installation_id` that is not an integer are six distinct rejections — not one
   generic error. A callback that redirects into Settings with a friendly banner while having
   stored nothing is worse than an error page, because the admin believes they are done.

5. **Do not let the hosted flow quietly become the only documented path.** ADR 0070 §4 keeps
   local-first as the *default posture*, and `tasks/05`'s easy failure is rewriting both help
   pages around the shiny new button. Hosted becomes reachable; it does not become the
   recommendation. The privacy claim in local mode (`Zero Code Sent to Servers`) is the reason
   several customers will choose it and must survive the rewrite intact.

6. **`RuntimeConfigSection.tsx`'s installation-id box must not be left as a second writer.** Once
   `tasks/03` produces ids through the callback, a raw numeric box writing the org-level field is
   a way to silently break a working connection. Decide its fate in `tasks/03` — display-only,
   removed, or clearly labelled as the fallback — and record which.

7. **`helpContent.generated.ts` is generated.** Editing it directly makes the in-app help and the
   source disagree in the opposite direction, which is exactly this spec's opening defect wearing
   a different hat. `tasks/05` edits the `docs/help/*.md` sources and regenerates.
