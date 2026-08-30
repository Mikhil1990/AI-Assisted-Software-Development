# Task 03 — `Dossier.tsx` auto state and the distinct resolution render

**Spec:** [phase-b/17 — Persona Coverage Fallback](../spec-plan.md) · **Unit S6** · **Mode B** · **Stream:** `stakeholder-sync`
**Depends on:** task 01 (`auto_delegations` in `GET /api/dossiers/{id}`) and task 02 (the `patch_data.auto` payload shape). **Blocks:** nothing — last task; flips the spec Status line.

---

## ⚠️ Before you start

1. **Read** the spec plan's **§ Review Notes 2, 10**, **§ Verified Decisions VD5, VD6**, and
   **§ Implementation Plan steps 14–17**. Read [ADR 0038](../../../../../decisions/0038-persona-coverage-falls-back-to-paid-consultant-then-admin-enabled-auto.md)
   §2 consequence 2 — **an auto decision must never render as an individual sign-off.** This task is
   where that consequence is kept or broken.
2. **Record the frontend baseline:** `cd agent_monitoring/frontend && npm ci && npx tsc -b && npx vite build` — clean before you start.
3. **This is a closed-decision task.** The render keys on `approval.patch_data.auto === true`
   (VD5, Review Note 2) — **not** on "resolver is an admin", which is S3's *substitute* case
   (`resolverLabel`, `Dossier.tsx` ~L78). The two must stay visually distinct. The auto toggle is
   **admin-only** and has **no precondition** (VD6).
4. **Read these first:** `agent_monitoring/frontend/src/pages/Dossier.tsx` — `SectionRow`,
   `resolverLabel` (~L78), the `isAdmin` `<select>` block (~L186), the `useOrgMembers` fetch (~L278),
   the `assignedToMe` / `canAct` logic; `agent_monitoring/frontend/src/api.ts::assignDossierPersona`;
   `agent_monitoring/frontend/src/types.ts` — `Dossier`, `Approval`, `OrgMember`, `Me`.
5. **K7:** no new frontend tests are planned (the repo has no component-test harness). If you think
   one is warranted, ask first. The check is `tsc -b && vite build` + the manual walkthrough.
6. **Scope:** `Dossier.tsx`, `api.ts`, `types.ts`, and the four product docs. No backend.

---

## Steps

### 1. `api.ts` + `types.ts`

```
// api.ts
export async function setAutoDelegation(dossierId: string, persona: string, modelRef?: string | null) {
  return postJson(`/api/dossiers/${dossierId}/auto-delegations`, { persona, model_ref: modelRef ?? null });
}
export async function clearAutoDelegation(dossierId: string, persona: string) {
  return del(`/api/dossiers/${dossierId}/auto-delegations/${persona}`);   // match api.ts's DELETE helper name
}
```

```
// types.ts
export interface AutoDelegation { enabled_by: string; enabled_at: string; model_ref: string | null; }
interface Dossier { ...; auto_delegations: Record<string, AutoDelegation>; }

// the patch_data payload task 02 writes onto an auto-resolved approval
export interface AutoDecisionPayload {
  auto: true; enabled_by: string; model: string;
  verdict: "approve" | "reject"; rationale: string; recommended_at: string;
}
interface Approval { ...; patch_data?: string | null; }   // JSON string — parse where used
```

### 2. `SectionRow` — the auto toggle (covered personas, admin only)

`COVERED_AUTO_PERSONAS = ["business_stakeholder", "product_manager", "qa_test_owner"]` (mirror the
backend constant).

- `const autoDeleg = dossier.auto_delegations[section.persona];`
- `const autoEligible = COVERED_AUTO_PERSONAS.includes(section.persona);`
- In the persona row, for an **admin** and an `autoEligible` persona, render an "Auto" checkbox/toggle
  next to the assignee `<select>`:
  - **off → on:** `await setAutoDelegation(dossier.id, section.persona); onAction();`
  - **on → off:** `await clearAutoDelegation(dossier.id, section.persona); onAction();`
- When `autoDeleg` is set, **replace the assignee `<select>`** (or disable it and grey it) with the
  line: **`Auto — enabled by ${memberName(membersById.get(autoDeleg.enabled_by), autoDeleg.enabled_by)}`**.
  A non-admin sees the same line, read-only (no toggle).
