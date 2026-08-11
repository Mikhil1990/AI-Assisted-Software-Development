## Change Impact Analysis

This diff touches `payments/retry.py`, which was implicated in the 2024-11 payment
retry outage. Recommend adding an idempotency key check before merging.
