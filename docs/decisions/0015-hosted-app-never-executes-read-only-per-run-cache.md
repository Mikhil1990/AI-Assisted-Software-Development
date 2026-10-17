# 0015. Custody: the hosted app reads customer code in a per-run clone and never runs it; it stores what the job needs

**Status:** Accepted — rewritten in place 2026-10-18 (owner ruling: keep what the job needs; no cancel-only ADRs). The 2026-08-23 text (customer-VPC cache pod, "never holds a copy of customer source") is in git history; it described a shape that was never built.
**Date:** 2026-08-23
**Rewritten:** 2026-10-18
**Folds in:** [ADR 0075](0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md) (docs mirror), [ADR 0232](0232-repo-docs-are-a-named-exception-to-adr-0015-described-to-customers-as-a-read-only-mirror.md) (repo docs), [ADR 0149](0149-there-is-no-company-mode-the-server-does-all-reading-and-non-code-work-claude-code-writes-code-and-only-submits.md) (servers read), [ADR 0153](0153-our-servers-never-change-or-run-a-customers-code-the-github-app-reads-and-comments-only.md) (servers never change or run code). [ADR 0193](0193-the-per-connection-clone-cache-git-objects-may-rest-for-24-hours-an-adr-0015-amendment.md) (24-hour git-object cache) stays: it is one of the things we store because the job needs it (item 3).

## Decision

1. **Reading runs on our servers, in a per-run clone.** Onboarding, re-read, push re-index and every non-code job
   work in a throwaway checkout made with the read access the customer granted. The checkout is deleted when the
   job ends, also when the job raises. No working tree rests between jobs. The checkout is cloned from a
   per-connection git object store when one is fresh (item 3), else from the remote.
2. **Our servers never run or change customer code.** No build, no test command, no patch, no merge ([ADR 0153](0153-our-servers-never-change-or-run-a-customers-code-the-github-app-reads-and-comments-only.md)).
   Code is written by a developer's Claude Code against their own checkout.
3. **We store what the product needs to do its job, and we say so.** Stored, per repo connection, tenant-scoped and deleted with the connection:
   - the docs mirror: customer documentation files, verbatim ([ADR 0075](0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md));
   - the repo docs and their link index: text we write about the code, with short cited identifiers — file paths, symbol, route and table names ([ADR 0232](0232-repo-docs-are-a-named-exception-to-adr-0015-described-to-customers-as-a-read-only-mirror.md));
   - a per-connection git object store (objects only, no working tree, no credential) for up to 24 hours, so jobs clone fast ([ADR 0193](0193-the-per-connection-clone-cache-git-objects-may-rest-for-24-hours-an-adr-0015-amendment.md));
   - the product brain, answers, sign-offs and run records.
4. **Whatever else a feature needs from the code may be stored, if the feature needs it.** There is no "never stored" rule and no blanket "no source text" rule; help and architecture pages must not promise one.
   The limits that stay are fixed and never relaxed: **no credential or secret, no config values, no `.env`-class file**, and nothing is kept past
   disconnect. A feature that wants to store more than item 3 names what and why in its spec; the customer-facing wording
   ([onboarding.md](../help/onboarding.md)) is updated in the same change.
5. **The codebase map is built per run.** It is not stored hosted-side; the repo docs' link index carries the identifiers the product needs afterwards ([ADR 0135](0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md) §4, answered by 0232).

## Rejected

- *Customer-VPC cache pod as the default.* Never built; every job runs on our servers.
- *Full server-side clone-and-execute.* We would hold credentials and run customer code.

## Consequences

- Help and architecture pages say what is kept: docs, our own documentation, and a git object store for up to 24 hours. They must not say "we store nothing from your code".
