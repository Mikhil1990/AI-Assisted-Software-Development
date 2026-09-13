"""Single enqueue path for every webhook handler (unit R3 / ADR 0059, unit R1 / ADR 0060).

A webhook handler's synchronous responsibilities are exactly: authenticate, parse,
filter, resolve the tenant from payload fields only, and make one enqueue call. Every
external API fetch and every database query or write beyond the queue insert happens in
the dispatched `agent-cli` worker, never in the request path — otherwise a slow upstream
holds the function invocation open past the sender's delivery timeout and it retries.

Where the job goes is a seam (ADR 0060):

- **Catcher standalone in a customer's cloud** — `AGENT_PLATFORM_API_URL` and
  `AGENT_PLATFORM_PAT` are set. The enqueue is one authenticated `POST /api/jobs` to the
  hosted API; the function holds no database and no queue. The job lands in the PAT's
  org — `org_id` (including the `WEBHOOK_FANOUT_ORG` sentinel) is not sent, and
  cross-org identity stays unit P7's problem, exactly as ADR 0026 left it.
- **Catcher co-located with the platform on our own infra** — those vars are unset. The
  enqueue is a direct `orchestrator.enqueue_job` monitoring-DB write, honouring `org_id`.

Track C / A1 / A2 handlers use this helper too rather than re-deriving the contract.
"""

import logging
import os

logger = logging.getLogger("agent_serverless._webhook_queue")

# Reserved org id for the one case (GitHub push) where the real org(s) are not knowable
# before the worker's `repo_connections` lookup. It only ever labels the outer fan-out
# job on the local-enqueue path; on the hosted path the job carries the PAT's org and
# every reindex job the worker then enqueues carries the real `org_id` regardless.
WEBHOOK_FANOUT_ORG = "_webhook"


def enqueue_webhook_job(action: str, argv: list, *, org_id: str) -> str:
    """Enqueue one job from a webhook handler with payload-derived identifiers only.

    `argv` is the exact CLI args that would follow `agent-cli <action>` — passed through
    verbatim. Imports are lazy so this module stays importable in an adapter with neither
    a monitoring DB configured nor the hosted API reachable.
    """
    api_url = os.environ.get("AGENT_PLATFORM_API_URL", "").strip()
    pat = os.environ.get("AGENT_PLATFORM_PAT", "").strip()

    try:
        if api_url and pat:
            from agent_core.hosted_client import post_job

            return post_job({"action": action, "argv": argv}, api_url=api_url, pat=pat)

        from agent_core.orchestrator import enqueue_job

        return enqueue_job(action, argv, org_id=org_id)
    except Exception:
        logger.exception("Webhook enqueue failed for action %s (org_id=%s)", action, org_id)
        raise
