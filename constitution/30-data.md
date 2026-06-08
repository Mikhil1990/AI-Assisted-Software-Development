# Data Constitution

Activate when persistence/data access changes.

## Objective

Clarify storage behavior and data correctness.

---

## Data Touch Type

Determine:

- read only
- write
- schema change
- migration
- cache interaction
- analytics access

---

## Storage Fit

Ask:

- existing datastore?
- reuse existing schema?
- new entity?
- extension?

Never default to new datastore.

---

## Query Pattern

Clarify:

- point lookup
- range query
- aggregation
- joins
- full text
- bulk scan

---

## Scale

If relevant:

ask:

- expected volume?
- read/write ratio?
- growth expectation?

---

## Consistency

Clarify:

- strong consistency?
- eventual acceptable?
- stale reads okay?

---

## Sensitive Data

Ask if relevant:

- PII?
- encryption?
- audit?
- retention?
- deletion constraints?

---

## Migration

If schema changes:

ask:

- live migration?
- downtime acceptable?
- backfill required?