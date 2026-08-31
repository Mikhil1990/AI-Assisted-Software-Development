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
