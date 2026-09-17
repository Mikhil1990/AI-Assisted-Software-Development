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
_ALLOWED_TYPES = frozenset({"string", "enum", "list", "bool", "secret_ref", "record_list"})
# `record_list` item fields are restricted to these — no nested `record_list` (unit D8,
# ADR 0095 §1).
_ALLOWED_ITEM_TYPES = _ALLOWED_TYPES - {"record_list"}

# The version a *new* product profile pins to (unit D8, ADR 0095 §4; unit U3, ADR 0140
# §1). `load_ontology()` with no argument keeps resolving to v1 (the artifact-loader's
# own long-standing default, still relied on where no profile exists yet) — this
# constant is for the specific call sites that provision a profile or drive a live
# interview, not a change to that default.
CURRENT_ONTOLOGY_VERSION = 3

# The stored answer value that means "the admin does not know" — a first-class,
# terminal answer state (spec Risks & Open Questions) that leaves the field unanswered
# and visible rather than forcing a wrong value. Represented as a JSON string so it
# round-trips through `value_json` exactly like any other answer.
UNKNOWN_ANSWER = "__unknown__"


@dataclass(frozen=True)
class ItemField:
    """One field inside a `record_list`'s per-item schema (unit D8, ADR 0095 §1) — the
    same `key`/`label`/`question`/`type`/`required` shape as a top-level `Field`, minus
    `consumed_by` (the parent field already carries that)."""

    key: str
    label: str
    question: str
    type: str
    required: bool
    enum_values: Optional[list] = None
    help: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "label": self.label,
            "question": self.question,
            "type": self.type,
            "required": self.required,
            "enum_values": self.enum_values,
            "help": self.help,
        }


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
    item_fields: Optional[list] = None
    # unit U3 (ADR 0140 §1): the plain-language label for each `enum_values` option, read
    # by the SPA's `optionLabel` instead of a hard-coded map. Never set for a field with
    # no `enum_values` — validated below.
    option_labels: Optional[dict] = None
    # unit U3 (ADR 0140 §1): false for the five connect-flow fields the interview must
    # never ask about — they are written only by the connect flows (repo access, cloud
    # binding, GitHub/ADO ids). Defaults true (every other field is askable).
    asked: bool = True
    # ADR 0155: true for a field that feeds a live integration or `org_runtime_config`
    # (a real consumer, not a cosmetic one) — dismissing or "I don't know"-ing it still
    # counts as answered (never blocks), but is reported in `compute_completeness`'s
    # `unresolved_critical` so the UI can warn without blocking. Defaults false
    # ("good to have") for every other field.
    critical: bool = False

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
            "item_fields": [f.to_dict() for f in self.item_fields] if self.item_fields else None,
            "option_labels": self.option_labels,
            "asked": self.asked,
            "critical": self.critical,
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


