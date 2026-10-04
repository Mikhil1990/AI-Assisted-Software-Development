"""What a shipped request changes in the product brain — proposed, never written
(unit D19, ADR 0237 §1, spec phase-b/86 VD9–VD10; the claim check retired by ADR 0254).

`propose_close_amendments` asks the model, once per candidate section, for an ADR 0170 change list
against the stored section, keeps only the ops whose `evidence` is a verbatim part of the merged
code or of a local Mode A finding (ADR 0253, spec phase-b/95 VD1), and applies them in code. It returns text; it writes nothing and opens no card — the caller
(`agent_core/cli/close_update.py`) opens one sign-off card per proposal. Imports nothing from
the API layer (architecture review 2026-09-30 #1)."""
import logging
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from agent_core.baseline_ops import SECTION_SHAPES, apply_ops, validate_ops
from agent_monitoring import db as monitoring_db

_log = logging.getLogger(__name__)

# Never 05, 07, 09, 10, 11 (VD9).
CANDIDATE_SECTIONS = ("01", "03", "12", "02", "04", "06", "08")
_TITLES = {
    "01": "Introduction and Goals", "02": "Architecture Constraints", "03": "Context and Scope",
    "04": "Solution Strategy", "06": "Runtime View", "08": "Crosscutting Concepts", "12": "Glossary",
}
_SECTION_06_RULE = (
    "For this section write **one line per scenario**: its name and a link to its repo-docs page by "
    "key, in the form `workflows/<slug>`. Never restate the scenario's steps — the repo docs own them."
)
_PROMPT_ROOT = Path(__file__).parent / "prompts" / "close_proposals"
_CODE_WINS_RULE = (
    "These are the diffs of what was merged and the repo-docs pages the close re-read rewrote. "
    "When the merged code and the signed record disagree, write what the code does. "
    "Keep the spec's intent as one short sentence only when it differs."
)
_FINDINGS_RULE = (
    "A developer's local check found these statements of this section wrong against the code. "
    "Correct each one to what the code does."
)


def _norm(text: str) -> str:
    return " ".join(text.split())


def _client(client: Any) -> Any:
    if client is not None:
        return client
    from agent_core.cli_config import build_llm_client, config_has_credentials, load_config

    config = load_config(Path(__file__).resolve().parent.parent, agent="baseline_deriver")
    if not config_has_credentials(config):
        raise RuntimeError("no credentials: LLM API key not found in environment or config files")
    return build_llm_client(config)


def _shape_rules(section: str, shape) -> str:
    if section == "12":
        return "The stored section is a `| Term | Definition |` table. Ops are keyed by `term`."
    headings = ", ".join(f"`{h}`" for h in shape.headings)
    rule = f"The headings of this section are: {headings}. Ops are keyed by `heading`."
    return rule + ("\n\n" + _SECTION_06_RULE if section == "06" else "")


def _finding_block(f: dict) -> str:
    quote = f'the brain says: "{f["quote"]}" — ' if f.get("quote") else ""
    return f"Finding {f.get('id')} — {quote}the code: {f.get('code_ref') or ''} — {f.get('note') or ''}"


