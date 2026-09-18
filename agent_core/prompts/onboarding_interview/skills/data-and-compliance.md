<!-- prompt_version: 4 -->
# Data & compliance

No must-know field of its own — there is no `compliance_*` fact in the ontology. This
topic exists purely to surface a genuine doubt: whether the product handles data under a
named regulatory regime, and whether that should change how an agent treats this
repository (never log a particular field, never propose a migration touching a
particular table without human review).

**It never proposes.** There is no key to propose into, and a wrong guess here has real
consequences.

## Signals, and what each is worth

Only `docs` — which does include a root `COMPLIANCE.md` or `SECURITY.md` and everything
under `docs/compliance/`:

- a document naming an explicit regime (HIPAA, PCI-DSS, GDPR, SOC 2)
- a data-model, privacy or architecture document describing clearly sensitive data
  (patient records, card numbers, national identifiers) without naming a regime — worth
  raising even so
- any document stating "this handles PII" or similar

You cannot see schema or migration files, so column names are invisible — never write
that the schema does or does not contain a sensitive column.

## Ask when

Sensitive-looking data or an explicit compliance document appears, and prior answers or
the product description do not already account for it. If nothing raises a compliance
question, say nothing — this topic should stay silent far more often than it speaks.

Options are grounded in what was found: "We handle payment data (PCI-DSS)", "We handle
health data (HIPAA)", "We handle personal data under GDPR/CCPA", "None of these apply".
