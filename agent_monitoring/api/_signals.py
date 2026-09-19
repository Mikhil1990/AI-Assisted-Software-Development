"""Known-noise and incident routes (unit U8, ADR 0174 §4/§5/§8/§9, spec phase-b/48 `tasks/02`).

Every write here is a person's, from a browser session — a PAT never decides (ADR 0151 §4).
The digest run itself only ever writes `shown` (tasks/01); `known` / `fixed`, incident rows and
the log profile move only through these routes. Reads accept a PAT.

Routes (product-scoped, org = `identity.org_id`):
- `GET  /api/products/{id}/signals` — every remembered signal (state visible to every member).
- `POST /api/products/{id}/signals/{signal_id}/state` — mark `known` | `fixed` (technical slot
  or admin); the optional §11 echo is the only path from a signal to baseline §11.
- `GET  /api/products/{id}/incident-candidates` — new / returned signals; a `known` one is never offered.
- `POST /api/products/{id}/incidents` — Record incident (writes `incident_records`, source `app`).
- `GET  /api/products/{id}/found` — candidates + recorded incidents for Home / Activity (never known).
- `GET | POST | PUT /api/products/{id}/log-profile[...]` — read, draft (returned, never stored), confirm.
"""
from __future__ import annotations

import json
import re
import os
from datetime import date, datetime, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import Depends, HTTPException
from pydantic import BaseModel

from agent_core.logs import profile_draft, store
from agent_monitoring import db
from agent_monitoring.api._helpers import (
    DerivedSectionOverwriteRejected,
    Identity,
    get_identity,
    ingest_baseline_section,
    require_cookie_decider,
    require_org_csrf_header,
)

_TECHNICAL_SLOTS = ("tech_lead", "sre_ops")
_RISK_SECTION = "11"
_EVIDENCE_CHARS = 12000


class SignalStateRequest(BaseModel):
    state: str
    fixed_reference: Optional[str] = None
    echo_to_section_11: bool = False


class IncidentRecordRequest(BaseModel):
    title: str
    incident_date: Optional[str] = None
    severity: Optional[str] = None
    files: List[str] = []
    summary: Optional[str] = None
    root_cause: Optional[str] = None
    fix_reference: Optional[str] = None
    signal_id: Optional[str] = None


class LogProfileRequest(BaseModel):
    profile: dict


def _is_candidate(signal: dict) -> bool:
    """New-or-returned as the store sees it: shown but not yet decided, or fixed and shown
    again since (marking `fixed` clears `last_shown_at`). A `known` signal is never one."""
    if signal["state"] == "shown":
        return True
    return signal["state"] == "fixed" and bool(signal.get("last_shown_at"))


def _candidates(conn, org_id: str, product_id: str) -> List[dict]:
    return [s for s in store.load_signals(conn, org_id, product_id).values() if _is_candidate(s)]


def _require_technical_or_admin(conn, org_id: str, identity: Identity) -> None:
    """ADR 0174 §4: a technical persona slot (Tech Lead, SRE/Ops) or the org admin. Marking
    is a judgment, not configuration — so plain membership is not enough."""
    for persona in _TECHNICAL_SLOTS:
        slot = db.get_org_persona(conn, org_id, persona)
        if slot and slot.get("user_id") == identity.user_id:
            return
    if db.get_org_role(conn, org_id, identity.user_id) == "admin":
        return
    raise HTTPException(status_code=403, detail="Marking a signal needs a technical persona slot or the admin role")


