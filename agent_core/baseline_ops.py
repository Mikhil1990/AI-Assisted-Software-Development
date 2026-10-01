"""Anchored change lists for baseline sections — the shape-agnostic core (ADR 0169, ADR 0170).

Every agent-drafted arc42 section is planned, not rewritten: the model sees the section as
it is stored and returns `{"ops": [...], "realized_by": [...]}`, and plain code here applies
that list. The core — `validate_ops`, `ops_grounded_in`, `apply_ops` — has no section
branch. A section declares only a `SectionShape` adapter: which op fields name a unit and
its content, how its stored text splits into units, how two contents compare, how changed
units are written back, and which prompt repairs a malformed list.

**A future section producer declares an adapter here and inherits the whole pipeline; it
may not add a whole-section path** (ADR 0170 §6). §10 has no producer and no adapter.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Optional

OPS = ("keep", "add", "amend", "drop")


@dataclass
class Unit:
    """One addressable unit of a stored section — a glossary row or a `##` subsection."""

    key: str  # normalised, for matching an op to it
    label: str  # the stored term / heading, verbatim
    body: str  # the stored definition / subsection body, verbatim
    start: int  # line index of the unit's first line in `Parsed.text`
    end: int  # line index one past its last line


@dataclass
class Parsed:
    text: str  # the stored text, a legacy `{"prose": ...}` blob unwrapped
    units: list[Unit]


class SectionShape:
    """The adapter a section declares. Subclasses fill in the shape-specific parts only."""

    key_field: str
    body_field: str
    repair_prompt: str  # prompt directory under `prompts/baseline/`
    # Normalised keys an add/amend may name (`None` = any), and keys a drop may not remove.
    allowed_keys: Optional[frozenset] = None
    required_keys: frozenset = frozenset()

    def normalize(self, label: str) -> str:
        raise NotImplementedError

    def parse(self, text: str) -> Parsed:
        raise NotImplementedError

    def same(self, unit: Unit, body: str) -> bool:
        raise NotImplementedError

    def body_error(self, body: str) -> Optional[str]:
        """Why this body cannot be written into the shape, or `None`."""
        return None

    def render(
        self, parsed: Parsed, amended: dict[str, str], dropped: set[str], added: list[tuple[str, str]]
    ) -> str:
        raise NotImplementedError


# --- Core ---------------------------------------------------------------------------------


def strip_fence(raw: str) -> str:
    candidate = raw.strip()
    if candidate.startswith("```"):
        # tolerate a fenced ```json … ``` block
        candidate = re.sub(r"^```[a-zA-Z]*\n?|\n?```$", "", candidate).strip()
    return candidate


def _unwrap_legacy(text: str) -> str:
    """The legacy `{"prose": ...}` storage shape (before the JSON contract was parsed)."""
    try:
        obj = json.loads(strip_fence(text))
        if isinstance(obj, dict) and isinstance(obj.get("prose"), str):
            return obj["prose"]
    except (ValueError, TypeError):
        pass
    return text


def validate_ops(raw: str, shape: SectionShape) -> Optional[tuple[list[dict], list[str]]]:
    """Structural check only — the shape the applier needs. `None` means malformed and
    earns the repair call; a well-formed op the applier rejects is not malformed."""
    try:
        obj = json.loads(strip_fence(raw))
    except (ValueError, TypeError):
        return None
    if not isinstance(obj, dict) or not isinstance(obj.get("ops"), list):
        return None
    ops = []
    for op in obj["ops"]:
        if not isinstance(op, dict) or op.get("op") not in OPS:
            return None
        label = op.get(shape.key_field)
        if not isinstance(label, str) or not label.strip():
            return None
        for key in (shape.body_field, "evidence"):
            if op.get(key) is not None and not isinstance(op[key], str):
                return None
        if op["op"] in ("add", "amend") and not (op.get(shape.body_field) or "").strip():
            return None
        ops.append(op)
    realized = obj.get("realized_by") or []
    realized_by = (
        [str(p) for p in realized if isinstance(p, str) and p.strip()]
        if isinstance(realized, list)
        else []
    )
    return ops, realized_by


def ops_grounded_in(ops: list[dict], raw: str, shape: SectionShape) -> bool:
    """Every string of every repaired op appears in the planner's raw reply (whitespace
    normalised, or in its JSON-escaped form) — the repair may not invent an op."""
    haystack = " ".join(raw.split())

    def found(value: str) -> bool:
        plain = " ".join(value.split())
        return plain in haystack or " ".join(json.dumps(value)[1:-1].split()) in haystack

    return all(
        found(op[key])
        for op in ops
        for key in (shape.key_field, shape.body_field, "evidence")
        if isinstance(op.get(key), str) and op[key].strip()
    )


def _doc_strings(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [s for k, v in value.items() for s in [str(k), *_doc_strings(v)]]
    if isinstance(value, list):
        return [s for v in value for s in _doc_strings(v)]
    return []


def apply_ops(
    prior_text: str, parsed: Parsed, ops: list[dict], doc: dict, shape: SectionShape
) -> tuple[str, list[str]]:
    """Apply a change list to the stored section — plain code, no model (ADR 0169 §2,
    ADR 0170 §2). Returns `(text, rejected_reasons)`.

    Stored units keep their order and their bytes unless an op changes them. **If no op
    takes effect, `prior_text` is returned unchanged**, so the content-hash upsert bumps no
    version and stales no signature."""
    corpus = "\n".join(_doc_strings(doc))
    by_key = {u.key: u for u in parsed.units}
    amended: dict[str, str] = {}
    dropped: set[str] = set()
    added: dict[str, tuple[str, str]] = {}
    rejected: list[str] = []

    for op in ops:
        kind, label = op["op"], op[shape.key_field].strip()
        key = shape.normalize(label)
        body = (op.get(shape.body_field) or "").strip()
        if kind == "keep":
            continue
        if kind in ("add", "amend"):
            missing = [s for s in re.findall(r"`([^`]+)`", label + " " + body) if s not in corpus]
            if missing:
                rejected.append(f"{kind} {label!r}: identifier(s) not in the input {missing}")
                continue
            if shape.allowed_keys is not None and key not in shape.allowed_keys:
                rejected.append(f"{kind} {label!r}: not one of this section's {shape.key_field}s")
                continue
            problem = shape.body_error(body)
            if problem:
                rejected.append(f"{kind} {label!r}: {problem}")
                continue
            if kind == "add" and key in added:
                added[key] = (added[key][0], body)
            elif key in by_key:
                if not shape.same(by_key[key], body):
                    amended[key] = body
                dropped.discard(key)
            elif kind == "add":
                added[key] = (label, body)
            elif key in added:
                added[key] = (added[key][0], body)
            else:
                rejected.append(f"amend {label!r}: no such stored {shape.key_field}")
            continue
        # drop
        if not (op.get("evidence") or "").strip():
            rejected.append(f"drop {label!r}: no evidence given")
        elif key in shape.required_keys:
            rejected.append(f"drop {label!r}: a required {shape.key_field} is never dropped")
        elif key in by_key:
            dropped.add(key)
            amended.pop(key, None)
        elif key in added:
            del added[key]
        else:
            rejected.append(f"drop {label!r}: no such stored {shape.key_field}")

    if not (amended or dropped or added):
        return prior_text, rejected
    return shape.render(parsed, amended, dropped, list(added.values())), rejected


# --- Glossary adapter (§12, ADR 0169) -----------------------------------------------------

_UNESCAPED_PIPE = re.compile(r"(?<!\\)\|")
_SEPARATOR_CELL = re.compile(r"^:?-+:?$")


def _cells(line: str) -> list[str]:
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|") and not body.endswith("\\|"):
        body = body[:-1]
    return [c.strip() for c in _UNESCAPED_PIPE.split(body)]


def _cell(value: str) -> str:
    # The planner's string, byte for byte, except what would break the table row.
    return _UNESCAPED_PIPE.sub(r"\\|", value.replace("\r", " ").replace("\n", " ").strip())


class GlossaryShape(SectionShape):
    """A `| Term | Definition |` table keyed by term. Adds go at the end in list order."""

    key_field = "term"
    body_field = "definition"
    repair_prompt = "12-repair"

    def normalize(self, label: str) -> str:
        return label.replace("**", "").replace("`", "").strip().casefold()

    def parse(self, text: str) -> Parsed:
        """The first Markdown table in the stored text. No table → no units, and the
        caller plans a first draft."""
        text = _unwrap_legacy(text)
        units: list[Unit] = []
        seen_header = False
        for i, line in enumerate(text.split("\n")):
            if not line.strip().startswith("|"):
                if seen_header:
                    break
                continue
            cells = _cells(line)
            if not seen_header:
                seen_header = True
                continue
            if all(_SEPARATOR_CELL.match(c) for c in cells if c):
                continue
            units.append(
                Unit(self.normalize(cells[0]), cells[0], " | ".join(cells[1:]), i, i + 1)
            )
        return Parsed(text, units)

    def same(self, unit: Unit, body: str) -> bool:
        return _cell(body) == unit.body

    def render(self, parsed, amended, dropped, added):
        if not parsed.units:
            lines = ["| Term | Definition |", "|---|---|"]
            insert_at = len(lines)
        else:
            lines = parsed.text.split("\n")
            insert_at = parsed.units[-1].start + 1
        lines[insert_at:insert_at] = [f"| {_cell(t)} | {_cell(d)} |" for t, d in added]
        for u in parsed.units:
            if u.key in amended:
                lines[u.start] = f"| {u.label} | {_cell(amended[u.key])} |"
        drop_indices = {u.start for u in parsed.units if u.key in dropped}
        return "\n".join(line for i, line in enumerate(lines) if i not in drop_indices)


# --- Prose adapter (§01, §03, §05, §11 — ADR 0170 §2) --------------------------------------

_HEADING = re.compile(r"^##[ \t]+(.+?)[ \t]*$")


class ProseShape(SectionShape):
    """Markdown keyed by its `##` subsections, with a fixed heading set. An op replaces a
    whole subsection body — no partial-paragraph splicing. Untouched subsections are line
    slices of the stored text; added ones go at the end in the section's heading order."""

    key_field = "heading"
    body_field = "body"
    repair_prompt = "prose-repair"

    def __init__(self, headings: tuple[str, ...]):
        self.headings = headings
        self._canonical = {self.normalize(h): h for h in headings}
        self.allowed_keys = frozenset(self._canonical)
        self.required_keys = self.allowed_keys

    def normalize(self, label: str) -> str:
        return " ".join(label.lstrip("#").split()).casefold()

    def _heading_lines(self, lines: list[str]) -> list[tuple[int, str]]:
        out, in_fence = [], False
        for i, line in enumerate(lines):
            if line.lstrip().startswith("```"):
                in_fence = not in_fence
            elif not in_fence and (m := _HEADING.match(line)):
                out.append((i, m.group(1)))
        return out

    def parse(self, text: str) -> Parsed:
        text = _unwrap_legacy(text)
        lines = text.split("\n")
        heads = self._heading_lines(lines)
        units = []
        for n, (start, label) in enumerate(heads):
            end = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
            units.append(
                Unit(self.normalize(label), label, "\n".join(lines[start + 1 : end]), start, end)
            )
        return Parsed(text, units)

    def same(self, unit: Unit, body: str) -> bool:
        return unit.body.strip() == body.strip()

    def body_error(self, body: str) -> Optional[str]:
        if self._heading_lines(body.split("\n")):
            return "a body may not contain a '## ' heading line"
        return None

    def render(self, parsed, amended, dropped, added):
        lines = parsed.text.split("\n")
        units = parsed.units
        out = lines[: units[0].start] if units else []
        for n, u in enumerate(units):
            if u.key in dropped:
                continue
            if u.key not in amended:
                out += lines[u.start : u.end]
                continue
            out += [lines[u.start], "", *amended[u.key].split("\n")]
            # keep the stored block's separation from what follows it
            if lines[u.end - 1].strip() == "" and u.end - 1 > u.start:
                out.append("")
        if added:
            while out and not out[-1].strip():
                out.pop()
            order = {k: i for i, k in enumerate(self._canonical)}
            for label, body in sorted(added, key=lambda a: order.get(self.normalize(a[0]), len(order))):
                if out:
                    out.append("")
                out += [f"## {self._canonical.get(self.normalize(label), label)}", "", *body.split("\n")]
        return "\n".join(out)


# The registry. **Every agent producer is here; a section without an adapter cannot be
# derived** (`BaselineDeriver.derive` raises). §10 is authored only (ADR 0136 §2) and has none.
SECTION_SHAPES: dict[str, SectionShape] = {
    "01": ProseShape(("Introduction", "Requirements Overview", "Quality Goals", "Stakeholders")),
    "02": ProseShape(("Technical Constraints", "Organizational Constraints", "Conventions")),
    "03": ProseShape(("Business Context", "Technical Context", "External Interfaces")),
    "04": ProseShape(("Technology Decisions", "Top-level Decomposition", "Approaches to Quality Goals", "Organizational Decisions")),
    "05": ProseShape(("Whitebox Overall System", "Building Blocks", "Seams and Contracts")),
    "06": ProseShape(("Runtime Scenarios",)),
    "08": ProseShape(("Domain Concepts", "Design Patterns", "Operational Concepts")),
    "11": ProseShape(("Risks", "Technical Debt", "Mitigations in Progress")),
    "12": GlossaryShape(),
}

REPAIR_PROMPTS = frozenset(s.repair_prompt for s in SECTION_SHAPES.values())
