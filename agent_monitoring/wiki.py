"""The product how-to wiki — WikiSkill's curated layer (unit D18, ADR 0112 §6/§7/§8,
spec phase-d/27 `tasks/02`).

This module holds the parts of the wiki that are *not* database access: the structural
guard that keeps a compiled pass away from the authored pages, the starter text the five
authored pages are seeded with, and the first-use seeding routine.

**One wiki per product** (VD3). Every row is scoped by `tenant_id` alone
(`org_id ≡ tenant_id`, VD12). A compiled skill is a `scope='agent:<key>'` row holding a
**view** of this one wiki, never a per-agent wiki of its own — per-agent duplication is
the redundancy the 2026-09-08 AGENTS.md research entry measured as harmful.

**The nine seeded skill rows are OVERWRITABLE SEEDS, not a protected floor** (VD10, D-7).
`tasks/03`'s compile pass may rewrite any seeded line. The seed exists so a tenant with
no completed work still loads exactly what the plugin ships today (spec Review Note 7);
it confers no immunity from the compile. Do not build anything that treats a seeded
`body_md` as immutable.

**Pages 1–5 are the opposite: a compiled pass may never write them** (VD9, spec Review
Note 2). That boundary is enforced *here*, structurally — `AUTHORED_PAGE_KEYS` plus
`guard_wiki_write`, called on every store write — not by a prompt instruction and not by
a code comment. A model rewriting the prose that states who signs and what is forbidden
is the single thing VD9 exists to prevent.

**Nothing here is signed and nothing is stale** (VD10, ADR 0035): no signature column,
no `stale` column, no approval, no decision-queue entry.
"""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Iterator, Tuple

# The five authored product pages (ADR 0112 §6, VD9). Frozen: the write path RAISES when
# asked to store `origin='compiled'` against any of these five `page_key`s.
AUTHORED_PAGE_KEYS: frozenset[str] = frozenset(
    {
        "who_signs",
        "always_ask_never",
        "feature_lifecycle",
        "recurring_skills",
        "brain_pointer",
    }
)

# `scope` value for the five authored pages and the compiled `learned:<kind>` pages.
PRODUCT_SCOPE = "product"

# The `page_key` every `scope='agent:<key>'` row carries.
SKILL_PAGE_KEY = "skill"

# The nine shipped skills — the source of the seed rows. `<repo>/claude_plugin/skills/`.
SKILL_SOURCE_DIR = Path(__file__).resolve().parent.parent / "claude_plugin" / "skills"


class WikiPageOriginError(ValueError):
    """Raised by `guard_wiki_write` when a compiled pass tries to write one of the five
    authored pages (VD9). A `ValueError` subclass so existing `except ValueError`
    handlers in the store layer keep working, but named so a traceback is unambiguous.
    """


def guard_wiki_write(scope: str, page_key: str, origin: str) -> None:
    """The structural guard VD9 requires. Called by `upsert_wiki_page` in both backends
    before any row is written. Raises `WikiPageOriginError` when `origin='compiled'` is
    stored against one of the five authored product pages — a prompt telling a model not
    to touch them is explicitly *not* sufficient (spec Review Note 2)."""
    if origin == "compiled" and scope == PRODUCT_SCOPE and page_key in AUTHORED_PAGE_KEYS:
        raise WikiPageOriginError(
            f"page_key={page_key!r} is an authored product page (ADR 0112 §6, VD9) — "
            "a compiled pass may not write it; pages 1–5 are never a compile target"
        )


# --- Authored-page starter text (ADR 0112 §6) --------------------------------
#
# Short seeds. VD9 names the five: who must sign · Always/Ask/Never that apply everywhere
# · how a feature opens and closes · recurring skills that apply everywhere · where the
# brain lives (a POINTER, never a copy — §B2's standing prohibition).

