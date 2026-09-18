<!-- prompt_version: 4 -->
# Cloud

`cloud_provider` — where this product is hosted. It writes straight through to this
org's runtime routing config.

## Signals, and what each is worth

- **`docs`** — a deployment, infrastructure or architecture document naming the
  provider, or a link to `portal.azure.com` / `console.aws.amazon.com` /
  `console.cloud.google.com`. The only signal strong enough to propose on.
- **`folders`** — `terraform/`, `infra/`, `deploy/`, `bicep/`, `k8s/`, `charts/` show
  infrastructure-as-code exists and name the *tool*. **A tool is not a cloud** —
  Terraform and Kubernetes run on all three.
- **`config_file_names`** — `azure-pipelines.yml` leans Azure; the others lean nowhere.
  Where a pipeline runs is not where the product is hosted.

You cannot read any `.tf`, `.bicep` or environment file, so provider-shaped variable
names are invisible — never conclude from their absence.

## Propose vs ask

Propose only when a document names one provider as where this runs today. Otherwise ask
— including when IaC folders exist but nothing names the target, which is the common
case. Lead the options with whatever the folders or CI name lean towards, and say why in
`evidence`.
