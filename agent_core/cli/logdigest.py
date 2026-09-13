"""agent-cli logdigest (spec phase-3/10, unit A12): one normalized JSONL digest of a live
test's log file(s) plus the matching Application Insights window, so a coding agent session
reads one file and acts.

One-shot by construction (ADR 0068, VD1): the command reads, writes its own output file(s)
and exits. There is no follow/tail/watch mode and no schedule row. The App Insights read goes
through `observability/azure_monitor.py` only (VD2)."""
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


def _level(word: Optional[str]) -> str:
    return _LEVELS.get((word or "").lower(), "unknown")


def _record(source_path: str, line_no: int, raw: str) -> Optional[Dict[str, Any]]:
    """A new record if `raw` starts one (it carries a timestamp), else None."""
    stripped = raw.strip()
    if stripped.startswith("{"):
        try:
            obj = json.loads(stripped)
        except ValueError:
            obj = None
        if isinstance(obj, dict):
            pick = {k: next((obj[n] for n in names if obj.get(n) not in (None, "")), None) for k, names in _JSON_KEYS.items()}
            ts = _iso(str(pick["ts"])) if pick["ts"] is not None else None
            if ts:
                return {
                    "ts": ts, "source": f"file:{source_path}", "level": _level(str(pick["level"] or "")),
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
    level = _level(level_match.group(1) or level_match.group(2)) if level_match else "unknown"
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


def parse_log_lines(lines: List[str], source_path: str) -> List[Dict[str, Any]]:
    """Pure: log lines in, flat digest records out (VD3/VD6). A line with a timestamp starts
    a record; an indented / traceback line folds into the preceding record's `attrs.stack`;
    anything else is kept as its own `level=unknown` record — never dropped. An unknown
    record takes the previous record's `ts` (flagged `attrs.ts_inferred`) so it sorts in
    place. No I/O."""
    records: List[Dict[str, Any]] = []
    last_ts: Optional[str] = None
    for line_no, raw in enumerate(lines, 1):
        raw = raw.rstrip("\r\n")
        if not raw.strip():
            continue
        record = _record(source_path, line_no, raw)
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
    if provider != "azure":
        notes.append(f"--provider {provider} has no window query yet (v1 reads Azure App Insights only); "
                     "this digest is file-only.")
        return []
    if not args.workspace_id:
        notes.append("No --workspace-id given; this digest is file-only.")
        return []
    # The output is read by an agent session: INFO chatter from the SDK's HTTP logging and the
    # credential seam's monitoring-DB open (alembic) would only cost tokens.
    logging.disable(logging.WARNING)
    try:
        from agent_core.integrations.observability.azure_monitor import query_azure_monitor_window

        return query_azure_monitor_window(
            args.workspace_id, since, until, correlation_id=args.correlation_id,
            max_rows=args.max_rows, problems_only=not args.all,
        )
    except Exception as exc:  # auth, SDK missing, network — the file half is still useful (Review Note 5)
        text = f"{type(exc).__name__}: {exc}"
        if isinstance(exc, ImportError):
            action = ("the Azure SDK is not installed — run it as `uv run --with azure-monitor-query "
                      "agent-cli logdigest …`, or `uv sync --extra azure-observability`")
        elif shutil.which("az") is None:
            action = "the Azure CLI (`az`) is not installed — install it, then run `az login`"
        elif "az login" in text or "CredentialUnavailable" in text or "AADSTS" in text:
            action = "the Azure CLI is not signed in (or the session expired) — run `az login`"
        else:
            action = "check the workspace id, network, and that your Azure account can read the workspace"
        notes.append(f"App Insights was NOT read: {action}. ({text.splitlines()[0][:300]})")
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


def _write_markdown(path: Path, records: List[Dict[str, Any]], jsonl_path: Path, notes: List[str]) -> None:
    total = sum(r["count"] for r in records)
    by_source = Counter()
    by_level = Counter()
    for r in records:
        by_source[_short_source(r["source"])] += r["count"]
        by_level[r["level"]] += r["count"]
    lines = [f"# Log digest — {jsonl_path.name}", ""]
    if notes:
        lines += ["## ⚠️ Read this first", *[f"- {n}" for n in notes], ""]
    lines += [
        f"**Events:** {total} in {len(records)} distinct records", "",
        "**By source:** " + ", ".join(f"`{s}` {n}" for s, n in by_source.most_common()), "",
        "**By level:** " + ", ".join(f"{lvl} {n}" for lvl, n in by_level.most_common()), "",
    ]
    problems = [r for r in records if r["level"] in ("critical", "error", "warning", "unknown")]
    if problems:
        lines.append("## Problems (oldest first)")
        for r in problems[:40]:
            extra = f" ×{r['count']}" if r["count"] > 1 else ""
            corr = f" corr=`{r['correlation_id']}`" if r["correlation_id"] else ""
            exc = f" `{r['exception_signature']}`" if r["exception_signature"] else ""
            lines.append(f"- {r['ts']} {r['level']} `{_short_source(r['source'])}`{exc} {r['message'][:160]}{extra}{corr}")
        if len(problems) > 40:
            lines.append(f"- … {len(problems) - 40} more in the JSONL")
        lines.append("")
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

    records: List[Dict[str, Any]] = []
    for name in args.file or []:
        path = Path(name)
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            print(f"Error: cannot read {name}: {exc}", file=sys.stderr)
            return 1
        file_records = parse_log_lines(text.splitlines(), str(path))
        if since and until:  # VD: file entries are windowed only when both bounds are explicit
            lo, hi = since.isoformat(timespec="milliseconds"), until.isoformat(timespec="milliseconds")
            file_records = [r for r in file_records if r["ts"] is None or lo <= r["ts"] <= hi]
        records += file_records
    if not args.all:  # warning-or-worse by default; unknown (unparseable) lines are never dropped (VD6)
        records = [r for r in records if r["level"] in ("warning", "error", "critical", "unknown")]
    records += cloud  # already problems-only server-side unless --all
    records.sort(key=lambda r: r["ts"] or "")  # stable: same-ts records keep their source order
    records = _collapse(records)

    out = Path(args.out or f"logdigest-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.jsonl")
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as fh:
        for record in records:
            fh.write(json.dumps(record, default=str) + "\n")
    md_path = out.with_suffix(".md")
    _write_markdown(md_path, records, out, notes)

    for note in notes:
        print(f"WARNING: {note}", file=sys.stderr)
    print(f"Read first: {md_path}")
    print(f"Full records: {out} ({len(records)} distinct, {sum(r['count'] for r in records)} events)")
    for source, count in Counter(_short_source(r["source"]) for r in records).most_common():
        print(f"  {source}: {count}")
    return 0
