"""Redact credentials from git output before it leaves a subprocess.

Unit X3 / [ADR 0070](../docs/decisions/0070-repository-access-is-one-provider-agnostic-git-path-and-onboarding-runs-local-first.md)
§3: git stderr must be redacted before it is written to `repo_connections.onboarding_state`,
returned from an API, or written to a log line. The onboarding checklist renders
`onboarding_state` straight to the UI, so a raw `fatal: could not read from
https://user:token@host/...` there is a credential leak.

`redact_git_output` is a pure function applied at every boundary where git output crosses
out of the clone subprocess (see `agent_core/agents/onboarding.py`). It redacts both the
resolved credential(s) handed to it *and* anything matching the `://user:pass@` URL form,
because a legacy `repo_connections.remote_url` stored before write-time validation existed
(ADR 0070 §5) may still carry an embedded PAT that no caller has in hand (Review Note 1).
"""

import re

_PLACEHOLDER = "***"

# `scheme://user:pass@host` or `scheme://user@host` in any surrounding text. The userinfo
# component of a URL authority ends at the first `@`; `[^\s/@]` keeps the match from
# spilling across whitespace or path separators.
_URL_CREDENTIAL_RE = re.compile(r"(?P<scheme>[a-zA-Z][a-zA-Z0-9+.\-]*://)[^\s/@]+@")


def redact_git_output(text, secrets=()):
    """Return `text` with every credential-shaped substring replaced by `***`.

    (a) each non-empty string in `secrets` (a resolved token, an app password) is removed
        verbatim; (b) the `://user:pass@` / `://user@` URL-authority form is collapsed to
        `scheme://***@`, so an embedded credential in a legacy stored URL is caught even
        when it was never passed in `secrets`.
    """
    if text is None:
        return text
    out = str(text)
    for secret in secrets:
        if secret:
            out = out.replace(str(secret), _PLACEHOLDER)
    out = _URL_CREDENTIAL_RE.sub(lambda m: f"{m.group('scheme')}{_PLACEHOLDER}@", out)
    return out


def url_has_embedded_credentials(url):
    """True when `url` carries a `user:pass@` / `user@` authority on an `https://`/`http://`
    transport — the shape write-time validation now rejects (ADR 0070 §5) but which legacy
    rows may still hold. `git@host:owner/repo` (the SSH SCP form) is **not** a credential
    and returns False — match on the transport, not on `@`.
    """
    if not url:
        return False
    v = str(url).strip()
    m = re.match(r"(?P<scheme>[a-zA-Z][a-zA-Z0-9+.\-]*)://(?P<rest>.*)", v, re.DOTALL)
    if not m:
        return False
    if m.group("scheme").lower() not in ("https", "http"):
        return False
    authority = m.group("rest").split("/", 1)[0]
    return "@" in authority
