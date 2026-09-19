"""The one loader for the incident log and the signal memory (spec phase-b/48 VD10, ADR 0174 §10).

Every reader — `logdigest` today; the record-incident form, Incident Learning and the SRE digest
in tasks/02 — goes through here, never a second copy of the store logic. Store functions live in
`monitoring_db` only (both backends)."""
import os
import re
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple

import yaml

from agent_monitoring import db as monitoring_db

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.DOTALL)
_INCIDENTS_PREFIX = "incidents/"


def load_signals(conn, org_id: str, product_id: str) -> Dict[str, dict]:
    """signature_hash → stored row (state `shown｜known｜fixed`)."""
    return {r["signature_hash"]: r for r in monitoring_db.list_signal_records(conn, org_id, product_id)}


def upsert_shown(
    conn, org_id: str, product_id: str, signatures: Iterable[Tuple[str, Dict[str, Any], bool]], at: str = ""
) -> None:
    """The run's bookkeeping — a fact ("seen at T", and "shown at T" when the run displayed it),
    never a human state. `signatures` is (hash, readable parts, was_displayed)."""
    at = at or datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    for signature_hash, parts, displayed in signatures:
        monitoring_db.upsert_signal_shown(
            conn, org_id, product_id, signature_hash=signature_hash, seen_at=at,
            shown_at=at if displayed else None, **parts,
        )


def load_incidents(conn, org_id: str, product_id: str, repo_connection_ids: Iterable[str] = ()) -> List[dict]:
    """Mirror `incidents/**` rows plus app-recorded rows, deduped on (title, date) — the app row
    wins, since it is the one a person recorded here."""
    merged: Dict[Tuple[str, str], dict] = {}
    for connection_id in repo_connection_ids:
        for row in monitoring_db.get_doc_mirror_files(conn, org_id, connection_id):
            path = row.get("file_path") or ""
            match = _FRONTMATTER_RE.match(row.get("text") or "") if path.startswith(_INCIDENTS_PREFIX) else None
            if not match:
                continue
            try:
                meta = yaml.safe_load(match.group(1)) or {}
            except yaml.YAMLError:
                continue
            if isinstance(meta, dict) and meta.get("title"):
                item = {**meta, "body": match.group(2).strip(), "source": "mirror"}
                merged[(str(meta["title"]).strip().lower(), str(meta.get("date") or ""))] = item
    for row in monitoring_db.list_incident_records(conn, org_id, product_id):
        merged[(row["title"].strip().lower(), row["incident_date"])] = {**row, "source": "app"}
    return list(merged.values())


def load_agent_view() -> Optional[Tuple[List[dict], List[dict]]]:
    """(incidents, known-unfixed signals) for the agents that read history — Incident Learning
    and the SRE digest — through the one loader above. `AGENT_PRODUCT_ID` names the product
    (and `AGENT_ORG_ID`, default `local`, its org); unset or unreachable → None and the caller
    keeps its folder read. Never raises: a store that will not open is an absent source."""
    product_id = os.environ.get("AGENT_PRODUCT_ID")
    if not product_id:
        return None
    org_id = os.environ.get("AGENT_ORG_ID") or "local"
    try:
        conn = monitoring_db.get_connection()
        try:
            connection_ids = [c["id"] for c in monitoring_db.list_repo_connections(conn, org_id)]
            incidents = load_incidents(conn, org_id, product_id, connection_ids)
            known = [s for s in load_signals(conn, org_id, product_id).values() if s["state"] == "known"]
        finally:
            conn.close()
    except Exception:  # noqa: BLE001
        return None
    return incidents, known
