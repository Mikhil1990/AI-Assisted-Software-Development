"""agent-cli logdigest (spec phase-3/10, unit A12): one normalized JSONL digest of a live
test's log file(s) plus the matching Application Insights window, so a coding agent session
reads one file and acts.

One-shot by construction (ADR 0068, VD1): the command reads, writes its own output file(s)
and exits. There is no follow/tail/watch mode and no schedule row. The App Insights read goes
through `observability/azure_monitor.py` only (VD2).

Spec phase-b/48 (ADR 0174): with `--product-id` the digest also reads that product's signal
memory (`agent_core/logs/store.py`) — a signature never shown before is a **new** candidate, a
`fixed` one that reappears is **returned**, everything already shown or marked `known` collapses
to one count line. The run stays one-shot; the memory lives in the database. Without
`--product-id` nothing here runs and the output is what it always was."""
import argparse
import json
import logging
import re
import shutil
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from agent_core.logs.signature import signature_of

# `2026-09-13T10:00:00.123Z`, `2026-09-13 10:00:00,123`, `[2026-09-13 10:00:00 +0000]`.
_TS_RE = re.compile(
    r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?(?:\s?(?:Z|[+-]\d{2}:?\d{2}))?"
)
_LEVEL_RE = re.compile(
    r"\b(TRACE|DEBUG|VERBOSE|INFO|INFORMATION|NOTICE|WARN|WARNING|ERROR|ERR|SEVERE|FATAL|CRITICAL)\b"
    r"|\blevel[=:]\s*\"?(\w+)",
    re.IGNORECASE,
)
# The vocabulary `azure_monitor._SEVERITY_BY_LEVEL` already uses, so both sources agree.
_LEVELS = {
    "trace": "verbose", "debug": "verbose", "verbose": "verbose",
    "info": "information", "information": "information", "notice": "information",
    "warn": "warning", "warning": "warning",
    "error": "error", "err": "error", "severe": "error",
    "fatal": "critical", "critical": "critical",
}
_CORRELATION_RE = re.compile(
    r"\b(?:x-)?(?:request|req|correlation|corr|trace|operation|op)[_-]?id\"?\s*[=:]\s*\"?([A-Za-z0-9._:-]{4,})",
    re.IGNORECASE,
)
# A logger/service name right after the level: `ERROR [payments.api] ...` or `ERROR payments.api: ...`.
_SERVICE_RE = re.compile(r"^\s*[-:|]?\s*(?:\[([\w.\-/]+)\]|([\w.\-/]+):\s)")
_CONTINUATION_RE = re.compile(
    r"^(?:\s+\S|Traceback \(most recent call last\)|Caused by:|During handling of|The above exception)"
)
_EXCEPTION_RE = re.compile(r"^\s*([A-Za-z_][\w.$]*(?:Error|Exception|Exit|Interrupt|Fault))(?::|\s*$)")
_JSON_KEYS = {
    "ts": ("ts", "timestamp", "time", "@timestamp", "TimeGenerated"),
    "level": ("level", "severity", "levelname", "lvl"),
    "message": ("message", "msg", "text"),
    "correlation_id": ("correlation_id", "request_id", "requestId", "trace_id", "traceId", "operation_id"),
    "service": ("service", "logger", "name", "app"),
}


def _iso(raw: str) -> Optional[str]:
    """A matched timestamp as a UTC ISO string (naive timestamps are read as UTC)."""
    text = raw.strip().replace(",", ".").replace(" ", "T", 1).replace(" ", "")
    text = re.sub(r"Z$", "+00:00", text)
    text = re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", text)
    text = re.sub(r"(\.\d{6})\d+", r"\1", text)
    try:
        value = datetime.fromisoformat(text)
    except ValueError:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds")


def _level(word: Optional[str], remap: Optional[Dict[str, str]] = None) -> str:
    key = (word or "").lower()
    return (remap or {}).get(key) or _LEVELS.get(key, "unknown")