- A non-covered persona (`tech_lead`, `domain_expert`) shows no toggle — unchanged from S3.

### 3. `SectionRow` — the auto-resolution render

Extend `resolverLabel` (or add a sibling and branch before it):

```
function resolverLabel(a: Approval, membersById: Map<string, OrgMember>): string {
  if (!a.resolved_by) return "";
  const payload = a.patch_data ? safeParse<AutoDecisionPayload>(a.patch_data) : null;
  const name = memberName(membersById.get(a.resolved_by), a.resolved_by);
  if (payload?.auto === true) {
    const admin = memberName(membersById.get(payload.enabled_by), payload.enabled_by);
    return `Decided by auto — delegated by ${admin} · ${payload.model}`;
  }
  const isSubstitute = membersById.get(a.resolved_by)?.role === "admin" && a.resolved_by !== a.assigned_to;
  return `Resolved by ${name}${isSubstitute ? " (substitute)" : ""}`;
}
```

- Below that line, when `payload?.auto`, render the **rationale** in an expandable/`<details>` block
  labelled "Model recommendation" — ADR 0038 §2: "visible, recorded, and reviewable, not an opaque
  outcome."
- Style the auto line distinctly from both a plain "Resolved by …" and the "(substitute)" case — a
  different icon or a muted "automated" chip. It must be impossible to mistake for a person having
  considered the gate individually (Review Note 2).

### 4. `canAct` is unchanged

An assigned human or an admin can still act on a gate auto has not yet resolved (VD6) — do **not**
disable the Approve/Reject controls just because `autoDeleg` is set. Auto locks no one out.

### 5. Product docs

- [personas.md](../../../../../product/personas.md): add the auto tier — a persona slot can be set to
  auto per feature by an admin; the decision is the admin's, made in advance.
- [approval-model.md](../../../../../product/approval-model.md): an auto-resolved gate carries
  `resolved_by` = the enabling admin and a `patch_data` recommendation payload; it renders distinctly.
- [hitl-decision-model.md](../../../../../product/hitl-decision-model.md): tier 3 of the coverage
  fallback (after assigned human and admin substitute); consultant tier still deferred.
- `map/05-surface-map.md` if the SPA surface list enumerates Dossier controls.

### 6. Close-out

- `docs/status/phase-b-implementation-log.md`: dated entry — steps by number, `tsc -b && vite build`
  output, whether the two-account in-app walkthrough was run (needs a live OIDC deployment — if not,
  say so, as S3 did).
- `docs/status/stakeholder-sync.md`: dated entry — **unit S6 complete**, the S1→S3→S6 chain closed.
- **Flip the spec Status line** to `built · <date> · unit S6` with the one-paragraph summary.
- `specs/README.md`, `CLAUDE.md §8` regenerate on Stop; `unit-catalog.md` S6 prose (move to Built) updated by hand
  from the Status line — do not hand-edit the generated blocks.

---

## Evaluation Criteria

| # | Criterion | Signal |
|---|---|---|
| 1 | Frontend baseline clean before, clean after | `npx tsc -b && npx vite build` output pasted both times |
| 2 | Auto toggle is admin-only, covered personas only | code review: toggle rendered under `isAdmin && COVERED_AUTO_PERSONAS.includes(persona)`; `tech_lead` / `domain_expert` show none |
| 3 | Auto state replaces the assignee control | with `auto_delegations[persona]` set, the `<select>` is gone/disabled and "Auto — enabled by ‹admin›" shows; a non-admin sees the same read-only |
| 4 | Auto resolution renders distinctly | a gate with `patch_data.auto === true` shows "Decided by auto — delegated by ‹admin› · ‹model›" + an expandable rationale, **not** "Resolved by ‹name›" and **not** "(substitute)" |
| 5 | Substitute render still works | a gate resolved by an admin ≠ assignee with **no** `patch_data.auto` still shows "(substitute)" — S3 behaviour intact |
| 6 | Controls not locked out | Approve/Reject still enabled for the assignee / an admin on an unresolved gate that has auto set |
| 7 | Docs reconciled | `personas.md`, `approval-model.md`, `hitl-decision-model.md` diffs; implementation-log + stakeholder-sync entries; spec Status line flipped to `built` |
| 8 | Suite green | `uv run pytest` unchanged from task 02's close; frontend build clean |
