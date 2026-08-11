---
title: Payment retry outage
files:
  - payments/retry.py
---
# Payment retry outage

Retrying a payment without an idempotency check double-charged customers.