def _record(source_path: str, line_no: int, raw: str, profile: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    """A new record if `raw` starts one (it carries a timestamp), else None. `profile` is the
    product's confirmed log profile (ADR 0174 §6) — parser overrides only; None = generic."""
    profile = profile or {}
    remap, json_keys = profile.get("severity_map"), profile.get("json_keys") or {}
    line_start = profile.get("line_start_re")
    if line_start is not None:
        m = line_start.match(raw)
        if m:
            g = m.groupdict()
            ts = _iso(g["ts"]) if g.get("ts") else None
            if ts:
                corr = _CORRELATION_RE.search(raw)
                return {
                    "ts": ts, "source": f"file:{source_path}", "level": _level(g.get("level"), remap),
                    "message": (g.get("message") or raw).strip(), "correlation_id": corr.group(1) if corr else None,
                    "service": g.get("service"), "exception_signature": None, "attrs": {"line": line_no},
                }
    stripped = raw.strip()
    if stripped.startswith("{"):
        try:
            obj = json.loads(stripped)
        except ValueError:
            obj = None
        if isinstance(obj, dict):
            pick = {
                k: next((obj[n] for n in (*json_keys.get(k, ()), *names) if obj.get(n) not in (None, "")), None)
                for k, names in _JSON_KEYS.items()
            }
            ts = _iso(str(pick["ts"])) if pick["ts"] is not None else None
            if ts:
                return {
                    "ts": ts, "source": f"file:{source_path}", "level": _level(str(pick["level"] or ""), remap),
                    "message": str(pick["message"] or stripped), "correlation_id": pick["correlation_id"],
                    "service": pick["service"], "exception_signature": None,
                    "attrs": {"line": line_no, "json": obj},
                }
    ts_match = _TS_RE.search(raw)
    ts = _iso(ts_match.group(0)) if ts_match else None
    if not ts:
        return None
    rest = raw[ts_match.end():]
    level_match = _LEVEL_RE.search(rest)
    level = _level(level_match.group(1) or level_match.group(2), remap) if level_match else "unknown"
    after_level = rest[level_match.end():] if level_match else rest
    service_match = _SERVICE_RE.match(after_level)
    service = (service_match.group(1) or service_match.group(2)) if service_match else None
    message = after_level[service_match.end():] if service_match else after_level
    corr = _CORRELATION_RE.search(raw)
    return {
        "ts": ts, "source": f"file:{source_path}", "level": level,
        "message": message.strip(" -:|]\t") or stripped,
        "correlation_id": corr.group(1) if corr else None, "service": service,
        "exception_signature": None, "attrs": {"line": line_no},  # raw kept only for unknown lines
    }


def parse_log_lines(lines: List[str], source_path: str, profile: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Pure: log lines in, flat digest records out (VD3/VD6). A line with a timestamp starts
    a record; an indented / traceback line folds into the preceding record's `attrs.stack`;
    anything else is kept as its own `level=unknown` record — never dropped. An unknown
    record takes the previous record's `ts` (flagged `attrs.ts_inferred`) so it sorts in
    place. `profile` (see `_load_profile`) overrides the parser and flags watch-term matches;
    None = today's generic behaviour. No I/O."""
    records: List[Dict[str, Any]] = []
    last_ts: Optional[str] = None
    for line_no, raw in enumerate(lines, 1):
        raw = raw.rstrip("\r\n")
        if not raw.strip():
            continue
        record = _record(source_path, line_no, raw, profile)
        if record is not None:
            records.append(record)
            last_ts = record["ts"]
            continue
        # The closing `pkg.SomeError: msg` of a traceback is unindented; it folds when a stack is open.
        folds = _CONTINUATION_RE.match(raw) or (
            records and "stack" in records[-1]["attrs"] and _EXCEPTION_RE.match(raw)
        )
        if records and "ts_inferred" not in records[-1]["attrs"] and folds:
            prev = records[-1]
            prev["attrs"].setdefault("stack", []).append(raw)
            exc = _EXCEPTION_RE.match(raw)
            if exc:
                prev["exception_signature"] = exc.group(1)
            if not prev["correlation_id"]:
                corr = _CORRELATION_RE.search(raw)
                prev["correlation_id"] = corr.group(1) if corr else None
            continue
        corr = _CORRELATION_RE.search(raw)
        records.append({
            "ts": last_ts, "source": f"file:{source_path}", "level": "unknown", "message": raw.strip(),
            "correlation_id": corr.group(1) if corr else None, "service": None,
            "exception_signature": None, "attrs": {"line": line_no, "raw": raw, "ts_inferred": True},
        })
    return records


def _load_profile(conn, org_id: str, product_id: str, notes: List[str]) -> Optional[Dict[str, Any]]:
    """The product's confirmed log profile (`wiki_pages` scope="log-profile", page_key = product
    id; body is JSON: `watch_terms` [{pattern, why}], `line_start_regex` with named groups
    ts/level/service/message, `json_keys` {ts|level|message|correlation_id|service: [names]},
    `severity_map` {word: level}). Absent → None (the generic parser). A profile that will not
    parse degrades to the generic parser with a note — never a failed run."""
    from agent_monitoring import db as monitoring_db

    page = monitoring_db.get_wiki_page(conn, org_id, "log-profile", product_id)
    if not page:
        return None
    try:
        raw = json.loads(page["body_md"])
        levels = set(_LEVELS.values())
        return {
            "watch": [(re.compile(t["pattern"], re.IGNORECASE), t["pattern"]) for t in raw.get("watch_terms", [])],
            "line_start_re": re.compile(raw["line_start_regex"]) if raw.get("line_start_regex") else None,
            "json_keys": {k: tuple(v) for k, v in (raw.get("json_keys") or {}).items() if k in _JSON_KEYS},
            "severity_map": {str(k).lower(): v for k, v in (raw.get("severity_map") or {}).items() if v in levels},
        }
    except (ValueError, KeyError, TypeError, re.error) as exc:
        notes.append(f"The product's log profile could not be read ({type(exc).__name__}: {str(exc)[:120]}); "
                     "the generic parser was used.")
        return None


def _flag_watch_terms(records: List[Dict[str, Any]], profile: Optional[Dict[str, Any]]) -> None:
    """Mark records a watch term matches (`profile_matched`); a matched record is kept even
    below warning, because the profile says it matters for this product."""
    for r in records:
        text = r["message"] + " " + " ".join((r["attrs"].get("stack") or []))
        hits = [pattern for rx, pattern in (profile or {}).get("watch", []) if rx.search(text)]
        if hits:
            r["profile_matched"] = True
            r["attrs"]["profile_terms"] = hits


_PROBLEM_LEVELS = ("critical", "error", "warning", "unknown")


def _classify(records: List[Dict[str, Any]], stored: Dict[str, dict]) -> List[tuple]:
    """Set `signature` and `signal_state` on every problem record (ADR 0174 §1) and return one
    (hash, readable parts, displayed) per distinct signature for the store. Pure lookup — a
    state, never a rate: `known` and already-`shown` are quiet, a `fixed` one that reappears is
    `returned`, an unseen one is `new`; only the last two are candidates."""
    seen: Dict[str, tuple] = {}
    for r in records:
        if r["level"] not in _PROBLEM_LEVELS and not r.get("profile_matched"):
            continue
        signature_hash, parts = signature_of(r)
        row = stored.get(signature_hash)
        state = "new" if row is None else {"fixed": "returned", "known": "known"}.get(row["state"], "shown")
        r["signature"], r["signal_state"] = signature_hash, state
        seen.setdefault(signature_hash, (signature_hash, parts, state in ("new", "returned")))
    return list(seen.values())


def _parse_window(text: str) -> timedelta:
    match = re.fullmatch(r"(\d+)([smhd])", text.strip())
    if not match:
        raise ValueError(f"--window must look like 30m, 2h, 1d (got {text!r})")
    return timedelta(**{{"s": "seconds", "m": "minutes", "h": "hours", "d": "days"}[match.group(2)]: int(match.group(1))})


def _parse_instant(text: str) -> datetime:
    iso = _iso(text)
    if not iso:
        raise ValueError(f"not an ISO timestamp: {text!r}")
    return datetime.fromisoformat(iso)


def _cloud_records(
    args: argparse.Namespace, since: datetime, until: datetime, notes: List[str]
) -> List[Dict[str, Any]]:
    """The App Insights half. Every failure degrades to no records plus a note (VD4) — except
    an unknown provider, which is a usage error. Notes go to stderr and to the top of the
    `.md` summary, so a session reading only the summary still sees that the cloud half is
    missing and why."""
    provider = args.provider
    from agent_core.integrations.observability.base import _PROVIDERS, query_observability

    if provider not in _PROVIDERS:
        query_observability(provider, "")  # raises the family's own "provider must be one of" ValueError
    if provider not in ("azure", "aws", "gcp"):
        notes.append(f"--provider {provider} has no window query yet (v1 reads azure, aws and gcp); "
                     "this digest is file-only.")
        return []
    if provider == "azure" and not args.workspace_id:
        notes.append("No --workspace-id given; this digest is file-only.")
        return []
    if provider == "aws" and not args.log_group:
        notes.append("No --log-group given; this digest is file-only.")
        return []
    # The output is read by an agent session: INFO chatter from the SDK's HTTP logging and the
    # credential seam's monitoring-DB open (alembic) would only cost tokens.
    logging.disable(logging.WARNING)
    try:
        if provider == "aws":
            from agent_core.integrations.observability.cloudwatch import query_cloudwatch_window

            return query_cloudwatch_window(
                args.log_group, since, until, region=args.region, max_rows=args.max_rows, problems_only=not args.all
            )
        if provider == "gcp":
            from agent_core.integrations.observability.gcp_errors import query_gcp_logging_window

            return query_gcp_logging_window(args.project, since, until, max_rows=args.max_rows, problems_only=not args.all)
        if args.platform_logs:
            from agent_core.integrations.observability.azure_monitor import query_log_analytics_window

            return query_log_analytics_window(args.workspace_id, since, until, max_rows=args.max_rows, problems_only=not args.all)
        from agent_core.integrations.observability.azure_monitor import query_azure_monitor_window

        return query_azure_monitor_window(
            args.workspace_id, since, until, correlation_id=args.correlation_id,
            max_rows=args.max_rows, problems_only=not args.all,
        )
    except Exception as exc:  # auth, SDK missing, network — the file half is still useful (Review Note 5)
        text = f"{type(exc).__name__}: {exc}"
        label = {"aws": "CloudWatch Logs", "gcp": "Cloud Logging"}.get(provider, "App Insights")
        if provider == "azure" and args.platform_logs:
            label = "Log Analytics platform logs"
        if provider == "aws":
            action = ("the AWS SDK is not installed — run `uv sync --extra aws-observability`"
                      if isinstance(exc, ImportError) else
                      "no AWS sign-in found — run `aws sso login` (or `aws configure`), then check --region and --log-group"
                      if "Credentials" in text or "SSO" in text or "token" in text.lower() else
                      "check --log-group, --region, network, and that your AWS identity can read the log group")
        elif provider == "gcp":
            action = ("the Google Cloud Logging SDK is not installed — run `uv sync --extra gcp-observability`"
                      if isinstance(exc, ImportError) else
                      "no Google sign-in found — run `gcloud auth application-default login`"
                      if "DefaultCredentials" in text or "credentials" in text.lower() else
                      "check --project, network, and that your Google account can read the project's logs")
        elif isinstance(exc, ImportError):
            action = ("the Azure SDK is not installed — run it as `uv run --with azure-monitor-query "
                      "agent-cli logdigest …`, or `uv sync --extra azure-observability`")
        elif shutil.which("az") is None:
            action = "the Azure CLI (`az`) is not installed — install it, then run `az login`"
        elif "az login" in text or "CredentialUnavailable" in text or "AADSTS" in text:
            action = "the Azure CLI is not signed in (or the session expired) — run `az login`"
        else:
            action = "check the workspace id, network, and that your Azure account can read the workspace"
        notes.append(f"{label} was NOT read: {action}. ({text.splitlines()[0][:300]})")
        return []
    finally:
        logging.disable(logging.NOTSET)


def _collapse(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Merge records that say the same thing (same source, level, service, message and
    exception) into the first one, with `count`, `attrs.last_ts` and up to five distinct
    `attrs.correlation_ids`. Order is kept by first occurrence."""
    merged: Dict[tuple, Dict[str, Any]] = {}
    for r in records:
        key = (r["source"], r["level"], r["service"], r["message"], r["exception_signature"])
        first = merged.get(key)
        if first is None:
            merged[key] = {**r, "count": 1}
            continue
        first["count"] += 1
        if r["ts"]:
            first["attrs"]["last_ts"] = r["ts"]
        if r["correlation_id"] and r["correlation_id"] != first["correlation_id"]:
            ids = first["attrs"].setdefault("correlation_ids", [])
            if len(ids) < 5 and r["correlation_id"] not in ids:
                ids.append(r["correlation_id"])
    return list(merged.values())


def _short_source(source: str) -> str:
    return "file:" + Path(source[5:]).name if source.startswith("file:") else source


def _problem_line(r: Dict[str, Any], tag: str = "") -> str:
    extra = f" ×{r['count']}" if r["count"] > 1 else ""
    corr = f" corr=`{r['correlation_id']}`" if r["correlation_id"] else ""
    exc = f" `{r['exception_signature']}`" if r["exception_signature"] else ""
    return f"- {r['ts']} {r['level']}{tag} `{_short_source(r['source'])}`{exc} {r['message'][:160]}{extra}{corr}"


def _write_markdown(
    path: Path, records: List[Dict[str, Any]], jsonl_path: Path, notes: List[str], classified: bool = False
) -> None:
    total = sum(r["count"] for r in records)
    by_source = Counter()
    by_level = Counter()
    for r in records:
        by_source[_short_source(r["source"])] += r["count"]
        by_level[r["level"]] += r["count"]
    lines = [f"# Log digest — {jsonl_path.name}", ""]
    if notes:
        lines += ["## ⚠️ Read this first", *[f"- {n}" for n in notes], ""]
    quiet = [r for r in records if r.get("signal_state") in ("known", "shown")]
    if classified:  # ADR 0174 §8: candidates on top, everything already seen as one count line
        by_signature: Dict[str, Dict[str, Any]] = {}  # one line per signal, not per order id
        for r in records:
            if r.get("signal_state") in ("new", "returned"):
                first = by_signature.setdefault(r["signature"], {**r, "count": 0})
                first["count"] += r["count"]
        candidates = list(by_signature.values())
        lines.append("## New or returned after fix")
        for r in candidates[:40]:
            lines.append(_problem_line(r, f" [{r['signal_state']}]"))
        if len(candidates) > 40:
            lines.append(f"- … {len(candidates) - 40} more in the JSONL")
        if not candidates:
            lines.append("No new or returned signals in this window.")
        if quiet:
            lines.append(f"- {sum(r['count'] for r in quiet)} events across {len({r['signature'] for r in quiet})} "
                         "known signals (quieted) — detail in the JSONL")
        lines.append("")
    lines += [
        f"**Events:** {total} in {len(records)} distinct records", "",
        "**By source:** " + ", ".join(f"`{s}` {n}" for s, n in by_source.most_common()), "",
        "**By level:** " + ", ".join(f"{lvl} {n}" for lvl, n in by_level.most_common()), "",
    ]
    problems = [r for r in records if r["level"] in _PROBLEM_LEVELS]
    if classified:
        problems = [r for r in problems if "signal_state" not in r]  # the rest were sorted above
    if problems:
        lines.append("## Problems (oldest first)")
        lines += [_problem_line(r) for r in problems[:40]]
        if len(problems) > 40:
            lines.append(f"- … {len(problems) - 40} more in the JSONL")
        lines.append("")
    elif classified:
        pass
    else:
        lines += ["No warnings or errors in this window.", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def cmd_logdigest(args: argparse.Namespace) -> int:
    if not args.file and not args.provider:
        print("Error: give at least one --file or a --provider.", file=sys.stderr)
        return 2
    try:
        since = _parse_instant(args.since) if args.since else None
        until = _parse_instant(args.until) if args.until else None
        window = _parse_window(args.window)
        notes: List[str] = []
        if args.provider:
            now = datetime.now(timezone.utc)
            cloud = _cloud_records(args, since or (until or now) - window, until or now, notes)
        else:
            cloud = []
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    conn, profile = None, None
    if args.product_id:  # the signal memory and the log profile (ADR 0174); absent → today's digest
        try:
            from agent_monitoring import db as monitoring_db

            conn = monitoring_db.get_connection()
            profile = _load_profile(conn, args.org_id, args.product_id, notes)
        except Exception as exc:  # a broken store must not cost the digest itself
            notes.append(f"The signal memory could not be opened ({type(exc).__name__}: {str(exc)[:160]}); "
                         "every problem is listed as if new and nothing was recorded.")
            conn = None

    records: List[Dict[str, Any]] = []
    for name in args.file or []:
        path = Path(name)
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            print(f"Error: cannot read {name}: {exc}", file=sys.stderr)
            return 1
        file_records = parse_log_lines(text.splitlines(), str(path), profile)
        if since and until:  # VD: file entries are windowed only when both bounds are explicit
            lo, hi = since.isoformat(timespec="milliseconds"), until.isoformat(timespec="milliseconds")
            file_records = [r for r in file_records if r["ts"] is None or lo <= r["ts"] <= hi]
        records += file_records
    if profile:
        _flag_watch_terms(records, profile)
    if not args.all:  # warning-or-worse by default; unknown (unparseable) lines are never dropped (VD6)
        records = [r for r in records if r["level"] in _PROBLEM_LEVELS or r.get("profile_matched")]
    records += cloud  # already problems-only server-side unless --all
    records.sort(key=lambda r: r["ts"] or "")  # stable: same-ts records keep their source order
    records = _collapse(records)

    classified = args.product_id is not None
    if classified:
        from agent_core.logs.store import load_signals, upsert_shown

        try:
            seen = _classify(records, load_signals(conn, args.org_id, args.product_id) if conn else {})
            if conn:
                upsert_shown(conn, args.org_id, args.product_id, seen)
        except Exception as exc:
            classified = False  # states may be half-set; list problems the plain way
            notes.append(f"The signal memory could not be read or written ({type(exc).__name__}: {str(exc)[:160]}).")
        finally:
            if conn:
                conn.close()

    out = Path(args.out or f"logdigest-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.jsonl")
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fh:
        for record in records:
            fh.write(json.dumps(record, default=str) + "\n")
    md_path = out.with_suffix(".md")
    _write_markdown(md_path, records, out, notes, classified)

    for note in notes:
        print(f"WARNING: {note}", file=sys.stderr)
    print(f"Read first: {md_path}")
    print(f"Full records: {out} ({len(records)} distinct, {sum(r['count'] for r in records)} events)")
    for source, count in Counter(_short_source(r["source"]) for r in records).most_common():
        print(f"  {source}: {count}")
    return 0
