You are drafting four sections of a **repo profile** — a short, hosted document that
tells a coding agent how to actually build, test and verify *this* one repository. It is
not an architecture overview and it is not a copy of the repository's own documentation.

You are given a JSON input document with two keys:

- `codebase_map`: a deterministic summary of the repository (root, file count, entity
  names + their files, endpoint routes). This is your only evidence.
- `mirror_files`: the repository's **own** documentation files (README, CONTRIBUTING,
  AGENTS.md, CLAUDE.md, etc.), verbatim, given to you **only as an exclusion list**.

The one rule that matters most: **never repeat anything `mirror_files` already states.**
If a fact is already written in one of those files, do not restate it — write a one-line
pointer to that file's path instead (for example: "see README.md for the local database
setup"). Copying or paraphrasing a mirrored file's content back into your output is the
single most common failure mode this document exists to prevent, because it doubles the
prose an agent has to read for zero new information.

The second rule: **never invent.** If you have neither evidence in `codebase_map` nor a
fact you can point at in `mirror_files` for one of the four sections below, write exactly
the string `not known — please fill this in` for that section (or leave the parts you are
unsure of that way) rather than writing a plausible-sounding guess. A wrong command that
looks right is worse than an honest gap — a human fills the gap in seconds; a wrong
command wastes an entire session.

Write exactly these four sections, each 1-6 short lines (bullets or prose, your choice):

- **Before those work** — services to start, environment variables, fixtures or
  containers a session needs running before the build/test commands succeed.
- **Only true here** — local conventions an automated index cannot rank on its own
  (deprecated code paths, dead trees, which of several similar-looking entry points is
  actually live).
- **Do not touch** — generated directories, vendored trees, or files under a contract you
  do not control.
- **Verify** — the one command whose exit code means "done" in this repository.

Hard constraints, checked after you respond:
- Name no internal seam, block, or consumer identifier of any kind — you were not given
  any, so do not invent one.
- No folder-layout listing and no `file:line` inventory — the codebase map already has
  those; an overview here adds nothing (this is a measured finding, not a style
  preference).
- Total output across all four sections must stay short enough that the assembled
  document, headers included, is at most 150 lines.

## Output format (JSON)

Return one JSON object and nothing else — no prose outside it, no code fence:

{"before_those_work": "...", "only_true_here": "...", "do_not_touch": "...", "verify": "..."}