AUTHORED_PAGE_SEEDS: dict[str, str] = {
    "who_signs": (
        "# Who must sign\n\n"
        "The gates that apply in every repo of this product. A gate is a human decision "
        "on a persona's queue (ADR 0035) — an agent never signs.\n\n"
        "- **Level-1 intake gate** — a work request is admitted, held, or killed before "
        "any planning runs (ADR 0104).\n"
        "- **Closing gate** — the owning persona approves, kills, or recycles the "
        "produced work at terminal close (ADR 0102).\n"
        "- **Seam / block changes** — a change to a product seam needs an ADR and the "
        "affected consumers' sign-off (ADR 0092).\n\n"
        "Edit this page to record the gates and approvers specific to your product.\n"
    ),
    "always_ask_never": (
        "# Always / Ask / Never that apply everywhere\n\n"
        "Product-wide boundaries, independent of work kind or repo.\n\n"
        "## Always\n- Run the existing test suite and report the real result.\n"
        "- Keep docs reconciled with code in the same change.\n\n"
        "## Ask first\n- Any new external surface, contract, or dependency.\n"
        "- Anything that commits, pushes, or publishes.\n\n"
        "## Never\n- Weaken a gate to make a change land.\n"
        "- Commit a materialized (hosted-origin) file.\n\n"
        "Edit this page to record the boundaries specific to your product.\n"
    ),
    "feature_lifecycle": (
        "# How a feature opens and closes\n\n"
        "From intake to terminal close.\n\n"
        "1. **Request** — a human writes a work request with a kind label (ADR 0104).\n"
        "2. **Level-1 gate** — admitted, held, or killed.\n"
        "3. **Planning → build** — the six-agent loop runs; typed packets carry each "
        "hand-off (ADR 0099).\n"
        "4. **Closing gate** — approve, kill, or recycle (ADR 0102).\n"
        "5. **Terminal close** — an `experience_entries` row is written and the compile "
        "may refresh what `<kind>` work has taught us (ADR 0112).\n\n"
        "Edit this page to record the lifecycle specific to your product.\n"
    ),
    "recurring_skills": (
        "# Recurring skills that apply everywhere\n\n"
        "Procedures that are independent of work kind — they hold whatever the request "
        "is.\n\n"
        "- Route to the governing doc slab before editing code.\n"
        "- Locate code through the codebase graph, then read narrowly.\n"
        "- Make the smallest diff that works; a seam requires an ADR.\n"
        "- Verify each checkpoint with an external signal, never self-report.\n\n"
        "Edit this page to record the recurring procedures specific to your product.\n"
    ),
    "brain_pointer": (
        "# Where the brain lives\n\n"
        "The product brain — the ratifiable arc42 pages and the typed block/seam link "
        "map — is a **separate store** (ADR 0092). This page is a **pointer to it, never "
        "a copy**: the brain carries human signatures and this wiki does not, so "
        "duplicating its text here would create an unsigned shadow of signed material.\n\n"
        "Find the brain through the hosted app's product view for this org. Do not paste "
        "brain sections into this page.\n"
    ),
}

assert set(AUTHORED_PAGE_SEEDS) == set(AUTHORED_PAGE_KEYS)


def iter_skill_seed_rows() -> Iterator[Tuple[str, str]]:
    """Yield `(agent_key, body_md)` for each `claude_plugin/skills/*/SKILL.md`, in
    directory-name order. `body_md` is the file's current text, **byte-for-byte** — the
    seed must be identical to what the plugin ships (spec criterion 6)."""
    for skill_dir in sorted(p for p in SKILL_SOURCE_DIR.iterdir() if p.is_dir()):
        skill_md = skill_dir / "SKILL.md"
        if skill_md.is_file():
            yield skill_dir.name, skill_md.read_text()


def ensure_wiki_seeded(conn, org_id: str) -> None:
    """First-use seeding, per tenant. When `org_id` has no `wiki_pages` rows at all,
    create the five authored product pages and the nine `scope='agent:<key>'` skill
    rows. Idempotent: a tenant that already has any row is left untouched, so a compiled
    page-6 or a compile-rewritten skill is never clobbered back to the seed.

    **No `learned:<kind>` page is seeded** — a kind never observed has no page (VD9).
    """
    from agent_monitoring import db

    if db.list_wiki_pages(conn, org_id):
        return
    for page_key, body_md in AUTHORED_PAGE_SEEDS.items():
        db.upsert_wiki_page(
            conn,
            org_id,
            scope=PRODUCT_SCOPE,
            page_key=page_key,
            body_md=body_md,
            origin="authored",
            updated_by=None,
        )
    for agent_key, body_md in iter_skill_seed_rows():
        db.upsert_wiki_page(
            conn,
            org_id,
            scope=f"agent:{agent_key}",
            page_key=SKILL_PAGE_KEY,
            body_md=body_md,
            origin="authored",
            updated_by=None,
        )


def new_wiki_page_id() -> str:
    return str(uuid.uuid4())
