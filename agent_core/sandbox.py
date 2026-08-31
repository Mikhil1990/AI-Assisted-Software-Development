"""Sandboxed test execution for LLM-authored patches (Code Correction / Feature Build).

Known gap this closes (see docs/status/current-implementation.md's connectors table): the
sandbox test runner previously ran the caller-supplied `--test-command` directly in the
live repo checkout with full local privileges and an unbounded runtime — fine for a
solo repo, a real risk once an LLM-authored patch's test command runs untrusted.

Two backends:
- Docker (opt-in, `sandbox.docker_image` in config/local.json or
  AGENT_SANDBOX_DOCKER_IMAGE env): full isolation — network disabled by default,
  memory/CPU capped, repo mounted as the container's only shared filesystem.
- Plain subprocess (default, no Docker dependency): a hard timeout so a hung/runaway
  test can't block a run forever, CPU-time/address-space rlimits, and a
  credential-stripped environment. Weaker than Docker (no real network/filesystem
  isolation on a bare subprocess) but a real improvement over an unbounded direct run,
  and works everywhere without requiring Docker to be installed.
"""

import logging
import os
import subprocess
from pathlib import Path
from typing import List, Optional, Tuple

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT_SECONDS = 1800  # 30 min
DEFAULT_MEMORY = "2g"
DEFAULT_CPUS = "2"
DEFAULT_NETWORK = "none"

# Env vars a test command has no legitimate need for — stripped from the sandboxed
# subprocess/container so a malicious or buggy LLM-authored patch's test run can't
# casually read (and print/log/exfiltrate) API keys or webhook URLs.
_SENSITIVE_ENV_PREFIXES = (
    "ANTHROPIC_",
    "FIREWORKS_",
    "OPENAI_",
    "GH_TOKEN",
    "GITHUB_TOKEN",
    "GITHUB_APP_",
    "SUPABASE_",
    "DATABASE_URL",
    "SLACK_WEBHOOK_URL",
    "CONFLUENCE_",
    "NOTION_",
)


def _is_sensitive_env_key(key: str) -> bool:
    return any(key == prefix or key.startswith(prefix) for prefix in _SENSITIVE_ENV_PREFIXES)


def _sandboxed_env(extra_env: Optional[dict] = None) -> dict:
    """The credential-stripped environment every sandboxed subprocess gets. `extra_env`
    (unit X3 / ADR 0070 §5 — the onboarding clone's injected `GIT_ASKPASS`/secret env vars,
    which are not test-command concerns and so aren't in `_SENSITIVE_ENV_PREFIXES`) is
    merged in *after* stripping, and is itself filtered through the same sensitive-prefix
    check — a caller cannot use `extra_env` to smuggle back a stripped variable."""
    base = {k: v for k, v in os.environ.items() if not _is_sensitive_env_key(k)}
    if extra_env:
        base.update({k: v for k, v in extra_env.items() if not _is_sensitive_env_key(k)})
    return base


def _parse_memory_bytes(memory: str) -> int:
    """Parse a Docker-style memory string ('2g', '512m', '1024k') into bytes."""
    memory = memory.strip().lower()
    multipliers = {"g": 1024**3, "m": 1024**2, "k": 1024}
    for suffix, mult in multipliers.items():
        if memory.endswith(suffix):
            return int(float(memory[:-1]) * mult)
    return int(memory)


def _rlimit_preexec(cpu_seconds: int, memory_bytes: int):
    """Build a preexec_fn applying CPU-time and address-space rlimits — POSIX only,
    best-effort (some sandboxed/containerized dev environments deny setrlimit; a
    failure here must never block the test run itself, only skip the extra limit)."""

    def _apply():
        try:
            import resource

            resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds))
            resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))
        except Exception as e:
            logger.debug(f"Could not apply sandbox rlimits: {e}")

    return _apply


def run_test_command(
    test_command: List[str],
    repo_root: Path,
    docker_image: Optional[str] = None,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    memory: str = DEFAULT_MEMORY,
    cpus: str = DEFAULT_CPUS,
    network: str = DEFAULT_NETWORK,
    extra_env: Optional[dict] = None,
) -> Tuple[int, str, str]:
    """Run `test_command` against `repo_root`, isolated as much as the environment
    allows. Returns (exit_code, stdout, stderr) — exit_code -1 signals a sandbox-level
    failure (timeout, docker unavailable) rather than the test command's own exit code.

    `extra_env` (unit X3 / ADR 0070 §5) merges caller-supplied variables into the
    credential-stripped environment — e.g. the onboarding clone's `GIT_ASKPASS` helper
    path and its secret env var, which the command itself needs but which are not test
    secrets and so aren't in `_SENSITIVE_ENV_PREFIXES`. It is filtered through the same
    stripping check as everything else (`_sandboxed_env`), so it cannot be used to
    reintroduce a stripped variable."""
    if docker_image:
        return _run_in_docker(test_command, repo_root, docker_image, timeout_seconds, memory, cpus, network, extra_env)
    return _run_subprocess(test_command, repo_root, timeout_seconds, memory, extra_env)


def _run_in_docker(
    test_command: List[str],
    repo_root: Path,
    docker_image: str,
    timeout_seconds: int,
    memory: str,
    cpus: str,
    network: str,
    extra_env: Optional[dict] = None,
) -> Tuple[int, str, str]:
    cmd = [
        "docker", "run", "--rm",
        "--network", network,
        "--memory", memory,
        "--cpus", cpus,
        "-v", f"{repo_root}:/workspace",
        "-w", "/workspace",
        docker_image,
    ] + test_command
    logger.info(f"Running sandboxed (Docker, image={docker_image}, network={network}) test command: {' '.join(test_command)}")
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_seconds, env=_sandboxed_env(extra_env))
        return res.returncode, res.stdout, res.stderr
    except subprocess.TimeoutExpired as e:
        return -1, e.stdout or "", (e.stderr or "") + f"\n[sandbox] test command timed out after {timeout_seconds}s"
    except FileNotFoundError:
        return -1, "", "[sandbox] docker_image was configured but the `docker` CLI is not available on PATH."
    except Exception as e:
        return -1, "", f"[sandbox] docker run failed: {e}"


def _run_subprocess(
    test_command: List[str],
    repo_root: Path,
    timeout_seconds: int,
    memory: str,
    extra_env: Optional[dict] = None,
) -> Tuple[int, str, str]:
    logger.info(f"Running sandboxed (subprocess, timeout={timeout_seconds}s) test command: {' '.join(test_command)}")
    preexec_fn = None
    if os.name == "posix":
        preexec_fn = _rlimit_preexec(timeout_seconds, _parse_memory_bytes(memory))
    try:
        res = subprocess.run(
            test_command,
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            env=_sandboxed_env(extra_env),
            preexec_fn=preexec_fn,
        )
        return res.returncode, res.stdout, res.stderr
    except subprocess.TimeoutExpired as e:
        stdout = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        stderr = e.stderr.decode() if isinstance(e.stderr, bytes) else (e.stderr or "")
        return -1, stdout, stderr + f"\n[sandbox] test command timed out after {timeout_seconds}s"
    except Exception as e:
        return -1, "", str(e)
