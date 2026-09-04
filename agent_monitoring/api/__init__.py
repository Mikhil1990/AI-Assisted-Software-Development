"""HTTP surface for the monitoring/HITL backend.

Split into a package per ADR 0088 - `agent_monitoring.api` stays the import path and
`create_app` stays importable from it. `_helpers` carries the module-level helpers,
Pydantic bodies and constants; `_app` carries the application factory.

The whole previous module surface is re-exported here - including the underscore-prefixed
helpers the CLI and tests reach for - so every existing `from agent_monitoring.api import
<name>` keeps resolving (ADR 0088 point 1). Code that *patches* a helper must still name
the module that owns it (`agent_monitoring.api._helpers`); a re-export is not the name the
caller looks up.
"""

from agent_monitoring.api import _helpers as _helpers
from agent_monitoring.api._app import create_app  # noqa: F401

globals().update({_k: _v for _k, _v in vars(_helpers).items() if not _k.startswith("__")})

__all__ = [_n for _n in globals() if not _n.startswith("_")]
