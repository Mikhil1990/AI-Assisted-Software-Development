# R14 · tasks/02 — The delegated cloud step

## ⚠️ Before you start

- `tasks/01` must be done: the pre-flight answer is what routes a customer here.
- Read [ADR 0082](../../../../../decisions/0082-the-connect-flow-is-a-durable-delegable-server-side-record.md)
  §3 in full, [ADR 0032](../../../../../decisions/0032-all-surfaces-authenticate-through-the-hosted-app.md),
  and this spec's [§Review Notes](../spec-plan.md#review-notes) 3, 7, 8.
- **This is the unit's only new security surface, and the first capability in the product that is not
  an org session.** It exists because requiring the delegate to become an org member puts a full
  signup plus an admin grant in front of a five-minute task, and leaves a contractor holding standing
  access to an org's approvals and runs long after they pasted back an ARN. That reasoning only holds
  if the capability is *genuinely* narrow — which makes the enforcement criteria below the point of
  the task, not paperwork around it.
- The capability list in ADR 0082 §3 is **closed and exhaustive**. If the implementation seems to need
  one more permission, that is a signal to stop and raise it, not to widen the list.
- The hosted app remains the sole issuer (ADR 0032). This narrows *reach*; it is not a new identity
  provider and not an OIDC subject.
- K7: ask before adding tests. A scope-enforcement matrix is the natural verification here — agree it
  up front.

## Steps

1. **Issue the capability.** An admin-only route mints a signed, single-purpose, expiring token for
   one `(org, cloud)` grant. Reuse the repo's existing signing primitive rather than introducing a
   second scheme; if none fits, say so in the log and keep it minimal and standard.

2. **Enforce server-side, on every route.** The capability authorizes exactly: read this grant, read
   this grant's template (including the signed URL of ADR 0084), submit this grant's paste-back
   values, and run this grant's validate. Every other route — org read, members, repos, runs,
   approvals, other grants, scope changes, grant deletion — refuses it. Enforcement is a server-side
   check on the request, not a client that hides controls.

3. **Attribute actions to the link.** Paste-back and validate performed under a capability record the
   capability as the actor, not the admin who issued it. R13's stored evidence has an actor field;
   this is what fills it for delegated flows.

4. **The wait state, on the grant row.** Who it was sent to, when it was issued, whether it has been
   opened, when it expires. Derived from the row like every other step (VD1), so the admin sees it
   from any device. A hand-off you cannot observe is indistinguishable from one that was ignored, and
   that ambiguity is most of what makes enterprise onboarding stall.

5. **Revocation and expiry.** The issuing admin revokes at any time, immediately. An expired or
   revoked link explains itself and offers nothing else — no login prompt, no signup funnel, no
   partial view of the org.

6. **The delegate's view.** The same plain-language flow and the same artifact as `tasks/01`, with the
   pre-flight step skipped (they were chosen precisely because they have the access) and everything
   outside the grant absent. Re-issuing a link does **not** re-mint the grant's audience.

7. Reconcile [`map/05-surface-map.md`](../../../../product/map/05-surface-map.md) with the new
   routes and their auth model, [`map/02-module-graph.md`](../../../../product/map/02-module-graph.md)
   if a module edge changed, and `docs/help/onboarding.md` with the delegated path — a customer needs
   to be told this option exists.

## Evaluation Criteria

1. **The refusal matrix.** With a valid capability for `(orgA, aws)`, call: the org read route, the
   members route, the repos route, the runs route, the approvals route, the grant-list route, the
   `(orgA, gcp)` grant routes, the `(orgB, aws)` grant routes, the scope-change path, and grant
   `DELETE`. **Every one returns 401/403.** Show the status code for each — this criterion is the
   task.
2. The four permitted operations succeed under the capability: read this grant, read its template,
   submit paste-back, run validate. Show all four.
3. An expired capability returns 401/403 on all four permitted operations. Show one.
4. A revoked capability returns 401/403 within the same request cycle as the revocation — no cached
   allow.
5. Tampering with any character of the token yields 401/403.
6. Two capabilities issued for two different grants are not derivable from one another, and neither
   works against the other's grant.
7. The capability does not create, and cannot be exchanged for, an org session — assert no session
   cookie is set on any capability request.
8. A paste-back performed under a capability stores the capability as actor; one performed by the
   admin stores the admin. Show both rows.
9. Issuing and re-issuing leave `audience` and `external_id` unchanged on the grant. Show the row
   across both operations.
10. The wait state is readable from a fresh `GET` by the admin on a different session — recipient,
    issued-at, opened-or-not, expiry.
11. An expired-link page contains no org data, no member data and no login funnel. Assert on the
    response body.
12. `uv run pytest` — count before and after. `npx tsc -b && npm run build` exits 0.
13. The log names anything not verified — in particular whether the delegated flow was walked
    end-to-end in a browser by a second person, which the criteria above do **not** prove.

## Out of scope for this task

The evidence panel (`tasks/03`), any capability broader than the closed list in ADR 0082 §3, inviting
the delegate as an org member, the LLM assistant (R15), scope editing on an active grant.
