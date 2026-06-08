# Phase 0: Project Bootstrapping (Workflow-First)

Instead of building abstract serverless adapters or general platforms, Phase 0 is strictly focused on bootstrapping the concrete developer workflow for **Case 1 (PR Change Impact Report)**. 

Our target workflow is:
> Developer opens a Pull Request with a code change -> CI runs a local script -> Script analyzes the diff using an LLM -> Script posts a rich Markdown report back to the Pull Request.

Using a real, small, active **open-source repository** as our "guinea pig" is the best way to validate this workflow under authentic conditions with real-world file trees, imports, and API layers.

Here are the only 4 concrete things we need to set up to enable this workflow:

---

## 1. The "Guinea Pig" Open Source Repository
We will select a small, high-quality, open-source repository that represents standard modern architecture.

### Recommended Candidates:
- **Option A (Python):** `tiangolo/full-stack-fastapi-template` (Specifically just the `/backend` folder. Real database schemas, endpoints, CRUD files, and security dependencies.)
- **Option B (Node.js):** `gothinkster/node-express-realworld-example-app` (A robust, medium-sized, production-ready REST API using mongoose or sequelize.)
- **Option C (Next.js):** `shadcn-ui/taxonomy` (An excellent modern full-stack web application with Next.js App Router, Prisma ORM, and Stripe integrations.)

### Setup Action:
* Fork the selected repository to your GitHub profile, then clone it to your local machine. This fork will serve as our test bench.

---

## 2. The "Victim" Branch (Our Test PR)
Inside our forked repository, we will create a branch and introduce a deliberate, high-risk, implicit breaking change. This serves as our constant benchmark case for the Change Impact Agent.

- **Branch Name:** `test/breaking-change`
- **The Change (e.g., Python candidate):**
  - Modify a core helper function, database model schema, or query service file.
  - *Example:* Rename or remove a field in a SQLModel/Pydantic schema (e.g., changing `is_active` to `active_status`) that is implicitly imported and relied upon in multiple routers and background tasks.
- **Goal:** Verify if our agent can successfully trace the imports and file dependencies to predict the downstream blast radius.

---

## 3. The Local Script Runner (`run_check.py`)
A standalone Python script placed in the root of the repository that runs locally or in CI, handling the IO wrapper.

- **Git Diff Collector:** Runs standard terminal commands (`git diff origin/main` or `git diff HEAD~1`) to capture the raw file changes.
- **LLM Prompt Payload:** A simple, high-performance script that sends the diff payload + system instructions to the LLM (OpenAI/Anthropic/Gemini) and prints the raw markdown response.

---

## 4. The CI Trigger (GitHub Action Workflow)
The glue that automates this analysis on every incoming Pull Request on our forked repository.

- `.github/workflows/change-impact.yml`:
  - Triggers on `pull_request` events.
  - Checks out the repository.
  - Runs `python run_check.py`.
  - Uses an off-the-shelf GitHub Action (such as `marocchino/sticky-pull-request-comment`) to post the script's output markdown directly back onto the PR thread as a sticky comment.
