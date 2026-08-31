"""The authored product ontology (unit D6, ADR 0071 §1/§3/§7).

The ontology is a schema we write, not one the model proposes: categories of fields,
each with a plain-language `question`, a `type`, whether it is `required`, and which
workflow `consumed_by`s it (`none (v1)` when nothing reads it yet — VD3). `tasks/02`'s
interview may only ask about and answer fields already in this artifact; it may never
invent, rename, or drop one (VD1).

Completeness (`compute_completeness`) is a pure function over the loaded schema and the
stored answers — never model-reported (VD7, `A8`) and never cached (Review Note 3).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field as _dc_field
from functools import lru_cache
from pathlib import Path
from typing import Optional

_ONTOLOGY_DIR = Path(__file__).parent
_ALLOWED_TYPES = frozenset({"string", "enum", "list", "bool", "secret_ref"})

# The stored answer value that means "the admin does not know" — a first-class,
# terminal answer state (spec Risks & Open Questions) that leaves the field unanswered
# and visible rather than forcing a wrong value. Represented as a JSON string so it
# round-trips through `value_json` exactly like any other answer.
UNKNOWN_ANSWER = "__unknown__"


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    question: str
    type: str
    required: bool
    consumed_by: str
    enum_values: Optional[list] = None
    help: Optional[str] = None
    detectable: bool = False
    writes_through_to: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "label": self.label,
            "question": self.question,
            "type": self.type,
            "required": self.required,
            "consumed_by": self.consumed_by,
            "enum_values": self.enum_values,
            "help": self.help,
            "detectable": self.detectable,
            "writes_through_to": self.writes_through_to,
        }


@dataclass(frozen=True)
class Category:
    key: str
    label: str
    fields: list = _dc_field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "label": self.label,
            "fields": [f.to_dict() for f in self.fields],
        }


@dataclass(frozen=True)
class Ontology:
    version: int
    categories: list

    def to_dict(self) -> dict:
        return {"version": self.version, "categories": [c.to_dict() for c in self.categories]}

    def field(self, key: str) -> Field:
        for cat in self.categories:
            for f in cat.fields:
                if f.key == key:
                    return f
        raise KeyError(f"no such ontology field: {key!r}")

    def all_fields(self) -> list:
        return [f for cat in self.categories for f in cat.fields]

    def required_fields(self) -> list:
        return [f for f in self.all_fields() if f.required]


def _artifact_path(version: Optional[int]) -> Path:
    v = version if version is not None else 1
    path = _ONTOLOGY_DIR / f"product_ontology.v{v}.json"
    if not path.exists():
        raise FileNotFoundError(f"no ontology artifact for version {v}: {path}")
    return path


def _parse(raw: dict) -> Ontology:
    if "version" not in raw or "categories" not in raw:
        raise ValueError("ontology artifact must have top-level 'version' and 'categories'")

    seen_keys: set = set()
    categories = []
    for cat_raw in raw["categories"]:
        fields = []
        for f_raw in cat_raw.get("fields", []):
            key = f_raw.get("key")
            question = f_raw.get("question")
            ftype = f_raw.get("type")
            consumed_by = f_raw.get("consumed_by")
            if not key:
                raise ValueError(f"field in category {cat_raw.get('key')!r} has no 'key'")
            if key in seen_keys:
                raise ValueError(f"duplicate ontology field_key: {key!r}")
            seen_keys.add(key)
            if not question:
                raise ValueError(f"field {key!r} has no non-empty 'question'")
            if ftype not in _ALLOWED_TYPES:
                raise ValueError(f"field {key!r} has invalid type {ftype!r}; allowed: {_ALLOWED_TYPES}")
            if not consumed_by:
                raise ValueError(f"field {key!r} has no 'consumed_by' (use 'none (v1)')")
            fields.append(
                Field(
                    key=key,
                    label=f_raw.get("label", key),
                    question=question,
                    type=ftype,
                    required=bool(f_raw.get("required", False)),
                    consumed_by=consumed_by,
                    enum_values=f_raw.get("enum_values"),
                    help=f_raw.get("help"),
                    detectable=bool(f_raw.get("detectable", False)),
                    writes_through_to=f_raw.get("writes_through_to"),
                )
            )
        categories.append(Category(key=cat_raw["key"], label=cat_raw.get("label", cat_raw["key"]), fields=fields))

    return Ontology(version=raw["version"], categories=categories)


@lru_cache(maxsize=8)
def _load_cached(version: Optional[int]) -> Ontology:
    path = _artifact_path(version)
    raw = json.loads(path.read_text(encoding="utf-8"))
    return _parse(raw)


def load_ontology(version: Optional[int] = None) -> Ontology:
    """Load and validate the authored ontology artifact. Fails loudly on a malformed
    file (structure, duplicate keys, bad type, missing question/consumed_by) rather
    than at first use — call this at startup, not lazily inside a request handler."""
    return _load_cached(version)


def compute_completeness(ontology: Ontology, answers: list) -> dict:
    """Pure, deterministic completeness (VD7, `A8`) — no DB access, no model.

    `answers` is a list of dicts each carrying at least `field_key` and `value_json`
    (a JSON-encoded value, possibly `UNKNOWN_ANSWER`). An "I don't know" answer counts
    as unanswered and is reported in `missing_required`.
    """
    answered_keys: set = set()
    for row in answers:
        value_json = row.get("value_json")
        if value_json is None:
            continue
        try:
            value = json.loads(value_json)
        except (TypeError, ValueError):
            value = value_json
        if value == UNKNOWN_ANSWER:
            continue
        if value is None or value == "":
            continue
        if row.get("produced_by") == "auto":
            # A detected-but-unconfirmed proposal (unit D6 tasks/02, ADR 0071 §2 /
            # Review Note 4): stored so the admin can see and confirm it, but it must
            # not move the progress bar until they do.
            continue
        answered_keys.add(row["field_key"])

    required = ontology.required_fields()
    by_category = {}
    missing_required = []
    for cat in ontology.categories:
        cat_required = [f for f in cat.fields if f.required]
        cat_answered = [f for f in cat_required if f.key in answered_keys]
        by_category[cat.key] = {
            "answered": len(cat_answered),
            "total": len(cat_required),
            "ratio": (len(cat_answered) / len(cat_required)) if cat_required else 1.0,
        }
        missing_required.extend(f.key for f in cat_required if f.key not in answered_keys)

    total_required = len(required)
    total_answered = len(required) - len(missing_required)
    overall = (total_answered / total_required) if total_required else 1.0

    return {
        "overall": overall,
        "by_category": by_category,
        "missing_required": missing_required,
    }
