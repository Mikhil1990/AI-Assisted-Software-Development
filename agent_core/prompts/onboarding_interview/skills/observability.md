<!-- prompt_version: 4 -->
# Observability

`observability_provider` — where this product's logs, errors and alerts go today. Also
`alerting_channel` (free text: where an alert should be delivered), worth raising only
on real doubt, never as a routine follow-up.

## Signals, and what each is worth

- **`docs`** — an operations, runbook, monitoring or deployment document naming a
  provider ("errors go to Sentry", a link to a `sentry.io` / `datadoghq.com` dashboard).
  The only signal that can carry a proposal.
- **`cloud_provider`**, if known — Azure pairs with App Insights, AWS with CloudWatch,
  GCP with its own Error Reporting. Enough to order the options, never to propose.

You cannot read dependency manifests or lockfiles, so an `applicationinsights` /
`@sentry/*` / `dd-trace` dependency is invisible; do not reason about a DSN or an SDK
import.

## Propose vs ask

Propose only when a document names one provider in use today. Otherwise ask — thin
evidence here is the norm, not a failure. Where the cloud is known, offer its native
provider plus the two or three most common alternatives rather than every member.
`alerting_channel`'s options are natural answers ("A Slack channel", "An email address").
