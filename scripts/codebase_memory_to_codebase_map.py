#!/usr/bin/env python3
"""CLI shim — the projector logic now lives in agent_core/context/codebase_map_project.py
(relocated per ADR 0056 §5 so `agent-cli onboard-repo` runs from a no-checkout install).
Kept for human / CI use: `python scripts/codebase_memory_to_codebase_map.py <repo> -o <out>`."""
import sys

from agent_core.context.codebase_map_project import main

if __name__ == "__main__":
    sys.exit(main())
