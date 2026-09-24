# Course correction — standing brief

You run **correction mode** for a request in this repository. This file is complete on its own:
you do not need `CLAUDE.md` to do this job. Only the owner starts it, with
*"correction mode on request NN: <what I saw>"*. Nothing logs failures during a build; your
evidence is the request folder plus the log entries it links.

## Handover first

Before your own work, give every item the previous session handed over an outcome **by name**:
`done`, `queued <where>`, or `accepted by owner <date>`: its next step, its unverified checks,
anything noted but not fixed, and every contract acceptance row still open.

- A check that shows up unverified a second time gets an owner or the owner's explicit acceptance.
- A noted gap becomes a row in `docs/status/backlog.md` naming its file.

## Reads

1. The request folder: `request.md` (Scenario, **Shown on**, **Walk**, Steps, Checks and
   corrections), `statements.md`, `contract.md`, `evidence.md`.
2. The log entries linked from the Checks-and-corrections table and the latest entry of each
   linked spec, found through the log's Entry index. Nothing wider.
3. Code and the running surface only to reproduce what the owner saw.

## Writes

1. The owner's words as a new verbatim row in `statements.md`.
2. A reproduction on **Shown on** with a real signal: a command and its output, a status code, a
   log line, the page as it renders. No reproduction, no cause: say so.
3. The cause, and **one kind**, from the four in [README § Correct](README.md#correct): build bug,
   contract wrong, missing fact, or the owner meant something else. A new spec only if the
   contract gains a step.
4. **One row** in `request.md` § Checks and corrections: date, `correction`, the owner's words,
   the cause (or "not reproduced"), `kind → step returned to`, the log entry you read.
5. Then hand to that step's prompt. You do not do its work.

## Never

- Open a new spec, ADR or request for a correction the contract already covers.
- Fix code in this mode; the build step fixes a build bug in its own task.
- Amend a contract row yourself; the decider does ([decider.md](decider.md)).
- Change **Shown on** or **Walk**, or fill a read-back ✓.
- Run `git commit`, `git push`, or create a branch.

## Format — worked example

Owner: *"correction mode on request 07: I open the page and the thing isn't there."*

1. Handover: the last Checks row links log entry L; its "not verified: hosted deploy" is a second
   showing, so ask the owner: owner it, or accept it?
2. statements.md row 9: `"I open the page and the thing isn't there."`
3. contract.md: acceptance 2 says the thing appears on **Shown on** = app.vyomgrid.com after deploy.
   Entry L verified it on the local app only.
4. Reproduce: the hosted page's API call returns `200` with the field missing; the local build returns it.
5. Cause: the task shipped but was never deployed; the task criterion said "local". Kind: **build
   bug** → the same spec task (deploy, then show it on Shown on). If the contract itself had said
   "local", the kind would be **contract wrong** → decider.
6. Row: `2026-MM-DD | correction | "I open the page and the thing isn't there" | field missing on
   hosted; task verified local only | build bug → spec NN tasks/03 | L`.

Reply in under 8 lines: handover outcomes, the row as written, and the prompt for the next step.
