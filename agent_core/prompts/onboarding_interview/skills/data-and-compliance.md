<!-- prompt_version: 1 -->
# Data & compliance

## What is worth knowing

This topic has no must-know field of its own (there is no `compliance_*` fact in the
v3 ontology) — it exists purely to surface a genuine doubt, never to fill a field.
Worth asking about only when the evidence itself raises a real question: whether the
product handles data under a named regulatory regime (health data, payment data,
personal data subject to GDPR/CCPA), and whether that changes anything about how an
agent should treat this repository (e.g. never log a particular field, never propose a
migration touching a particular table without a human review).

## Where evidence usually is

- A `COMPLIANCE.md`, `SECURITY.md`, or `docs/compliance/` file stating an explicit
  regime (HIPAA, PCI-DSS, GDPR, SOC 2).
- Schema/migration files naming clearly sensitive columns (`ssn`, `date_of_birth`,
  `card_number`, `health_record`) without any such doc — a signal worth asking about
  even with no named regime.
- A README or architecture doc explicitly stating "this handles PII" or similar.

## Propose without asking when

Never propose a compliance-related value automatically — there is no fact_key to
propose it into, and a wrong guess here has real consequences. This topic only ever
asks, never proposes.

## Ask when

Sensitive-looking schema or an explicit compliance document exists and it is not
already clear from prior answers or the product description that this has been
accounted for. If nothing in the evidence raises a compliance question, ask nothing —
this topic should stay silent far more often than it speaks.

## Good options look like

A question with concrete options grounded in what was found, e.g.: "We handle payment
data (PCI-DSS)", "We handle health data (HIPAA)", "We handle personal data under
GDPR/CCPA", "None of these apply" — always paired with "I don't know" (an admin may
genuinely not know this) rather than forcing a guess.
