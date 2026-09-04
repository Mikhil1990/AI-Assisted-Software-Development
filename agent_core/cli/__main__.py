"""`python -m agent_core.cli` entry (used by `agent_core.cli.onboard._run_materialize_sandboxed`)."""
import sys

from agent_core.cli._main import main

if __name__ == "__main__":
    sys.exit(main())
