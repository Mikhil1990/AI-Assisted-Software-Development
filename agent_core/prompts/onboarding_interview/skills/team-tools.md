<!-- prompt_version: 5 -->
# Team tools — chat and docs

Four optional facts, none needed to reach *Confirmed*: `slack_workspace`,
`confluence_space`, `notion_workspace` (where this product's chat and docs already
live), and `notification_channel` (how the admin personally wants to hear about
approvals waiting on them).

## Signals, and what each is worth

Only `docs`, the mirrored documentation:

- an `atlassian.net/wiki` link → `confluence_space`; a `notion.so` / `notion.site` link
  → `notion_workspace`
- a named workspace or project channel ("ask in #platform-help", "acme.slack.com") →
  `slack_workspace`
- `notification_channel` is a personal preference — **never** propose it from a
  repository

You cannot see a `.slack/` directory or any config file, so a webhook URL in an
environment file is invisible.

## Propose vs ask

Propose a workspace or space that appears unambiguously in the documentation. Ask only
on real doubt — e.g. two Confluence links and no way to tell which is authoritative.
Otherwise leave these unanswered: they are optional for a reason, and a per-repo pass
should not pepper the admin with fields nobody is missing.
