"""Minimal client for the hosted monitoring backend (phase-b/13, ADR 0044).

Only used by `agent-cli report-run` to POST an already-completed native-skill run to
`POST /api/runs`. Deliberately dependency-free — stdlib `urllib.request` only, mirroring
the VS Code extension's use of Node's global `fetch` for the same reason (the runtime must
not grow an HTTP dependency for one call). No retry lives here: the `report-run` local
spool is the retry mechanism.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Optional

DEFAULT_API_URL = "https://app.vyomgrid.com"


def resolve_api_url() -> str:
    """`AGENT_PLATFORM_API_URL` if set, else the one hosted instance. There is exactly
    one hosted deployment today (ADR 0032 — all surfaces authenticate through it); the
    env var stays as an override for a self-hosted target, not a required manual step
    for the ordinary case. `AGENT_PLATFORM_PAT` remains the real, unavoidable manual
    step — it is per-user and cannot be defaulted."""
    return os.environ.get("AGENT_PLATFORM_API_URL", "").strip() or DEFAULT_API_URL


class HostedClientError(Exception):
    """Any non-201 outcome from the hosted API: a network failure, a timeout, a
    rejected PAT, a 5xx. Carries the parsed `{"detail": ...}` message when the
    response had one. `status` is the HTTP code where a caller sets it (`post_run`, `post_docs_mirror_files`), else
    None — `report-run` moves a 422 aside instead of retrying it (ADR 0044 note 2026-10-04)."""

    def __init__(self, message: str = "", status: Optional[int] = None):
        super().__init__(message)
        self.status = status


def post_run(body: dict, *, api_url: str, pat: str, timeout: float = 10.0) -> str:
    """POST `body` as JSON to `{api_url}/api/runs` with `Authorization: Bearer {pat}`.

    Returns the `run_id` string on `201`. Raises `HostedClientError` on anything else,
    with the server's `detail` string when present.
    """
    url = api_url.rstrip("/") + "/api/runs"
    data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {pat}",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.getcode()
            payload = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = _detail_from(exc.read())
        raise HostedClientError(
            f"{exc.code} {exc.reason}" + (f": {detail}" if detail else ""),
            status=exc.code,
        ) from exc
    except urllib.error.URLError as exc:
        raise HostedClientError(f"could not reach {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise HostedClientError(f"timed out posting to {url}") from exc

    if status != 201:
        detail = _detail_from(payload.encode("utf-8"))
        raise HostedClientError(
            f"unexpected status {status}" + (f": {detail}" if detail else "")
        )

    try:
        run_id = json.loads(payload)["run_id"]
    except (ValueError, KeyError, TypeError) as exc:
        raise HostedClientError(f"201 response had no run_id: {payload[:200]!r}") from exc
    return str(run_id)


def post_job(body: dict, *, api_url: str, pat: str, timeout: float = 10.0) -> str:
    """POST `body` (`{"action", "argv"}`) as JSON to `{api_url}/api/jobs` with
    `Authorization: Bearer {pat}` — the enqueue path for a webhook catcher running
    standalone in a customer's cloud (unit R1 / ADR 0060).

    The org is the PAT's org, never named in the body (`JobCreateRequest` has no
    `org_id`/`tenant_id` field by design). Returns the queued job's `job_id` string on
    `200`. Raises `HostedClientError` on anything else, with the server's `detail` when
    present. No retry here — a webhook delivery the sender will re-attempt is the retry
    mechanism, same reasoning as `post_run`.
    """
    url = api_url.rstrip("/") + "/api/jobs"
    data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {pat}",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.getcode()
            payload = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = _detail_from(exc.read())
        raise HostedClientError(
            f"{exc.code} {exc.reason}" + (f": {detail}" if detail else "")
        ) from exc
    except urllib.error.URLError as exc:
        raise HostedClientError(f"could not reach {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise HostedClientError(f"timed out posting to {url}") from exc

    if status not in (200, 201):
        detail = _detail_from(payload.encode("utf-8"))
        raise HostedClientError(
            f"unexpected status {status}" + (f": {detail}" if detail else "")
        )

    try:
        job_id = json.loads(payload)["job_id"]
    except (ValueError, KeyError, TypeError) as exc:
        raise HostedClientError(f"response had no job_id: {payload[:200]!r}") from exc
    return str(job_id)




def post_cloud_proposal(body: dict, *, api_url: str, pat: str, timeout: float = 10.0) -> str:
    """POST a Track C `ChangeProposal` to `{api_url}/api/cloud-proposals` with a bearer PAT
    (unit R7, spec phase-b/22 VD5 / ADR 0063 §5). The hosted side creates one
    `cloud_change` approval assigned to the org's SRE/Ops slot and stores the proposal —
    it never executes a `commands[]` entry (ADR 0057).

    Returns the `proposal_id` string on `201`. Raises `HostedClientError` on anything else;
    the caller (`agent-cli infra-propose`) spools and exits 0, same discipline as
    `report-run`.
    """
    url = api_url.rstrip("/") + "/api/cloud-proposals"
    data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {pat}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.getcode()
            payload = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = _detail_from(exc.read())
        raise HostedClientError(
            f"{exc.code} {exc.reason}" + (f": {detail}" if detail else "")
        ) from exc
    except urllib.error.URLError as exc:
        raise HostedClientError(f"could not reach {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise HostedClientError(f"timed out posting to {url}") from exc

    if status != 201:
        detail = _detail_from(payload.encode("utf-8"))
        raise HostedClientError(
            f"unexpected status {status}" + (f": {detail}" if detail else "")
        )
    try:
        proposal_id = json.loads(payload)["proposal_id"]
    except (ValueError, KeyError, TypeError) as exc:
        raise HostedClientError(f"201 response had no proposal_id: {payload[:200]!r}") from exc
    return str(proposal_id)


def get_cloud_proposal(
    proposal_id: str, *, api_url: str, pat: str, timeout: float = 10.0
) -> dict:
    """GET `{api_url}/api/approvals/{proposal_id}` — the proposal + its gate, for
    `agent-cli infra-verify` (unit R7 tasks/02). Raises `HostedClientError` on any
    non-200."""
    url = api_url.rstrip("/") + "/api/approvals/" + urllib.parse.quote(proposal_id)
    request = urllib.request.Request(
        url, method="GET", headers={"Authorization": f"Bearer {pat}"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = _detail_from(exc.read())
        raise HostedClientError(
            f"{exc.code} {exc.reason}" + (f": {detail}" if detail else "")
        ) from exc
    except urllib.error.URLError as exc:
        raise HostedClientError(f"could not reach {url}: {exc.reason}") from exc
    try:
        return json.loads(payload)
    except ValueError as exc:
        raise HostedClientError(f"response was not JSON: {payload[:200]!r}") from exc


def get_approval(approval_id: str, *, api_url: str, pat: str, timeout: float = 10.0) -> dict:
    """GET `{api_url}/api/approvals/{approval_id}` — any approval of the PAT's org; the
    route already accepts any org identity. `admit-packet --approval-id` reads the task
    file from its `patch_data` (spec phase-b/93 VD5). Raises `HostedClientError` on any
    non-200, a `404` included."""
    return get_cloud_proposal(approval_id, api_url=api_url, pat=pat, timeout=timeout)


def post_cloud_verification(
    proposal_id: str, body: dict, *, api_url: str, pat: str, timeout: float = 10.0
) -> None:
    """POST a `CheckResult` to `{api_url}/api/cloud-proposals/{proposal_id}/verification`
    (unit R7 tasks/02) — the read-only `expected_check` outcome, posted onto the gate
    after a human applies the commands. Raises `HostedClientError` on any non-200."""
    url = (
        api_url.rstrip("/")
        + "/api/cloud-proposals/"
        + urllib.parse.quote(proposal_id)
        + "/verification"
    )
    data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {pat}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            if response.getcode() not in (200, 201):
                raise HostedClientError(f"unexpected status {response.getcode()}")
    except urllib.error.HTTPError as exc:
        detail = _detail_from(exc.read())
        raise HostedClientError(
            f"{exc.code} {exc.reason}" + (f": {detail}" if detail else "")
        ) from exc
    except urllib.error.URLError as exc:
        raise HostedClientError(f"could not reach {url}: {exc.reason}") from exc


def post_baseline_section(body: dict, *, api_url: str, pat: str, timeout: float = 10.0) -> dict:
    """POST `body` as JSON to `{api_url}/api/baseline/sections` with a bearer PAT
    (unit D1, ADR 0047 — sibling of `post_run`). `body` is passed through verbatim, so
    the unit D2 `correspondence` list (spec phase-d/11) rides along with no change here.

    Returns the server's `{arc42_section, version, status}` dict on `201`. Raises
    `HostedClientError` on anything else, with the server's `detail` when present.
    """
    url = api_url.rstrip("/") + "/api/baseline/sections"
    data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {pat}",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.getcode()
            payload = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = _detail_from(exc.read())
        raise HostedClientError(
            f"{exc.code} {exc.reason}" + (f": {detail}" if detail else "")
        ) from exc
    except urllib.error.URLError as exc:
        raise HostedClientError(f"could not reach {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise HostedClientError(f"timed out posting to {url}") from exc

    if status != 201:
        detail = _detail_from(payload.encode("utf-8"))
        raise HostedClientError(
            f"unexpected status {status}" + (f": {detail}" if detail else "")
        )

    try:
        parsed = json.loads(payload)
    except ValueError as exc:
        raise HostedClientError(f"201 response was not JSON: {payload[:200]!r}") from exc
    if not isinstance(parsed, dict) or "version" not in parsed:
        raise HostedClientError(f"201 response missing 'version': {payload[:200]!r}")
    return parsed


def post_profile_answer(body: dict, *, api_url: str, pat: str, timeout: float = 10.0) -> dict:
    """POST `body` as JSON to `{api_url}/api/profile/answers` with a bearer PAT (unit D6,
    ADR 0071 — sibling of `post_baseline_section`).

    Returns the server's `{field_key, version, status}` dict on `201`. Raises
    `HostedClientError` on anything else, with the server's `detail` when present.
    """
    url = api_url.rstrip("/") + "/api/profile/answers"
    data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {pat}",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.getcode()
            payload = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = _detail_from(exc.read())
        raise HostedClientError(
            f"{exc.code} {exc.reason}" + (f": {detail}" if detail else "")
        ) from exc
    except urllib.error.URLError as exc:
        raise HostedClientError(f"could not reach {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise HostedClientError(f"timed out posting to {url}") from exc

    if status != 201:
        detail = _detail_from(payload.encode("utf-8"))
        raise HostedClientError(
            f"unexpected status {status}" + (f": {detail}" if detail else "")
        )

    try:
        parsed = json.loads(payload)
    except ValueError as exc:
        raise HostedClientError(f"201 response was not JSON: {payload[:200]!r}") from exc
    if not isinstance(parsed, dict) or "version" not in parsed:
        raise HostedClientError(f"201 response missing 'version': {payload[:200]!r}")
    return parsed


def get_profile(
    *, api_url: str, pat: str, org_id: str, product_profile_id: str, timeout: float = 10.0
) -> dict:
    """GET `{api_url}/api/orgs/{org_id}/products/{product_id}/profile` (unit D6) — the
    onboarding interview's resumability read: which fields are already answered, so a
    resumed run does not re-ask them (Review Note 8).

    Returns `{profile, answers}`. Raises `HostedClientError` on any failure, **including**
    `404` (no product profile yet) — the caller treats that as "nothing to resume", same
    as an empty `answers` list would."""
    url = api_url.rstrip("/") + f"/api/orgs/{org_id}/products/{product_profile_id}/profile"
    request = urllib.request.Request(
        url, method="GET", headers={"Authorization": f"Bearer {pat}"}
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = _detail_from(exc.read())
        raise HostedClientError(
            f"{exc.code} {exc.reason}" + (f": {detail}" if detail else "")
        ) from exc
    except urllib.error.URLError as exc:
        raise HostedClientError(f"could not reach {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise HostedClientError(f"timed out getting {url}") from exc

    try:
        parsed = json.loads(payload)
    except ValueError as exc:
        raise HostedClientError(f"profile response was not JSON: {payload[:200]!r}") from exc
    if not isinstance(parsed, dict):
        raise HostedClientError(f"profile response was not a JSON object: {payload[:200]!r}")
    return parsed


def get_compiled_skills(
    *, api_url: str, pat: str, timeout: float = 10.0
) -> dict:
    """GET `{api_url}/api/wiki/pages?scope=agent:*&origin=compiled` — the runtime's
    compiled-skill fetch (unit D18, ADR 0112 §8, spec phase-d/27 `tasks/04`).

    Returns `{agent_key: body_md}` for every agent the hosted app has a **compiled**
    skill row for — empty dict when the tenant has none. Raises `HostedClientError` on
    any transport failure; the caller then materializes all nine shipped files
    (fallback path 1, spec Review Note 7)."""
    query = urllib.parse.urlencode({"scope": "agent:*", "origin": "compiled"})
    url = api_url.rstrip("/") + "/api/wiki/pages?" + query
    request = urllib.request.Request(
        url, method="GET", headers={"Authorization": f"Bearer {pat}"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = _detail_from(exc.read())
        raise HostedClientError(
            f"{exc.code} {exc.reason}" + (f": {detail}" if detail else "")
        ) from exc
    except urllib.error.URLError as exc:
        raise HostedClientError(f"could not reach {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise HostedClientError(f"timed out getting {url}") from exc

    try:
        parsed = json.loads(payload)
    except ValueError as exc:
        raise HostedClientError(f"wiki response was not JSON: {payload[:200]!r}") from exc
    if not isinstance(parsed, list):
        raise HostedClientError(f"wiki response was not a JSON array: {payload[:200]!r}")
    out: dict = {}
    for row in parsed:
        scope = (row or {}).get("scope") or ""
        if scope.startswith("agent:") and row.get("origin") == "compiled" and row.get("body_md"):
            out[scope.split("agent:", 1)[1]] = row["body_md"]
    return out


def get_baseline_section_digest(
    *,
    api_url: str,
    pat: str,
    repo_connection_id: str,
    arc42_section: str,
    timeout: float = 10.0,
) -> Optional[str]:
    """GET `{api_url}/api/baseline/sections/digest` — the runtime's pre-draft input-gate
    (unit D1, ADR 0048 §2).

    Returns the stored `input_digest` string, or `None` when the section has no row yet
    (`404`). Raises `HostedClientError` on any transport failure or non-404 error status —
    the caller treats that as "proceed to draft" (fail-open).
    """
    query = urllib.parse.urlencode(
        {"repo_connection_id": repo_connection_id, "arc42_section": arc42_section}
    )
    url = api_url.rstrip("/") + "/api/baseline/sections/digest?" + query
    request = urllib.request.Request(
        url, method="GET", headers={"Authorization": f"Bearer {pat}"}
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        detail = _detail_from(exc.read())
        raise HostedClientError(
            f"{exc.code} {exc.reason}" + (f": {detail}" if detail else "")
        ) from exc
    except urllib.error.URLError as exc:
        raise HostedClientError(f"could not reach {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise HostedClientError(f"timed out getting {url}") from exc

    try:
        parsed = json.loads(payload)
    except ValueError as exc:
        raise HostedClientError(f"digest response was not JSON: {payload[:200]!r}") from exc
    digest = parsed.get("input_digest") if isinstance(parsed, dict) else None
    return str(digest) if digest else None


def probe_hosted(
    *, api_url: str, pat: Optional[str], timeout: float = 10.0
) -> "tuple[bool, bool, str]":
    """`(reachable, authenticated, detail)` for `agent-cli doctor` (unit D11, ADR 0101
    §Consequences). `reachable` — the hosted app answered `GET /healthz`. `authenticated`
    — `GET /api/me` with the bearer PAT returned `200` with an identity. An operator who
    hits a fail-closed admission refusal reads this to tell *that* is what happened rather
    than guessing.
    """
    root = api_url.rstrip("/")
    try:
        req = urllib.request.Request(root + "/healthz", method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as response:
            reachable = response.getcode() == 200
    except (urllib.error.URLError, TimeoutError) as exc:
        return (False, False, f"could not reach {root}: {getattr(exc, 'reason', exc)}")
    if not reachable:
        return (False, False, f"{root}/healthz did not return 200")
    if not pat:
        return (True, False, "reachable, but AGENT_PLATFORM_PAT is unset — cannot authenticate")
    try:
        req = urllib.request.Request(
            root + "/api/me", method="GET", headers={"Authorization": f"Bearer {pat}"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
        who = body.get("email") or body.get("user_id") or "authenticated"
        return (True, True, f"reachable and authenticated as {who}")
    except urllib.error.HTTPError as exc:
        return (True, False, f"reachable, but the PAT did not authenticate ({exc.code} {exc.reason})")
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        return (True, False, f"reachable, but /api/me failed: {getattr(exc, 'reason', exc)}")


def fetch_newest_cli_version(*, api_url: str, timeout: float = 10.0) -> Optional[str]:
    """The newest `agent-cli` version the hosted app knows (`GET /healthz` → `cli_version`,
    ADR 0257). `None` when the app is unreachable or is an older deployment without the field —
    `agent-cli doctor` then skips the version check rather than failing it."""
    try:
        req = urllib.request.Request(api_url.rstrip("/") + "/healthz", method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8")).get("cli_version") or None
    except (urllib.error.URLError, TimeoutError, ValueError, AttributeError):
        return None


def get_packet(
    packet_id: str, *, api_url: str, pat: str, timeout: float = 10.0
) -> Optional[dict]:
    """GET `{api_url}/api/packets/{packet_id}` with a bearer PAT — the runtime's
    admission-check read (unit D11, [ADR 0101](../docs/decisions/0101-an-agent-input-is-admission-checked-against-an-approved-packet-and-it-fails-closed.md) §2).

    Returns the parsed packet dict on `200`, or `None` when the hosted app has no such
    packet **for the PAT's org** (`404` — a missing packet and another org's packet look
    identical from here, which is the server enforcing tenancy).

    Raises `HostedClientError` on **every** transport failure — an unreachable host, a
    timeout, a rejected PAT, a 5xx. The caller **must** treat that as a refusal: admission
    fails closed, there is no fail-open spool here (ADR 0101 §2, the deliberate departure
    from `post_run`'s discipline).
    """
    url = api_url.rstrip("/") + "/api/packets/" + urllib.parse.quote(packet_id)
    request = urllib.request.Request(
        url, method="GET", headers={"Authorization": f"Bearer {pat}"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        detail = _detail_from(exc.read())
        raise HostedClientError(
            f"{exc.code} {exc.reason}" + (f": {detail}" if detail else "")
        ) from exc
    except urllib.error.URLError as exc:
        raise HostedClientError(f"could not reach {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise HostedClientError(f"timed out getting {url}") from exc

    try:
        parsed = json.loads(payload)
    except ValueError as exc:
        raise HostedClientError(f"packet response was not JSON: {payload[:200]!r}") from exc
    if not isinstance(parsed, dict) or "id" not in parsed:
        raise HostedClientError(f"packet response missing 'id': {payload[:200]!r}")
    return parsed


def get_dossier_required_packets(
    dossier_id: str, *, api_url: str, pat: str, timeout: float = 10.0
) -> dict:
    """GET `{api_url}/api/dossiers/{dossier_id}/required-packets` with a bearer PAT — the
    runtime's read of a dossier's **ratified** required set (unit D13,
    [ADR 0103](../docs/decisions/0103-the-admission-boundary-reaches-every-gate-an-ingress-produces-a-packet-it-does-not-consume-one.md) §1).

    Returns the parsed body: `{dossier_id, required_set_state, required_types, entries,
    yellow, ...}` where `required_set_state` is `no_ratified_set` | `empty_ratified_set`
    | `ratified`.

    Same fail-closed discipline as `get_packet` (ADR 0101 §2): raises `HostedClientError`
    on **every** transport failure — an unreachable host, a timeout, a rejected PAT, a
    4xx/5xx (a `404` for an unknown dossier included). `agent-cli admit-packet
    --dossier-id` must treat that as a refusal; there is no fail-open spool.
    """
    url = (
        api_url.rstrip("/")
        + "/api/dossiers/"
        + urllib.parse.quote(dossier_id)
        + "/required-packets"
    )
    request = urllib.request.Request(
        url, method="GET", headers={"Authorization": f"Bearer {pat}"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = _detail_from(exc.read())
        raise HostedClientError(
            f"{exc.code} {exc.reason}" + (f": {detail}" if detail else "")
        ) from exc
    except urllib.error.URLError as exc:
        raise HostedClientError(f"could not reach {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise HostedClientError(f"timed out getting {url}") from exc

    try:
        parsed = json.loads(payload)
    except ValueError as exc:
        raise HostedClientError(f"required-packets response was not JSON: {payload[:200]!r}") from exc
    if not isinstance(parsed, dict) or "required_set_state" not in parsed:
        raise HostedClientError(
            f"required-packets response missing 'required_set_state': {payload[:200]!r}"
        )
    return parsed


def get_runtime_tenant_config(
    *,
    api_url: str,
    pat: str,
    tenant_id: Optional[str] = None,
    repo: Optional[str] = None,
    installation_id: Optional[int] = None,
    timeout: float = 10.0,
) -> dict:
    """GET `{api_url}/api/runtime/tenant-config` — the hosted source behind
    `TenantRegistry`'s unchanged lookup methods (unit P7, ADR 0065 §3). The scoped PAT
    (ADR 0044 pattern) identifies the org; pass at most one selector to resolve a config
    that is *not* the PAT's own org by `tenant_id` / `repo` full-name / GitHub App
    `installation_id` (the server still enforces it is the PAT's org).

    Returns the parsed `TenantConfig`-shaped dict on `200`. Raises `HostedClientError` on
    anything else (a `404` — no such tenant — included), with the server's `detail` when
    present. No retry here: a webhook the sender re-delivers is the retry, same reasoning
    as `post_run` / `post_job`.
    """
    params = {
        k: v
        for k, v in (
            ("tenant_id", tenant_id),
            ("repo", repo),
            ("installation_id", installation_id),
        )
        if v is not None
    }
    query = ("?" + urllib.parse.urlencode(params)) if params else ""
    url = api_url.rstrip("/") + "/api/runtime/tenant-config" + query
    request = urllib.request.Request(
        url, method="GET", headers={"Authorization": f"Bearer {pat}"}
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.getcode()
            payload = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = _detail_from(exc.read())
        raise HostedClientError(
            f"{exc.code} {exc.reason}" + (f": {detail}" if detail else "")
        ) from exc
    except urllib.error.URLError as exc:
        raise HostedClientError(f"could not reach {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise HostedClientError(f"timed out getting {url}") from exc

    if status != 200:
        detail = _detail_from(payload.encode("utf-8"))
        raise HostedClientError(
            f"unexpected status {status}" + (f": {detail}" if detail else "")
        )

    try:
        parsed = json.loads(payload)
    except ValueError as exc:
        raise HostedClientError(f"200 response was not JSON: {payload[:200]!r}") from exc
    if not isinstance(parsed, dict) or "tenant_id" not in parsed:
        raise HostedClientError(f"200 response missing 'tenant_id': {payload[:200]!r}")
    return parsed


def get_runtime_context(
    repo_connection_id: str,
    dossier_id: Optional[str] = None,
    *,
    api_url: str,
    pat: str,
    timeout: float = 10.0,
) -> dict:
    """GET `{api_url}/api/runtime/context` — the one mid-task context read (unit R19,
    ADR 0152 §1, spec phase-d/30 `tasks/06`, VD12). Returns `repo`, `product` (with
    `absent`), `blocks`, an optional `dossier`, and `context_version`.

    Raises `HostedClientError` on anything else, with the server's `detail` when
    present — a `404` (an unknown or other-org connection/dossier) included. No retry
    here, same reasoning as every other read in this module.
    """
    params = {"repo_connection_id": repo_connection_id}
    if dossier_id is not None:
        params["dossier_id"] = dossier_id
    url = api_url.rstrip("/") + "/api/runtime/context?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(
        url, method="GET", headers={"Authorization": f"Bearer {pat}"}
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.getcode()
            payload = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = _detail_from(exc.read())
        raise HostedClientError(
            f"{exc.code} {exc.reason}" + (f": {detail}" if detail else "")
        ) from exc
    except urllib.error.URLError as exc:
        raise HostedClientError(f"could not reach {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise HostedClientError(f"timed out getting {url}") from exc

    if status != 200:
        detail = _detail_from(payload.encode("utf-8"))
        raise HostedClientError(
            f"unexpected status {status}" + (f": {detail}" if detail else "")
        )

    try:
        parsed = json.loads(payload)
    except ValueError as exc:
        raise HostedClientError(f"200 response was not JSON: {payload[:200]!r}") from exc
    if not isinstance(parsed, dict) or "context_version" not in parsed:
        raise HostedClientError(f"200 response missing 'context_version': {payload[:200]!r}")
    return parsed


def post_docs_mirror_files(body: dict, *, api_url: str, pat: str, timeout: float = 10.0) -> dict:
    """POST `body` as JSON to `{api_url}/api/docs-mirror/files` with a bearer PAT
    (unit D7, ADR 0075 — sibling of `post_baseline_section`). `body` is
    `{repo_connection_id, files: [{path, text}, ...]}` — the connection's *complete*
    current documentation file set; the backend reconciles to exactly this list.

    Returns the server's `{repo_connection_id, files: [{file_path, version}, ...]}` dict
    on `201`. Raises `HostedClientError` on anything else, with the server's `detail`
    when present.
    """
    url = api_url.rstrip("/") + "/api/docs-mirror/files"
    data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {pat}",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.getcode()
            payload = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = _detail_from(exc.read())
        raise HostedClientError(
            f"{exc.code} {exc.reason}" + (f": {detail}" if detail else ""), status=exc.code
        ) from exc
    except urllib.error.URLError as exc:
        raise HostedClientError(f"could not reach {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise HostedClientError(f"timed out posting to {url}") from exc

    if status != 201:
        detail = _detail_from(payload.encode("utf-8"))
        raise HostedClientError(
            f"unexpected status {status}" + (f": {detail}" if detail else "")
        )

    try:
        parsed = json.loads(payload)
    except ValueError as exc:
        raise HostedClientError(f"201 response was not JSON: {payload[:200]!r}") from exc
    if not isinstance(parsed, dict) or "files" not in parsed:
        raise HostedClientError(f"201 response missing 'files': {payload[:200]!r}")
    return parsed


def check_plan_submission(body: dict, *, api_url: str, pat: str, timeout: float = 10.0) -> None:
    """POST `body` to `{api_url}/api/runtime/plan-submissions?check_only=true` (unit
    R19, ADR 0152 §3, VD15) — the drafting-persona pre-flight `agent-cli plan`/`level-2`
    run **before constructing an LLM client**. Writes nothing server-side.

    Returns `None` on `204`. Raises `HostedClientError` on anything else — a `403`
    (not the drafting owner) included, with the server's `detail`.
    """
    url = api_url.rstrip("/") + "/api/runtime/plan-submissions?check_only=true"
    data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {pat}",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.getcode()
    except urllib.error.HTTPError as exc:
        detail = _detail_from(exc.read())
        raise HostedClientError(
            f"{exc.code} {exc.reason}" + (f": {detail}" if detail else "")
        ) from exc
    except urllib.error.URLError as exc:
        raise HostedClientError(f"could not reach {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise HostedClientError(f"timed out posting to {url}") from exc

    if status != 204:
        raise HostedClientError(f"unexpected status {status}")


def post_plan_submission(body: dict, *, api_url: str, pat: str, timeout: float = 10.0) -> dict:
    """POST `body` as JSON to `{api_url}/api/runtime/plan-submissions` with a bearer PAT
    (unit R19, ADR 0152 §3, VD13) — the one submit route a plan drafted anywhere lands
    through. `body` carries the task-file content, the `feature_spec` payload (or
    `questions`), `context_version`, an optional `supersedes_packet_id`, and a
    caller-chosen `submission_key` (idempotency).

    Returns the server's `{packet_id, approval_id, idempotent, questions}` dict on `201`
    or `200` (an idempotent repeat). Raises `HostedClientError` on anything else — a
    `403` (not the drafting owner) or `404` (an unknown dossier) included, with the
    server's `detail`. No retry here: a failed submit is an error, never spooled
    (ADR 0152 §3 — the caller keeps the drafted `task.md` on disk and exits non-zero).
    """
    url = api_url.rstrip("/") + "/api/runtime/plan-submissions"
    data = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {pat}",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.getcode()
            payload = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = _detail_from(exc.read())
        raise HostedClientError(
            f"{exc.code} {exc.reason}" + (f": {detail}" if detail else "")
        ) from exc
    except urllib.error.URLError as exc:
        raise HostedClientError(f"could not reach {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise HostedClientError(f"timed out posting to {url}") from exc

    if status not in (200, 201):
        detail = _detail_from(payload.encode("utf-8"))
        raise HostedClientError(
            f"unexpected status {status}" + (f": {detail}" if detail else "")
        )

    try:
        parsed = json.loads(payload)
    except ValueError as exc:
        raise HostedClientError(f"{status} response was not JSON: {payload[:200]!r}") from exc
    if not isinstance(parsed, dict):
        raise HostedClientError(f"{status} response was not a JSON object: {payload[:200]!r}")
    return parsed


def post_questions(body: dict, *, api_url: str, pat: str, timeout: float = 10.0) -> dict:
    """POST `body` as JSON to `{api_url}/api/runtime/questions` with a bearer PAT (unit U19,
    ADR 0204 §3, VD8) — a Claude Code session asking mid-build. Returns `{"opened": [ids]}`
    on `200`; raises `HostedClientError` on anything else, with the server's `detail`."""
    url = api_url.rstrip("/") + "/api/runtime/questions"
    request = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {pat}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = _detail_from(exc.read())
        raise HostedClientError(
            f"{exc.code} {exc.reason}" + (f": {detail}" if detail else "")
        ) from exc
    except urllib.error.URLError as exc:
        raise HostedClientError(f"could not reach {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise HostedClientError(f"timed out posting to {url}") from exc


def get_ready_work(*, api_url: str, pat: str, timeout: float = 10.0) -> dict:
    """GET `{api_url}/api/runtime/ready-work` with a bearer PAT (unit R19, ADR 0152 §5,
    VD14) — the work ready for the calling person to act on, scoped to the dossier
    assignments or org-scoped slots they hold.

    Returns the server's `{ready, sent_back, fix_ready, waiting_on_questions, answered_questions}` dict on
    `200`. Raises `HostedClientError` on anything else, with the server's `detail`.
    """
    url = api_url.rstrip("/") + "/api/runtime/ready-work"
    request = urllib.request.Request(
        url, method="GET", headers={"Authorization": f"Bearer {pat}"}
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = response.getcode()
            payload = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = _detail_from(exc.read())
        raise HostedClientError(
            f"{exc.code} {exc.reason}" + (f": {detail}" if detail else "")
        ) from exc
    except urllib.error.URLError as exc:
        raise HostedClientError(f"could not reach {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise HostedClientError(f"timed out getting {url}") from exc

    if status != 200:
        detail = _detail_from(payload.encode("utf-8"))
        raise HostedClientError(
            f"unexpected status {status}" + (f": {detail}" if detail else "")
        )

    try:
        parsed = json.loads(payload)
    except ValueError as exc:
        raise HostedClientError(f"200 response was not JSON: {payload[:200]!r}") from exc
    if not isinstance(parsed, dict) or "ready" not in parsed:
        raise HostedClientError(f"200 response missing 'ready': {payload[:200]!r}")
    return parsed


def _detail_from(raw: bytes) -> str:
    """Best-effort extraction of a FastAPI `{"detail": ...}` message from a response body."""
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return ""
    detail = parsed.get("detail") if isinstance(parsed, dict) else None
    if isinstance(detail, str):
        return detail
    return json.dumps(detail) if detail is not None else ""
