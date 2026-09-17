<!-- prompt_version: 2 -->
# Ticketing

## What is worth knowing

`ticketing_system` — what tracks this product's tickets and work items:
`azure_devops`, `jira`, `github_issues`, `linear`, or `none`. (The field also carries
an `"other"` member — the platform's own "Other" path uses it; never list it as an
option yourself.) This is a must-know fact:
change-impact and feature-planning read it to know where a work item lives and how to
reference it.

## Where evidence usually is

- `azure-pipelines.yml` or an `.azure/` directory alongside actual work-item references
  in commit messages (`AB#1234`) point at Azure DevOps Boards.
- A `.github/ISSUE_TEMPLATE/` directory, or issue references in commits/PR descriptions
  (`#123` with no other tracker signal), point at GitHub Issues.
- A `.jira` config, Jira ticket references in commit messages (`PROJ-123`), or a
  `atlassian.net` URL anywhere in docs point at Jira.
- A Linear-style reference (`ENG-123`) or a `linear.app` URL points at Linear.

## Propose without asking when

Commit-message or config evidence names exactly one ticketing system unambiguously
across multiple commits (one stray reference is not enough).

## Ask when

No ticket-reference pattern appears in recent commit history or config at all, or two
different reference patterns appear (a migration in progress, or genuinely unclear
which is authoritative).

## Good options look like

`ticketing_system` is an enum — `options` must be the literal `enum_values` given to
you (`"azure_devops"`, `"jira"`, `"github_issues"`, `"linear"`, `"none"`), never a
product-name label, and never `"other"` (the platform adds the Other path itself). Put
the pattern actually observed ("we saw `PROJ-123`-style
references") in the question's `evidence` field, not the option text.
