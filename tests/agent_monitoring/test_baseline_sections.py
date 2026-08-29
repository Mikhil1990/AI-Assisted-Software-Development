"""Unit D1 (ADR 0047) — the version-bump rule is a pure content-hash check.

Only the two tests the spec's Success Criteria name ship here: normalization is stable
(same prose in → same hash), and a real edit is detected. The store-level behaviour
(idempotent upsert, version increment) is covered by the spec's manual Evaluation
Criteria, not new coverage here (K7).
"""

from agent_monitoring.baseline_sections import normalize_section_text, section_content_hash

_SECTION = "Section 03 — Context and Scope\n\nThe system talks to GitHub and Slack.\n"


def test_normalization_is_stable():
    base = section_content_hash(_SECTION)
    assert section_content_hash(_SECTION + "\n\n") == base
    assert section_content_hash("  " + _SECTION) == base
    assert section_content_hash(_SECTION.replace("\n", "\r\n")) == base
    assert normalize_section_text(_SECTION).endswith("\n")


def test_real_change_is_detected():
    assert section_content_hash(_SECTION) != section_content_hash(
        _SECTION + "It also reads Confluence."
    )
