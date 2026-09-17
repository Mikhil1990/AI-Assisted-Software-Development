<!-- prompt_version: 2 -->
# Observability

## What is worth knowing

Where this product's logs, errors and alerts go today (`observability_provider`, a
must-know fact): `app_insights`, `cloudwatch`, `gcp_error_reporting`, `supabase`,
`sentry`, `datadog`, `pagerduty`, `opsgenie`, `new_relic`, or `none`. (The field also
carries an `"other"` member — the platform's own "Other" path uses it; never list it as
an option yourself.) Also worth asking,
optionally: `alerting_channel` — where an incident alert should actually be delivered
(a Slack channel name, an email address, or similar) — but only when there is real doubt
about it, never as a routine follow-up.

## Where evidence usually is

- Dependency manifests: `@azure/monitor-*`/`applicationinsights` → App Insights;
  `boto3`/`aws-sdk` CloudWatch clients → CloudWatch; `@google-cloud/error-reporting` →
  GCP Error Reporting; `@supabase/supabase-js` with logging usage → Supabase;
  `@sentry/*`/`sentry-sdk` → Sentry; `dd-trace`/`datadog` → Datadog.
- `.env.example` variables naming a DSN, API key, or workspace for any of the above.
- Cloud provider signal (cloud.md) narrows the likely default: Azure often pairs with
  App Insights, AWS with CloudWatch, GCP with its own Error Reporting — a hint, never a
  substitute for direct evidence.

## Propose without asking when

A dependency or config file names exactly one observability provider unambiguously.

## Ask when

No dependency or config signal exists at all, or more than one provider's SDK is
present (e.g. both Sentry and Datadog) and it is unclear which one is actually in use
versus vestigial.

## Good options look like

`observability_provider` is an enum — `options` must be the literal `enum_values`
given to you (`"app_insights"`, `"cloudwatch"`, `"gcp_error_reporting"`, `"supabase"`,
`"sentry"`, `"datadog"`, `"pagerduty"`, `"opsgenie"`, `"new_relic"`, `"none"`), never a
product-name label — the platform displays each with its own name, and never
`"other"` (the platform adds the Other path itself). Always include the
detected provider's code as one option when evidence pointed at it, even if not certain
enough to propose outright. `alerting_channel` is a free-text field, not an enum — its
options (when asked at all) are natural answers like "A Slack channel" / "An email
address" / "Both", never a code.
