"""Observability connector family (ADR 0068, spec phase-3/06 unit A6) — push-triggered,
pull-enriched, never polled. `query_observability` is the frozen dispatch entry point; no
per-provider adapter is imported at package-init time, so importing this package never
requires any provider SDK to be installed.
"""

from agent_core.integrations.observability.base import (
    ErrorEvent,
    LogWindow,
    ObservabilitySignal,
    query_observability,
)

__all__ = ["ErrorEvent", "LogWindow", "ObservabilitySignal", "query_observability"]
