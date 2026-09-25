#!/usr/bin/env python3
"""Drains `.audit/queue/`: for each queued job, runs the named `.skills/<skill>/SKILL.md`
against this repo and writes `.audit/<date>-<skill>.md`.

Design (mirrors this repo's own `agent_core/audit.py` split, ADR 0006 — a deterministic
pass computes structure, the LLM narrates judgment, never blended): a SKILL.md is a
markdown checklist whose fenced ```bash blocks are the deterministic evidence-gathering
step. This worker executes exactly those blocks (nothing else — never an arbitrary
shell), concatenates their output, and hands the transcript plus the skill's own
instructions to the model named in the skill's frontmatter for narration. The model
never runs a command itself; it only sees what already ran.

One job at a time (`.skills/README.md`'s "Concurrency 1 per repo" rule — the graph DB
and bridge index are single-writer). Run directly (the Stop hook backgrounds one call
per session) or from cron for the scheduled tiers.
"""
import glob
import json
import os
import re
import subprocess
import sys
import time
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUEUE_DIR = os.path.join(ROOT, ".audit", "queue")
LOCK_PATH = os.path.join(ROOT, ".audit", ".worker.lock")
LOG_PATH = os.path.join(ROOT, ".audit", "worker-errors.log")

sys.path.insert(0, ROOT)

MODEL_IDS = {
    "DeepSeek-V4-Flash-0731": "accounts/fireworks/models/deepseek-v4-flash-0731",
    "DeepSeek-V4-Pro-0813": "accounts/fireworks/models/deepseek-v4-pro-0813",
    "GLM-5.3": "accounts/fireworks/models/glm-5p3",
    "GLM-5.3-Flash": "accounts/fireworks/models/glm-5p3-flash",
}

# Read-only allowlist (`.skills/README.md`'s command-allowlist rule). A SKILL.md block
# outside this list is skipped, not run — these files are trusted content this lane
# authored, but the check stays cheap insurance against a future edit adding a mutation.
DENY_PATTERNS = re.compile(
    r"\brm\b|\bmv\b|\bcp\b|>>?[^=]|\bsed\s+-i|\bgit\s+(commit|push|checkout|reset|clean|branch\s+-D)|"
    r"\bnpm\s+install|\buv\s+add|\bpip\s+install|\bchmod\b|\bchown\b"
)
MAX_OUTPUT_CHARS = 20_000
COMMAND_TIMEOUT = 60


def _load_llm_config(model_id: str):
    from agent_core.models.client import LLMConfig

    cfg_path = os.path.join(ROOT, "config", "local.json")
    with open(cfg_path) as fh:
        data = json.load(fh)["llm"]
    return LLMConfig(
        provider="fireworks",
        api_url=data["api_url"],
        api_key=data["api_key"],
        model=model_id,
        max_tokens=4000,
        temperature=0.2,
        # Narration of transcripts that already ran — ADR 0156's class-B rationale
        # ("narrates already-computed deterministic findings"), so the measured
        # near-zero-reasoning tier, never the model's unnamed unset default.
        reasoning_effort="low",
    )


def _parse_frontmatter(skill_md: str):
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", skill_md, re.DOTALL)
    if not m:
        return {}, skill_md
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    return meta, m.group(2)


def _extract_bash_blocks(body: str):
    return re.findall(r"```bash\n(.*?)```", body, re.DOTALL)


def _run_block(block: str) -> str:
    lines = [l for l in block.splitlines() if l.strip() and not l.strip().startswith("#")]
    out = []
    for line in lines:
        if DENY_PATTERNS.search(line):
            out.append("$ %s\n[skipped: outside read-only allowlist]" % line)
            continue
        try:
            proc = subprocess.run(
                line, shell=True, cwd=ROOT, capture_output=True, text=True,
                timeout=COMMAND_TIMEOUT,
            )
            text = (proc.stdout or "") + (proc.stderr or "")
        except Exception as exc:
            text = "[error running command: %s]" % exc
        if len(text) > MAX_OUTPUT_CHARS:
            text = text[:MAX_OUTPUT_CHARS] + "\n...[truncated]"
        out.append("$ %s\n%s" % (line, text.strip()))
    return "\n\n".join(out)


def _run_job(job: dict) -> str:
    skill = job["skill"]
    skill_path = os.path.join(ROOT, ".skills", skill, "SKILL.md")
    with open(skill_path) as fh:
        meta, body = _parse_frontmatter(fh.read())

    model_label = meta.get("model", "DeepSeek-V4-Flash-0731").split(" or ")[0].strip()
    model_id = MODEL_IDS.get(model_label, MODEL_IDS["DeepSeek-V4-Flash-0731"])

    evidence_parts = []
    for block in _extract_bash_blocks(body):
        evidence_parts.append(_run_block(block))
    evidence = "\n\n---\n\n".join(evidence_parts) or "(no bash blocks in this skill)"

    from agent_core.models.client import UnifiedLLMClient

    client = UnifiedLLMClient(_load_llm_config(model_id))
    system_prompt = (
        "You are running one audit skill from this repo's `.skills/` lane "
        "(`.skills/README.md` binds you). Follow the skill's instructions below using "
        "ONLY the command output already captured under 'Captured evidence' — you cannot "
        "run commands yourself. Never claim to have executed something not shown. Every "
        "finding must cite an exact path:line from the evidence. Report only: never "
        "propose editing generated blocks, dated ledger entries, or tests, and never "
        "suggest a commit.\n\n" + body
    )
    user_content = (
        "Scope: commit %s, %s.\n\nCaptured evidence:\n\n%s"
        % (job.get("commit", "?"), job.get("scope", "?"), evidence)
    )
    return client.call(system_prompt, user_content)


def main() -> int:
    os.makedirs(QUEUE_DIR, exist_ok=True)
    try:
        lock_fd = os.open(LOCK_PATH, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return 0  # another worker is already draining (concurrency 1 per repo)
    try:
        for job_path in sorted(glob.glob(os.path.join(QUEUE_DIR, "*.json"))):
            with open(job_path) as fh:
                job = json.load(fh)
            try:
                report = _run_job(job)
                out_path = os.path.join(
                    ROOT, ".audit", "%s-%s.md" % (date.today().isoformat(), job["skill"])
                )
                with open(out_path, "w") as fh:
                    fh.write(report)
                os.remove(job_path)
            except Exception as exc:
                with open(LOG_PATH, "a") as fh:
                    fh.write("%s\t%s\t%s\n" % (time.time(), job_path, exc))
    finally:
        os.close(lock_fd)
        os.remove(LOCK_PATH)
    return 0


if __name__ == "__main__":
    sys.exit(main())
