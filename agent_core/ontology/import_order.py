"""The suggested multi-repo import order, derived from the `repositories` ontology
answer (unit D8, ADR 0095 §2).

Pure and deterministic, same as `compute_completeness` — no DB access, no model. The
order is backends, then the database, then the frontend, then everything else, stable
within each group by the order the repositories were answered in. It is always a
**suggestion**: presenting it and letting a human reorder before `agent_core.agents.
onboarding.RepoOnboarder` runs is unit D8 `tasks/04`'s.
"""

from __future__ import annotations

_ROLE_ORDER = ("backend", "database", "frontend", "other")
_ROLE_RANK = {role: i for i, role in enumerate(_ROLE_ORDER)}


def derive_repo_import_order(repositories: list) -> list:
    """`repositories` is the `record_list` answer's list of item dicts (each carrying
    at least a `role`). Returns the same items reordered: every `backend` first, then
    `database`, then `frontend`, then `other` — stable within each group by the order
    they were answered in. An item with an unrecognized `role` sorts last."""
    indexed = list(enumerate(repositories))
    indexed.sort(key=lambda pair: (_ROLE_RANK.get(pair[1].get("role"), len(_ROLE_ORDER)), pair[0]))
    return [item for _, item in indexed]
