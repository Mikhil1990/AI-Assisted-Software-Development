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

## 4. Centralized Agent Core CLI (`agent-cli`)
Instead of copy-pasting raw Python scripts directly into target repositories (which pollutes the directories and creates a versioning nightmare), we have developed a centralized, trigger-agnostic Python SDK (`agent_core`) in the platform's meta-repo.

- **Phase 0 Context Feed (Product Understanding Agent Job):**
  - The **Product Understanding Agent** (`agent_core/agents/product_understanding.py`) is executed first.
  - It analyzes the file paths modified in the git diff, extracts *only* the corresponding dependencies, database rules, and constitutional constraints from the `codebase-map.json` and `product-rules.md`, and delivers this minimal context payload to the Change Impact Agent.
- **Git Diff Collector:** Runs standard terminal commands (`git diff origin/main` or `git diff HEAD~1`) to capture the raw file changes.
- **LLM Prompt Payload:** A simple, high-performance execution pipeline that runs:
  1. `PU_Context = Product_Understanding_Agent(git_diff)`
  2. `Markdown_Report = Change_Impact_Agent(git_diff, PU_Context)`
  3. Outputs the final Markdown report.
- **CLI Entrypoint:** The platform packages this logic into a CLI tool `agent-cli` (mapped to `agent_core/cli.py`), allowing developers to run checks locally:
  ```bash
  uv run agent-cli --local
  ```

---

## 5. The CI Trigger (Composite GitHub Action)
The glue that automates this analysis on every incoming Pull Request on our forked repository.

Instead of copying script files into the target repository, we invoke the platform's `agent_core` SDK via a **lightweight composite GitHub Action** (`github_action/`). The target repository remains completely pristine, containing only its declarative configuration files (`codebase-map.json` and `constitution/product/product-rules.md`).

- `.github/workflows/change-impact.yml` (Reference Workflow):
  - Triggers on `pull_request` events.
  - Checks out the repository.
  - Runs our composite GitHub Action (`uses: .../github_action@v1`) — installs `agent-platform` via pip on the runner and executes `agent-cli` with minimal overhead.
  - Posts the generated report directly back onto the PR thread as a sticky comment.
- **Optional Docker fallback** (`github_action/docker/`): use only when an isolated container is required. Same `agent_core` logic; heavier startup cost.
- **Azure / AWS / GCP**: use `agent_serverless/` adapters (Model B) — same `agent_core` package, different trigger.