def propose_close_amendments(
    conn, org_id: str, product_id: str, signed_record: str, client: Any = None,
    skip: Iterable[str] = (), merged_code: str = "", findings: Optional[Dict[str, List[dict]]] = None,
    call_all: bool = True,
) -> Dict[str, Any]:
    """`{proposals: {section: {...}}, no_change, failures: [{section, reason}], calls, dropped_record_only}`.

    A proposal is `{proposed_text, before_text, version, baseline_section_id, evidence, ops,
    dropped_ops, dropped_record_only}`; `version` is the stored section's version (0 when no row).
    Every read is scoped to `org_id`.

    The evidence rule (ADR 0253 §2, spec phase-b/95 VD1): an op is kept only when its `evidence` is
    a verbatim part of `merged_code` (the merged diffs and rewritten repo-docs pages, ADR 0251) →
    label `behaviour`, or of one of this section's `findings`' `code_ref`/`note` (the local Mode A
    build record, VD2) → label `correction`. Code assigns the label; the model's own is ignored. An
    op backed only by the signed record is dropped and counted in `dropped_record_only`; the record
    still goes into the prompt, for wording. `call_all` False (no merged diff, VD3) calls only the
    sections that have a finding."""
    findings = findings or {}
    system = (_PROMPT_ROOT / "system.md").read_text(encoding="utf-8")
    template = (_PROMPT_ROOT / "propose.md").read_text(encoding="utf-8")
    code_hay = _norm(merged_code)
    record_hay = _norm(signed_record)
    code_section = (
        "\n## The merged code\n\n" + _CODE_WINS_RULE + "\n\n" + merged_code + "\n" if merged_code else ""
    )
    out: Dict[str, Any] = {"proposals": {}, "no_change": [], "failures": [], "calls": 0, "dropped_record_only": 0}
    llm = None
    sections = [s for s in CANDIDATE_SECTIONS if s not in set(skip) and (call_all or findings.get(s))]
    for section in sections:
        shape = SECTION_SHAPES[section]
        row = monitoring_db.get_baseline_section(conn, org_id, product_id, section)
        before = (row or {}).get("text") or ""
        mine = findings.get(section) or []
        finding_hays = [_norm(f"{f.get('code_ref') or ''}\n{f.get('note') or ''}") for f in mine]
        finding_section = (
            "\n## Findings from local Mode A\n\n" + _FINDINGS_RULE + "\n\n"
            + "\n".join(_finding_block(f) for f in mine) + "\n" if mine else ""
        )
        doc = {"signed_record": signed_record, "merged_code": merged_code,
               "findings": [f"{f.get('code_ref') or ''}\n{f.get('note') or ''}" for f in mine]}
        try:
            llm = llm or _client(client)
            parsed = shape.parse(before)
            user = (
                template.replace("{{SECTION_TITLE}}", _TITLES[section])
                .replace("{{SHAPE_RULES}}", _shape_rules(section, shape))
                .replace("{{SIGNED_RECORD}}", signed_record)
                .replace("{{PRIOR_SECTION}}", parsed.text.strip() if parsed.units else "(none — no text yet)")
                .replace("{{KEY_FIELD}}", shape.key_field)
                .replace("{{BODY_FIELD}}", shape.body_field)
                .replace("{{SECTION}}", section)
                .replace("{{FINDINGS_SECTION}}", finding_section)
                .replace("{{MERGED_CODE_SECTION}}", code_section)  # last: a diff may hold `{{...}}` text
            )
            out["calls"] += 1
            raw = llm.call(system, user)
            planned = validate_ops(raw or "", shape)
            if planned is None:
                raise ValueError("the change list could not be read")
            ops, _ = planned
            grounded: List[dict] = []
            dropped = record_only = 0
            for op in ops:
                if op["op"] == "keep":
                    continue
                evidence = _norm(op.get("evidence") or "")
                # Review Note 1: the label is where the evidence was found, never what the model wrote
                label = (
                    "behaviour" if evidence and evidence in code_hay
                    else "correction" if evidence and any(evidence in h for h in finding_hays)
                    else None
                )
                if label:
                    grounded.append(dict(op, label=label))
                elif evidence and evidence in record_hay:
                    record_only += 1  # VD1, Review Note 2: the signed record alone never backs an op
                else:
                    dropped += 1
            text, rejected = apply_ops(before, parsed, grounded, doc, shape)
            for reason in rejected:
                _log.warning("close proposal %s: op rejected — %s", section, reason)
            dropped += len(rejected)
            out["dropped_record_only"] += record_only
            if text == before:
                out["no_change"].append(section)
                continue
            # `apply_ops` names a rejected op as "<op> <label!r>: …" — the card lists only ops that took effect
            kept = [
                op for op in grounded
                if not any(r.startswith(f"{op['op']} {op[shape.key_field].strip()!r}:") for r in rejected)
            ]
            proposal = {
                "proposed_text": text, "before_text": before, "version": (row or {}).get("version") or 0,
                "baseline_section_id": (row or {}).get("id"),
                "evidence": [op["evidence"].strip() for op in kept],
                "ops": [
                    {"label": op["label"], "evidence": op["evidence"].strip(), "op": op["op"],
                     "key": op[shape.key_field].strip()}
                    for op in kept
                ],
                "dropped_ops": dropped, "dropped_record_only": record_only,
            }
            out["proposals"][section] = proposal
        except Exception as exc:  # noqa: BLE001 - one section's failure opens no card; the others proceed
            out["failures"].append({"section": section, "reason": str(exc) or type(exc).__name__})
    return out
