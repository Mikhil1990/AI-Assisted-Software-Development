# VS Code Extension (Thin Client)

> **⚪ Long-term scope — not built.** Written under an earlier framing that predates the
> dashboard-first, persona-routed HITL model. Where this disagrees with
> [`architecture/`](../../architecture/01-introduction-and-goals.md) or
> [`product/`](../../product/hitl-decision-model.md), those win.
> Catalog: [README.md](README.md).


**Goal:** Provide a seamless, IDE-integrated developer experience while completely protecting intellectual property (prompts, knowledge bases, and orchestration logic) in an open-source model.

## What to build

### Core capabilities
- **Thin-Client Architecture** — The extension acts purely as a UI layer. No prompts, API keys, or specialized agent orchestration code reside in the extension codebase.
- **IDE Integrations** — 
  - Gutter decorations highlighting high-impact files (from Change Impact Reports).
  - Sidebar Inbox/Chat for viewing agent reports, accepting/rejecting specs, and interacting with agents.
  - Quick-fix action triggers integrated into VS Code's problem panel.
- **Secure API Communication** — All requests are forwarded to the closed-source secure Agent Gateway using robust JSON payloads over HTTPS/WSS.
- **Auth and Session Manager** — Authenticates developers using OAuth against the tenant's Agent Human Platform instance, managing tokens securely via VS Code's SecretStorage API.

### Inputs required
- Local workspace file trees, active git diffs, open file paths.
- Secure API tokens (via OS keychain/SecretStorage).
- Real-time event notifications from the secure Agent Gateway.

### Outputs produced
- Gutter marks, annotations, and UI diagnostics.
- Rich interactive webviews (for specs, reviews, and decision histories).
- Commands triggered by the user (e.g., "Request Change Impact Analysis", "Generate Fix").

### Integrations
- **Agent Gateway / API** (all core backend processing)
- **Agent Human Platform** (loads tenant operations notifications and approvals inside the IDE)

### Build checklist (short)
- [ ] OAuth integration with VS Code auth provider
- [ ] Secure Gateway client with WebSockets support for live streaming
- [ ] VS Code Webview panels for rich reports (Specs, CIA markdown reports)
- [ ] Gutter annotation and decoration controllers based on impact metrics
- [ ] Command registration for quick-fix and on-demand trigger actions

### Success criteria
The extension can be safely open-sourced to public repositories without exposing any proprietary prompt templates, AI logic, system instructions, or database structures.