def _parse_item_fields(parent_key: str, raw_items) -> list:
    """Fail-loud validation of a `record_list` field's per-item schema (unit D8, ADR
    0095 §1): a non-empty list, no duplicate item key (scoped to this field — item keys
    are a separate namespace from top-level field keys), every item has a non-empty
    `question`, and every item's `type` is a scalar (`_ALLOWED_ITEM_TYPES` — no nested
    `record_list`)."""
    if not raw_items or not isinstance(raw_items, list):
        raise ValueError(f"record_list field {parent_key!r} has no non-empty 'item_fields'")

    seen_item_keys: set = set()
    items = []
    for item_raw in raw_items:
        item_key = item_raw.get("key")
        item_question = item_raw.get("question")
        item_type = item_raw.get("type")
        if not item_key:
            raise ValueError(f"record_list field {parent_key!r} has an item with no 'key'")
        if item_key in seen_item_keys:
            raise ValueError(
                f"record_list field {parent_key!r} has duplicate item key {item_key!r}"
            )
        seen_item_keys.add(item_key)
        if not item_question:
            raise ValueError(
                f"record_list field {parent_key!r} item {item_key!r} has no non-empty 'question'"
            )
        if item_type not in _ALLOWED_ITEM_TYPES:
            raise ValueError(
                f"record_list field {parent_key!r} item {item_key!r} has invalid type "
                f"{item_type!r}; allowed: {_ALLOWED_ITEM_TYPES}"
            )
        items.append(
            ItemField(
                key=item_key,
                label=item_raw.get("label", item_key),
                question=item_question,
                type=item_type,
                required=bool(item_raw.get("required", False)),
                enum_values=item_raw.get("enum_values"),
                help=item_raw.get("help"),
            )
        )
    return items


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

            item_fields = None
            if ftype == "record_list":
                item_fields = _parse_item_fields(key, f_raw.get("item_fields"))

            enum_values = f_raw.get("enum_values")
            option_labels = f_raw.get("option_labels")
            if option_labels is not None:
                if not isinstance(option_labels, dict):
                    raise ValueError(f"field {key!r} option_labels must be an object")
                bad = set(option_labels) - set(enum_values or [])
                if bad:
                    raise ValueError(
                        f"field {key!r} option_labels has keys not in enum_values: {sorted(bad)}"
                    )

            asked = f_raw.get("asked", True)
            if not isinstance(asked, bool):
                raise ValueError(f"field {key!r} 'asked' must be a boolean")

            critical = f_raw.get("critical", False)
            if not isinstance(critical, bool):
                raise ValueError(f"field {key!r} 'critical' must be a boolean")

            fields.append(
                Field(
                    key=key,
                    label=f_raw.get("label", key),
                    question=question,
                    type=ftype,
                    required=bool(f_raw.get("required", False)),
                    consumed_by=consumed_by,
                    enum_values=enum_values,
                    help=f_raw.get("help"),
                    detectable=bool(f_raw.get("detectable", False)),
                    writes_through_to=f_raw.get("writes_through_to"),
                    item_fields=item_fields,
                    option_labels=option_labels,
                    asked=asked,
                    critical=critical,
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


def _record_list_missing_items(field: Field, value) -> list:
    """The `<field_key>[<index>].<item_key>` entries for a `record_list` answer's
    incomplete items (unit D8, ADR 0095 §1) — required item-fields only, `UNKNOWN_ANSWER`
    and empty treated as unanswered, same as a scalar field."""
    required_item_keys = [i.key for i in (field.item_fields or []) if i.required]
    missing = []
    for idx, item in enumerate(value):
        item = item if isinstance(item, dict) else {}
        for item_key in required_item_keys:
            v = item.get(item_key)
            if v is None or v == "" or v == UNKNOWN_ANSWER:
                missing.append(f"{field.key}[{idx}].{item_key}")
    return missing


def compute_completeness(ontology: Ontology, answers: list) -> dict:
    """Pure, deterministic completeness (VD7, `A8`) — no DB access, no model.

    `answers` is a list of dicts each carrying at least `field_key` and `value_json`
    (a JSON-encoded value, possibly `UNKNOWN_ANSWER`). An "I don't know" answer (ADR
    0155) now always counts as answered — it never blocks `missing_required`, for any
    field. When the field is `critical` (feeds a live integration or
    `org_runtime_config`, not a cosmetic one), it is instead reported in
    `unresolved_critical` — a non-blocking warning signal, never a completeness gate.
    A non-critical ("good to have") field resolved this way produces no signal at all.

    A `record_list` field (unit D8, ADR 0095 §1) counts as answered when its value is a
    list with **≥1 item** and every item has every `required` item-field answered; an
    incomplete item is reported per-item as `"<field_key>[<index>].<item_key>"` rather
    than the bare field key. No `record_list` field is `critical` today, so per-item
    "I don't know" handling is unchanged (still counts as missing, not `unresolved_critical`).
    """
    field_by_key = {f.key: f for f in ontology.all_fields()}
    answered_keys: set = set()
    record_list_missing: dict = {}
    unresolved_critical: list = []

    for row in answers:
        value_json = row.get("value_json")
        if value_json is None:
            continue
        try:
            value = json.loads(value_json)
        except (TypeError, ValueError):
            value = value_json
        if row.get("produced_by") == "auto":
            # A detected-but-unconfirmed proposal (unit D6 tasks/02, ADR 0071 §2 /
            # Review Note 4): stored so the admin can see and confirm it, but it must
            # not move the progress bar until they do.
            continue

        field_key = row["field_key"]
        field = field_by_key.get(field_key)
        if field is not None and field.type == "record_list":
            if not isinstance(value, list) or len(value) == 0:
                continue
            missing_items = _record_list_missing_items(field, value)
            if missing_items:
                record_list_missing[field_key] = missing_items
            else:
                answered_keys.add(field_key)
            continue

        if value == UNKNOWN_ANSWER:
            # ADR 0155: "I don't know" now always counts as answered — it no longer
            # blocks `missing_required` for any field. A critical field still gets a
            # non-blocking warning via `unresolved_critical`.
            answered_keys.add(field_key)
            if field is not None and field.critical:
                unresolved_critical.append(field_key)
            continue
        if value is None or value == "":
            continue
        answered_keys.add(field_key)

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
        for f in cat_required:
            if f.key in answered_keys:
                continue
            missing_required.extend(record_list_missing.get(f.key, [f.key]))

    total_required = len(required)
    total_answered = len(required) - len([f for f in required if f.key not in answered_keys])
    overall = (total_answered / total_required) if total_required else 1.0

    return {
        "overall": overall,
        "by_category": by_category,
        "missing_required": missing_required,
        "unresolved_critical": unresolved_critical,
    }
