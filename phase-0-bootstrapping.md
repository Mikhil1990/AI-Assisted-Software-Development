# Phase 0: Project Bootstrapping (Workflow-First)

Instead of building abstract serverless adapters or general platforms, Phase 0 is strictly focused on bootstrapping the concrete developer workflow for **Case 1 (PR Change Impact Report)** and the **Product Understanding (PU) Agent**.

Our target workflow is:
> Developer opens a Pull Request with a code change -> CI triggers the Product Understanding Agent -> PU Agent delivers scoped product/repo context -> Change Impact Agent analyzes the diff with this context -> Script posts a rich Markdown report back to the Pull Request.

Using a real, small, active **open-source repository** as our "guinea pig" is the best way to validate this workflow under authentic conditions with real-world file trees, imports, and API layers.

Here are the concrete setup steps required:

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

## 2. Product Understanding Context Engine (The "Brain" Bootstrap)
Before running the Change Impact analysis, we must generate a structured context representing the repository's rules, schemas, and maps.

- [ ] **Codebase Graph Generation (using `graphify`):** 
  - Run the `graphify` tool/extension on the cloned repository. 
  - This generates a structural map/graph of files, dependencies, database entities, and API endpoints (e.g., `codebase-map.json` or visual graph artifacts).
- [ ] **Initial Product Constitution Authoring:**
  - Create the product-specific rules at `constitution/product/product-rules.md` based on your **Core Constitution** (e.g. simplicity boundaries, forbidden database models, import limitations).
- [ ] **Consolidated Product Memory Map:**
  - Merge the structural `graphify` output with the Product Constitution rules.
  - The **Product Understanding Agent** digests this consolidated map, serving as its core long-term "cognitive memory."

---

## 3. The "Victim" Branch (Required to Open a Pull Request)
To test posting comments on a Pull Request, GitHub requires a Pull Request to exist first. A Pull Request can only be opened if you have a separate branch with changes compared to `main`. 

Therefore, we create a temporary code branch to hold a deliberate, high-risk code change. This triggers the PR workflow so the agent can post its markdown comment directly to the PR thread (with no branch creation for the comment itself).

- **Branch Name:** `test/breaking-change`
- **The Change (e.g., Python candidate):**
  - Modify a core helper function, database model schema, or query service file.
  - *Example:* Rename or remove a field in a SQLModel/Pydantic schema (e.g., changing `is_active` to `active_status`) that is implicitly imported and relied upon in multiple routers and background tasks.
- **Goal:** Provide a broken code diff so our agent can run, trace the imports/dependencies, and comment the results directly on the PR.

---

## 4. The Local Script Runner (`run_check.py`)
A standalone Python script placed in the root of the repository that runs locally or in CI, handling the IO wrapper.

- **Phase 0 Context Feed (Product Understanding Agent Job):**
  - Instead of having the Change Impact Agent scan the entire repository or work blindly, the **Product Understanding Agent** is called first.
  - The PU Agent analyzes the file paths modified in the git diff, extracts *only* the corresponding dependencies, database rules, and constitutional constraints from the consolidated memory, and delivers this minimal context payload to the Change Impact Agent.
- **Git Diff Collector:** Runs standard terminal commands (`git diff origin/main` or `git diff HEAD~1`) to capture the raw file changes.
- **LLM Prompt Payload:** A simple, high-performance script that executes:
  1. `PU_Context = Product_Understanding_Agent(git_diff)`
  2. `Markdown_Report = Change_Impact_Agent(git_diff, PU_Context)`
  3. Outputs the final Markdown report.

---

## 5. The CI Trigger (GitHub Action Workflow)
The glue that automates this analysis on every incoming Pull Request on our forked repository.

- `.github/workflows/change-impact.yml`:
  - Triggers on `pull_request` events.
  - Checks out the repository.
  - Runs `python run_check.py`.
  - Uses an off-the-shelf GitHub Action (such as `marocchino/sticky-pull-request-comment`) to post the script's output markdown directly back onto the PR thread as a sticky comment.