def _product(conn, org_id: str, product_id: str) -> dict:
    product = db.get_product_profile(conn, org_id, product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product profile not found")
    return product


def _echo_to_section_11(conn, identity: Identity, product_id: str, signal: dict) -> None:
    """Append one authored risk line through §11's normal authored path — a person spoke, so
    the signature stales. A derived §11 is refused (ADR 0144 §1); the caller surfaces the 409."""
    connections = db.list_repo_connections(conn, identity.org_id)
    if not connections:
        raise HTTPException(status_code=409, detail="Connect a repository before recording a risk in §11")
    existing = db.get_baseline_section(conn, identity.org_id, product_id, _RISK_SECTION)
    line = (
        f"- Known unfixed error: {signal['masked_template']} "
        f"(marked by {identity.email or identity.user_id}, {date.today().isoformat()})"
    )
    text = f"{existing['text'].rstrip()}\n{line}\n" if existing and existing.get("text") else f"{line}\n"
    try:
        ingest_baseline_section(
            conn, identity.org_id,
            repo_connection_id=connections[0]["id"], arc42_section=_RISK_SECTION, text=text,
            produced_by=f"authored:{identity.email or 'unknown'}", input_digest=None,
            guard_against_derived_overwrite=True,
        )
    except DerivedSectionOverwriteRejected as exc:
        raise HTTPException(status_code=409, detail=f"Could not add to §11: {exc}")


def _evidence(conn, org_id: str, product_id: str) -> str:
    """What the draft may read: the product brain's baseline sections (which carry §07's log
    capture) and the code map's block names. Truncated — a bounded pass."""
    parts = [f"## Section {s['arc42_section']}\n{s['text']}" for s in db.get_baseline_sections(conn, org_id, product_id)]
    blocks = ", ".join(b["block_key"] for b in db.list_product_blocks(conn, org_id, product_id))
    if blocks:
        parts.append(f"## Services / building blocks\n{blocks}")
    return "\n\n".join(parts)[:_EVIDENCE_CHARS]


def _log_profile_client():
    from agent_core.cli_config import build_llm_client, config_has_credentials, load_config

    cfg = load_config(Path(os.environ.get("AGENT_REPO_ROOT") or Path.cwd()), agent=profile_draft.LOG_PROFILE_AGENT_KEY)
    if not config_has_credentials(cfg):
        raise HTTPException(status_code=503, detail="No LLM credentials to draft a log profile")
    return build_llm_client(cfg)


def register_signal_routes(app) -> None:
    def _conn():
        return db.get_connection(app.state.db_path)

    @app.get("/api/products/{product_id}/signals")
    def api_list_signals(product_id: str, identity: Identity = Depends(get_identity)):
        conn = _conn()
        try:
            _product(conn, identity.org_id, product_id)
            return list(store.load_signals(conn, identity.org_id, product_id).values())
        finally:
            conn.close()

    @app.post(
        "/api/products/{product_id}/signals/{signal_id}/state",
        dependencies=[Depends(require_cookie_decider)],
    )
    def api_mark_signal(
        product_id: str, signal_id: str, body: SignalStateRequest,
        identity: Identity = Depends(require_org_csrf_header),
    ):
        if body.state not in ("known", "fixed"):
            raise HTTPException(status_code=400, detail="state must be 'known' or 'fixed'")
        conn = _conn()
        try:
            _product(conn, identity.org_id, product_id)
            _require_technical_or_admin(conn, identity.org_id, identity)
            signal = next(
                (s for s in store.load_signals(conn, identity.org_id, product_id).values() if s["id"] == signal_id), None
            )
            if signal is None:
                raise HTTPException(status_code=404, detail="No such signal")
            if body.echo_to_section_11 and body.state == "known":
                _echo_to_section_11(conn, identity, product_id, signal)
            return db.set_signal_state(
                conn, identity.org_id, signal_id, state=body.state,
                marked_by=identity.email or identity.user_id, fixed_reference=body.fixed_reference,
            )
        finally:
            conn.close()

    @app.get("/api/products/{product_id}/incident-candidates")
    def api_incident_candidates(product_id: str, identity: Identity = Depends(get_identity)):
        conn = _conn()
        try:
            _product(conn, identity.org_id, product_id)
            return _candidates(conn, identity.org_id, product_id)
        finally:
            conn.close()

    @app.post(
        "/api/products/{product_id}/incidents", status_code=201,
        dependencies=[Depends(require_cookie_decider)],
    )
    def api_record_incident(
        product_id: str, body: IncidentRecordRequest, identity: Identity = Depends(require_org_csrf_header)
    ):
        if not body.title.strip():
            raise HTTPException(status_code=400, detail="An incident needs a title")
        conn = _conn()
        try:
            _product(conn, identity.org_id, product_id)
            if body.signal_id:
                offered = {s["id"] for s in _candidates(conn, identity.org_id, product_id)}
                if body.signal_id not in offered:
                    raise HTTPException(status_code=409, detail="That signal is not a new or returned candidate")
            when = body.incident_date or date.today().isoformat()
            body_md = "\n\n".join(
                p for p in (body.summary, f"Root cause: {body.root_cause}" if body.root_cause else None) if p
            )
            return db.insert_incident_record(
                conn, identity.org_id, product_id, title=body.title.strip(), incident_date=when,
                severity=body.severity, files=body.files, summary=body.summary,
                root_cause=body.root_cause, fix_reference=body.fix_reference, body_md=body_md,
                created_by=identity.email or identity.user_id,
            )
        finally:
            conn.close()

    @app.get("/api/products/{product_id}/found")
    def api_found(product_id: str, identity: Identity = Depends(get_identity)):
        """ADR 0163 / ADR 0174 §8: candidates and recorded incidents — known noise is not here."""
        conn = _conn()
        try:
            _product(conn, identity.org_id, product_id)
            return {
                "candidates": _candidates(conn, identity.org_id, product_id),
                "incidents": db.list_incident_records(conn, identity.org_id, product_id),
            }
        finally:
            conn.close()

    @app.get("/api/products/{product_id}/log-profile")
    def api_get_log_profile(product_id: str, identity: Identity = Depends(get_identity)):
        conn = _conn()
        try:
            _product(conn, identity.org_id, product_id)
            page = db.get_wiki_page(conn, identity.org_id, "log-profile", product_id)
            return {"profile": json.loads(page["body_md"]) if page else None}
        finally:
            conn.close()

    @app.post(
        "/api/products/{product_id}/log-profile/draft",
        dependencies=[Depends(require_cookie_decider)],
    )
    def api_draft_log_profile(product_id: str, identity: Identity = Depends(require_org_csrf_header)):
        """Returns a draft and stores nothing — a person confirms it via PUT, or dismisses it."""
        conn = _conn()
        try:
            _product(conn, identity.org_id, product_id)
            _require_technical_or_admin(conn, identity.org_id, identity)
            evidence = _evidence(conn, identity.org_id, product_id)
        finally:
            conn.close()
        if not evidence.strip():
            raise HTTPException(status_code=409, detail="Nothing to draft from yet — the product has no baseline written")
        try:
            return {"draft": profile_draft.draft_profile(_log_profile_client(), evidence)}
        except HTTPException:
            raise
        except Exception as exc:  # noqa: BLE001 - a truncated / off-contract reply stores nothing
            raise HTTPException(status_code=502, detail=f"The log-profile draft failed: {exc}")

    @app.put(
        "/api/products/{product_id}/log-profile",
        dependencies=[Depends(require_cookie_decider)],
    )
    def api_confirm_log_profile(
        product_id: str, body: LogProfileRequest, identity: Identity = Depends(require_org_csrf_header)
    ):
        try:
            profile = profile_draft.validate_profile(body.profile)
        except (ValueError, TypeError, re.error) as exc:
            raise HTTPException(status_code=400, detail=f"Invalid log profile: {exc}")
        conn = _conn()
        try:
            _product(conn, identity.org_id, product_id)
            _require_technical_or_admin(conn, identity.org_id, identity)
            db.upsert_wiki_page(
                conn, identity.org_id, scope="log-profile", page_key=product_id,
                body_md=json.dumps(profile), origin="authored", updated_by=identity.user_id,
            )
            return {"profile": profile}
        finally:
            conn.close()
