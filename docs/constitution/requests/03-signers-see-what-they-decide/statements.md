# Statements — request 03 (signers see what they decide)

Every owner statement about this request, verbatim. The row format and the gate are in
[../_template/statements.md](../_template/statements.md). Rows 1–4 are the owner's rulings as
written in the prompt that opened this request on 2026-09-25 (given earlier in reviews, verbally).
Rows 5–8 are the four questions the owner did not answer when approving the ADR drafts; the
recommended option was written and is marked `reconstructed — confirm`; the owner confirmed all of them on 2026-09-25 (#10).

| # | date | verbatim | outcome | read-back |
|---|---|---|---|---|
| 1 | 2026-09-25 | "RULE 1 — Sign-off text must help the persona make the decision on THAT gate. A person must never be asked to approve something the screen does not show them, in language they understand." | landed docs/decisions/0212-…#decision §1–§4 | ✓ 2026-09-25 |
| 2 | 2026-09-25 | "RULE 2 — A dossier is about ONE feature. Product-level info may appear on it only as clearly-labeled augmentation (its own heading / provenance), never merged or unlabeled. The §12 \"Business terms\" card must lead with the terms THIS feature's dispatch/spec actually uses — the full product glossary stays on the Product page." | landed docs/decisions/0213-…#decision §1–§3 (supersedes 0187 §1's §12 row) | ✓ 2026-09-25 |
| 3 | 2026-09-25 | "RULE 3 — What a signer sees must reflect current knowledge (things learned/understood so far on the request), not a stale snapshot frozen at gate-open." | landed docs/decisions/0214-…#decision §1–§5 | ✓ 2026-09-25 |
| 4 | 2026-09-25 | "Do not skip any persona sign-off surface. Do not implement render-time summarisation. Do not write feature content back into product baselines." | landed docs/decisions/0212-…#decision §1 (every gate listed), §2; 0213-…#decision §3; 0214-…#decision §2 | ✓ 2026-09-25 |
| 5 | 2026-09-25 | reconstructed — confirm: an artifact-less gate cannot be approved (server 409); Send back / Reject stay available (recommended option, taken when the owner approved the drafts without answering) | landed docs/decisions/0212-…#decision §3 | ✓ 2026-09-25 |
| 6 | 2026-09-25 | reconstructed — confirm: when the artifact moves under a live gate, the gate stays, leads with "changed since vN → vM", and a stale approve is refused — not withdrawn and reopened like ADR 0168 (recommended option) | landed docs/decisions/0214-…#decision §3 | ✓ 2026-09-25 |
| 7 | 2026-09-25 | reconstructed — confirm: "dispatch" means the intake request — the open-dossier persona call writes the intake terms layer — not a literal glossary match on the LLM-free level-1 dispatch (recommended option) | landed docs/decisions/0213-…#decision §2 | ✓ 2026-09-25 |
| 8 | 2026-09-25 | reconstructed — confirm: RICE stays closing-only (ADR 0192); only the product §01 block on the intake card gains a product heading (recommended option) | landed docs/decisions/0213-…#decision (Amends 0192 §3) | ✓ 2026-09-25 |
| 9 | 2026-09-25 | "i am allowing you to do all things which is rrequired for this" | landed session permission to write request 03, the unit catalog rows and the wedge line | ✓ 2026-09-25 |
| 10 | 2026-09-25 | "all tick yes" — reply to the read-back of rows #1–#9 | landed docs/constitution/requests/03-signers-see-what-they-decide/statements.md#1–#9 (✓) | ✓ 2026-09-25 |
| 11 | 2026-09-25 | "I open a feature's request and, at every sign-off, I see what I'm being asked to decide — about this feature, in words I understand, as it stands now — and I can't approve anything the screen doesn't show me." | landed docs/constitution/requests/03-signers-see-what-they-decide/request.md § Scenario | ✓ 2026-09-25 |
| 12 | 2026-09-25 | "all tick yes" — reply to the decider read-back of Shown on, Walk and contract rows C1–C9 | landed docs/constitution/requests/03-signers-see-what-they-decide/request.md § Scenario (Shown on, Walk) and contract.md § Decisions C1–C9 | ✓ 2026-09-25 |
