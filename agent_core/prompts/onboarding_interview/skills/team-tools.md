<!-- prompt_version: 3 -->
# Team tools — chat and docs

## What is worth knowing

Four optional facts, none required to reach *Confirmed*, each proposed only when
evidence exists and asked only when there's a real doubt worth raising:
`slack_workspace` (where notifications should post, if anywhere), `notification_channel`
(email / Slack / in-app only — how the admin personally wants to be told about
approvals waiting on them), `confluence_space`, and `notion_workspace` (where this
product's documentation, if any, already lives).

## Where evidence usually is

- A `.slack/` config, a webhook URL in `.env.example` naming `hooks.slack.com`, or a
  documentation mention of a Slack channel for this project → `slack_workspace`.
- A link in any mirrored document to an `atlassian.net/wiki` URL → `confluence_space`; a link
  to a `notion.so` or `notion.site` URL → `notion_workspace`.
- `notification_channel` is a personal preference, never detectable from a repository —
  never propose a value for it from repo evidence.

## Propose without asking when

A Slack/Confluence/Notion URL or workspace name appears unambiguously in the documentation or
config — propose it, still asking the admin to confirm since these are optional,
low-confidence, easy-to-get-wrong fields.

## Ask when

There is a real doubt: e.g. more than one Confluence/Notion link appears and it's
unclear which is authoritative for this product. Otherwise, leave these four
unanswered rather than asking a low-value question — they are optional for a reason
(ADR 0140 §1), and a per-repo pass should not pepper the admin with fields nobody is
missing.

## Good options look like

`slack_workspace`/`confluence_space`/`notion_workspace` are free text — options (when
asked at all) are the candidate names actually found in evidence. `notification_channel`
is an enum: `options` must be its literal `enum_values` (`"email"`, `"slack"`,
`"in_app_only"`), never a label — the platform displays each with its own name — and
never `"other"` (the field carries one for the platform's own Other path; do not list
it).
