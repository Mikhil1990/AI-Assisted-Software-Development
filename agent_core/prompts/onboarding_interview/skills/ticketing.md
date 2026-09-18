<!-- prompt_version: 4 -->
# Ticketing

`ticketing_system` — what tracks this product's work items. Change-impact and
feature-planning read it to know where a ticket lives and how to reference it.

## Signals, and what each is worth

- **`docs`** — a contributing or process document naming the tracker, a link to
  `atlassian.net` / `linear.app` / `dev.azure.com` / a GitHub issues URL, or ticket
  references in the prose (`PROJ-123`, `AB#1234`, `ENG-123`). The proposable signal.
- **The remote URL's host** and **`config_file_names`** — a `dev.azure.com` remote or
  `azure-pipelines.yml` leans Azure DevOps Boards; a `github.com` remote leans GitHub
  Issues. Weak: teams routinely run pipelines in one place and tickets in another.

You cannot see commit messages or git history, and dot-paths like
`.github/ISSUE_TEMPLATE/` or `.jira` are excluded from everything you are given — never
write that no ticket references appear in the commits.

## Propose vs ask

Propose when a document names the tracker, or carries tracker URLs or ticket references
of exactly one shape. Otherwise ask, leading with whatever the remote host leans
towards. Put the observed evidence in `evidence`, not in the option text.
