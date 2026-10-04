"""What a shipped request changes in the product brain — proposed, never written
(unit D19, ADR 0237 §1, spec phase-b/86 VD9–VD10, VD14).

`propose_close_amendments` asks the model, once per candidate section, for an ADR 0170 change list
against the stored section, keeps only the ops whose `evidence` is a verbatim part of the signed
record, and applies them in code. It returns text; it writes nothing and opens no card — the caller
(`agent_core/cli/close_update.py`) opens one sign-off card per proposal. Imports nothing from
the API layer (architecture review 2026-09-30 #1)."""
import logging
from pathlib import Path
from typing import Any, Dict, Iterable

from agent_core import brain_claims
from agent_core.baseline_ops import SECTION_SHAPES, apply_ops, validate_ops
from agent_monitoring import db as monitoring_db

_log = logging.getLogger(__name__)

# Never 05, 07, 09, 10, 11 (VD9).
CANDIDATE_SECTIONS = ("01", "03", "12", "02", "04", "06", "08")
_CHECKED_SECTIONS = ("01", "03", "12")  # U42's claim check runs on these (VD14)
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


def propose_close_amendments(
    conn, org_id: str, product_id: str, signed_record: str, client: Any = None,
    skip: Iterable[str] = (), merged_code: str = "",
) -> Dict[str, Any]:
    """`{proposals: {section: {...}}, no_change: [section], failures: [{section, reason}]}`.

    A proposal is `{proposed_text, before_text, version, baseline_section_id, evidence, dropped_ops,
    claim_checks}`; `version` is the stored section's version (0 when no row), `claim_checks` is
    null except 01/03/12 (`{"error": …}` when the check failed). Every read is scoped to `org_id`.

    `merged_code` is the second source (ADR 0251): the merged diffs and rewritten repo-docs pages as
    text. Empty → the prompt and the evidence check are exactly as before."""
    system = (_PROMPT_ROOT / "system.md").read_text(encoding="utf-8")
    template = (_PROMPT_ROOT / "propose.md").read_text(encoding="utf-8")
    haystack = _norm(signed_record + "\n" + merged_code)
    doc = {"signed_record": signed_record, "merged_code": merged_code}
    code_section = (
        "\n## The merged code\n\n" + _CODE_WINS_RULE + "\n\n" + merged_code + "\n" if merged_code else ""
    )
    evidence_source = "the signed record or from the merged code" if merged_code else "the signed record"
    out: Dict[str, Any] = {"proposals": {}, "no_change": [], "failures": []}
    llm = None
    for section in (s for s in CANDIDATE_SECTIONS if s not in set(skip)):
        shape = SECTION_SHAPES[section]
        row = monitoring_db.get_baseline_section(conn, org_id, product_id, section)
        before = (row or {}).get("text") or ""
        try:
            llm = llm or _client(client)
            parsed = shape.parse(before)
            user = (
                template.replace("{{SECTION_TITLE}}", _TITLES[section])
                .replace("{{SHAPE_RULES}}", _shape_rules(section, shape))
                .replace("{{SIGNED_RECORD}}", signed_record)
                .replace("{{EVIDENCE_SOURCE}}", evidence_source)
                .replace("{{PRIOR_SECTION}}", parsed.text.strip() if parsed.units else "(none — no text yet)")
                .replace("{{KEY_FIELD}}", shape.key_field)
                .replace("{{BODY_FIELD}}", shape.body_field)
                .replace("{{SECTION}}", section)
                .replace("{{MERGED_CODE_SECTION}}", code_section)  # last: a diff may hold `{{...}}` text
            )
            raw = llm.call(system, user)
            planned = validate_ops(raw or "", shape)
            if planned is None:
                raise ValueError("the change list could not be read")
            ops, _ = planned
            grounded = [
                op for op in ops
                if op["op"] != "keep" and _norm(op.get("evidence") or "") and _norm(op["evidence"]) in haystack
            ]
            dropped = sum(1 for op in ops if op["op"] != "keep") - len(grounded)
            text, rejected = apply_ops(before, parsed, grounded, doc, shape)
            for reason in rejected:
                _log.warning("close proposal %s: op rejected — %s", section, reason)
            dropped += len(rejected)
            if text == before:
                out["no_change"].append(section)
                continue
            proposal = {
                "proposed_text": text, "before_text": before, "version": (row or {}).get("version") or 0,
                "baseline_section_id": (row or {}).get("id"),
                "evidence": [op["evidence"].strip() for op in grounded], "dropped_ops": dropped,
                "claim_checks": None,
            }
            if section in _CHECKED_SECTIONS:
                try:
                    # spec 91 VD8: the same code search as the button, so a name living only in code is
                    # not shown as "not found" on the card
                    with brain_claims.code_search(conn, org_id, product_id) as (docs, search):
                        proposal["claim_checks"] = brain_claims.check_text(
                            conn, org_id, product_id, section, text, llm, docs=docs, search=search
                        )
                    proposal["claim_checks"].pop("search_errors", None)  # already in each mark's reason
                except Exception as exc:  # noqa: BLE001 - the card still opens, saying it could not check
                    proposal["claim_checks"] = {"error": str(exc)}
            out["proposals"][section] = proposal
        except Exception as exc:  # noqa: BLE001 - one section's failure opens no card; the others proceed
            out["failures"].append({"section": section, "reason": str(exc) or type(exc).__name__})
    return out
