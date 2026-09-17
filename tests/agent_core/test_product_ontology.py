"""Unit D6 (ADR 0071 §1/§3) — the authored ontology artifact loads and validates.

Only the two tests the spec's tasks/01 Evaluation Criteria name ship here: the artifact
loads with every field carrying a question/type/consumed_by, and `field_key` is unique
across the whole artifact (K7).
"""

from agent_core.ontology import load_ontology


def test_load_ontology_every_field_has_question_type_and_consumed_by():
    ontology = load_ontology()
    assert ontology.version == 1
    assert ontology.categories
    for field in ontology.all_fields():
        assert field.question
        assert field.type in {"string", "enum", "list", "bool", "secret_ref"}
        assert field.consumed_by


def test_field_keys_are_unique_across_the_whole_artifact():
    ontology = load_ontology()
    keys = [f.key for f in ontology.all_fields()]
    assert len(keys) == len(set(keys))


def test_every_asked_enum_field_in_v3_offers_other():
    """ADR 0148 — the guarantee ADR 0147 §4 stated but never checked: every enum field
    the interview can still ask (v3, `asked` not false — the only version a live
    interview or a migrated profile loads) has an `"other"` member, so free text an
    "Other" answer produces always has somewhere to land instead of a 422. Guarded here
    so the next enum-backed field cannot ship without it. Covers item fields too (`parts`
    items' `role`)."""
    ontology = load_ontology(version=3)
    checked = []
    for field in ontology.all_fields():
        if not field.asked:
            continue  # connect-flow-written — the interview never asks it
        for f in [field, *(field.item_fields or [])]:
            if f.type == "enum":
                if f.key == "produced_by":
                    continue  # per-part provenance metadata (ADR 0142 §2), never a question option
                assert "other" in (f.enum_values or []), (
                    f"asked enum field {f.key!r} has no 'other' member — typed answers "
                    "to its question would be rejected (ADR 0147 §4 / ADR 0148)"
                )
                checked.append(f.key)
    # The check must actually see the asked enums, not pass vacuously.
    assert set(checked) >= {"cloud_provider", "observability_provider", "ticketing_system", "notification_channel"}

