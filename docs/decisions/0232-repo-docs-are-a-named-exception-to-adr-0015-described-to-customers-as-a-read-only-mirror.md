# 0232. Repo docs are a named exception to ADR 0015, described to customers as a read-only mirror

**Status:** Accepted — owner rulings 2026-09-30 (discovery session, docs lane, stream `agent-context`); nothing built — unit U41
**Date:** 2026-09-30
**Request:** [05](../constitution/requests/05-product-brain-and-repo-docs-from-code/request.md)
**Amends:** [ADR 0015](0015-hosted-app-never-executes-read-only-per-run-cache.md) (a further named
exception, alongside [ADR 0075](0075-the-documentation-mirror-holds-a-durable-verbatim-copy-of-customer-docs-a-named-exception-to-adr-0015.md)
and [ADR 0193](0193-the-per-connection-clone-cache-git-objects-may-rest-for-24-hours-an-adr-0015-amendment.md)).
**Answers:** [ADR 0135](0135-the-product-description-is-derived-from-product-scoped-stored-inputs-not-from-one-repositorys-clone.md)
§4 ("storing a map summary hosted-side … may be argued later, in its own ADR, on evidence that the
derived text actually got worse").

## Context

ADR 0015 keeps customer source off our servers at rest; ADR 0135 §4 dropped the code-map summary
from the brain's input and invited its own ADR if the text got worse without it. It did: with nothing
from the code, §12 signed a false EventSink claim (request `422e003c`). The repo docs (ADR 0231) are
documents we write about the code, and they must be kept to be read later — at an admin's
"Re-run understanding" click no clone exists.

## Decision

1. **The repo docs and their link index are stored durably on our servers**, per repo connection,
   tenant-scoped. This is a named exception to ADR 0015, of the same kind as the doc mirror's.
2. **What may be stored:** text we write about the code, and short cited identifiers — file paths,
   symbol, route and table names — that the links need. **Never** copied source code, config values,
   or anything secret-bearing.
3. **Deleted with the connection**, in the same transaction, as ADR 0075 §4 requires of the mirror.
4. **Customer-facing wording:** we keep a read-only mirror of the repository's docs and our own
   documentation of its code. The help pages say so in those terms.

## Rejected

- *No stored code knowledge* (ADR 0135 §4 as it stood): produced the EventSink failure.
- *Store the full codebase map hosted*: more than the links need, and closer to holding source.

## Consequences

- One migration in unit U41 (its spec decides the table shape).
- `docs/help/onboarding.md` (security) needs the wording in §4 when U41 ships.
