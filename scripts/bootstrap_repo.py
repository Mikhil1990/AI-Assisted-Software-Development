#!/usr/bin/env python3
"""Automated, repeatable bootstrap script for Phase 0 setup on any repository."""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

# Path to the meta-repo (current directory)
META_REPO_ROOT = Path(__file__).parent.parent.resolve()


def run_command(cmd: List[str], cwd: Path) -> Tuple[int, str, str]:
    """Run a shell command and return exit code, stdout, stderr."""
    try:
        res = subprocess.run(
            cmd, cwd=str(cwd), capture_output=True, text=True, check=False
        )
        return res.returncode, res.stdout, res.stderr
    except Exception as e:
        return -1, "", str(e)


def load_llm_config() -> Dict[str, Any]:
    """Load Fireworks LLM config from environment or config/local.json."""
    config = {
        "api_key": os.environ.get("FIREWORKS_API_KEY"),
        "model": os.environ.get("FIREWORKS_MODEL", "accounts/fireworks/models/qwen3p7-plus"),
        "api_url": os.environ.get("FIREWORKS_API_URL", "https://api.fireworks.ai/inference/v1/chat/completions"),
    }

    # Try loading from local.json
    local_json_path = META_REPO_ROOT / "config" / "local.json"
    if local_json_path.is_file():
        try:
            with open(local_json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                llm_data = data.get("llm", {})
                if not config["api_key"]:
                    config["api_key"] = llm_data.get("api_key")
                if llm_data.get("model"):
                    config["model"] = llm_data.get("model")
                if llm_data.get("api_url"):
                    config["api_url"] = llm_data.get("api_url")
        except Exception:
            pass

    return config


def call_fireworks(config: Dict[str, Any], system_prompt: str, user_content: str) -> str:
    """Call Fireworks API with system and user prompts."""
    import requests

    if not config["api_key"]:
        raise ValueError("FIREWORKS_API_KEY is missing.")

    headers = {
        "Authorization": f"Bearer {config['api_key']}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": config["model"],
        "max_tokens": 4000,
        "temperature": 0.3,  # Lower temperature for structured extraction/generation
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
    }

    response = requests.post(config["api_url"], headers=headers, json=payload, timeout=90)
    if response.status_code == 200:
        data = response.json()
        return data["choices"][0]["message"]["content"]
    else:
        raise RuntimeError(f"Fireworks API returned status code {response.status_code}: {response.text}")


def parse_github_url(url: str) -> Tuple[str, str]:
    """Parse owner and repo name from GitHub URL."""
    # Match patterns like https://github.com/owner/repo or git@github.com:owner/repo
    match = re.search(r"github\.com[:/]([^/]+)/([^/.]+)(?:\.git)?", url)
    if not match:
        raise ValueError(f"Could not parse GitHub owner and repo from URL: {url}")
    return match.group(1), match.group(2)


def setup_fork_and_clone(repo_url: str, clone_dir_arg: str | None) -> Tuple[Path, str]:
    """Fork the repository using gh CLI and clone it locally."""
    owner, repo_name = parse_github_url(repo_url)
    print(f"Detected repository: {owner}/{repo_name}")

    # Determine clone directory
    if clone_dir_arg:
        clone_dir = Path(clone_dir_arg).resolve()
    else:
        # Default to sibling directory of the meta-repo
        clone_dir = META_REPO_ROOT.parent / repo_name

    print(f"Target clone directory: {clone_dir}")

    # 1. Fork the repository (non-blocking if already forked)
    print(f"Forking {owner}/{repo_name} to your GitHub profile...")
    code, out, err = run_command(["gh", "repo", "fork", f"{owner}/{repo_name}", "--clone=false"], META_REPO_ROOT)
    if code != 0 and "already exists" not in err and "already exists" not in out:
        print(f"Warning/Error during fork: {err or out}")

    # 2. Get user's GitHub username to construct the fork URL
    print("Fetching your GitHub username...")
    code, out, err = run_command(["gh", "api", "user", "-q", ".login"], META_REPO_ROOT)
    if code != 0 or not out.strip():
        raise RuntimeError(f"Could not fetch GitHub username: {err or out}")
    username = out.strip()
    fork_url = f"https://github.com/{username}/{repo_name}.git"
    print(f"Your fork URL: {fork_url}")

    # 3. Clone the fork if it doesn't exist
    if clone_dir.is_dir():
        print(f"Directory {clone_dir} already exists. Skipping clone.")
    else:
        print(f"Cloning fork to {clone_dir}...")
        code, out, err = run_command(["git", "clone", fork_url, str(clone_dir)], META_REPO_ROOT)
        if code != 0:
            raise RuntimeError(f"Failed to clone fork: {err or out}")

    # Verify remote points to the fork
    code, out, err = run_command(["git", "remote", "-v"], clone_dir)
    print(f"Git remotes for cloned repository:\n{out}")

    return clone_dir, username


def run_graphify_extraction(clone_dir: Path, scan_root: str, llm_config: Dict[str, Any]) -> Path:
    """Run Graphify extraction on the cloned repository."""
    scan_path = clone_dir / scan_root
    if not scan_path.exists():
        raise FileNotFoundError(f"Scan root {scan_path} does not exist.")

    graph_json_path = scan_path / "graphify-out" / "graph.json"
    if graph_json_path.is_file():
        print(f"Found existing graph.json at {graph_json_path}. Skipping Graphify extraction to avoid rate limits.")
        return graph_json_path

    # 1. Ensure global ~/.graphify/providers.json is configured with fireworks
    global_providers_dir = Path.home() / ".graphify"
    global_providers_dir.mkdir(parents=True, exist_ok=True)
    global_providers_path = global_providers_dir / "providers.json"
    
    providers_data = {}
    if global_providers_path.is_file():
        try:
            with open(global_providers_path, "r", encoding="utf-8") as f:
                providers_data = json.load(f)
        except Exception:
            pass

    providers_data["fireworks"] = {
        "base_url": "https://api.fireworks.ai/inference/v1",
        "default_model": "accounts/fireworks/models/qwen3p7-plus",
        "env_key": "FIREWORKS_API_KEY",
        "pricing": {"input": 0.40, "output": 1.60},
        "temperature": 0,
        "vision": True
    }

    try:
        with open(global_providers_path, "w", encoding="utf-8") as f:
            json.dump(providers_data, f, indent=2)
        print(f"Configured global Graphify provider at {global_providers_path}")
    except Exception as e:
        print(f"Warning: Could not write global providers.json: {e}")

    print(f"Running Graphify extraction on {scan_path}...")
    
    # Set environment variables for the command
    env = os.environ.copy()
    env["FIREWORKS_API_KEY"] = llm_config["api_key"]

    # Run graphify extract with fireworks backend
    try:
        res = subprocess.run(
            [
                "uv",
                "run",
                "--directory",
                str(META_REPO_ROOT / "tools" / "graphify"),
                "graphify",
                "extract",
                str(scan_path),
                "--no-cluster",
                "--backend",
                "fireworks",
                "--max-concurrency",
                "1"  # Sequential execution to avoid Fireworks 429 rate limits
            ],
            capture_output=True,
            text=True,
            check=False,
            env=env
        )
        code, out, err = res.returncode, res.stdout, res.stderr
    except Exception as e:
        code, out, err = -1, "", str(e)

    if code != 0:
        raise RuntimeError(f"Graphify extraction failed: {err or out}")

    if not graph_json_path.is_file():
        raise FileNotFoundError(f"Expected graph.json not found at {graph_json_path}")

    print(f"Graphify extraction completed successfully. Output at {graph_json_path}")
    return graph_json_path


def generate_codebase_map(graph_json_path: Path, clone_dir: Path, scan_root: str) -> Path:
    """Normalize graph.json to codebase-map.json using the adapter script."""
    output_map_path = clone_dir / "codebase-map.json"
    print(f"Generating codebase-map.json at {output_map_path}...")

    code, out, err = run_command(
        [
            sys.executable,
            str(META_REPO_ROOT / "scripts" / "graphify_to_codebase_map.py"),
            str(graph_json_path),
            "-o",
            str(output_map_path),
            "--root",
            scan_root,
        ],
        META_REPO_ROOT,
    )
    if code != 0:
        raise RuntimeError(f"Failed to generate codebase-map.json: {err or out}")

    print(out.strip())
    return output_map_path


def generate_product_constitution(
    clone_dir: Path, codebase_map_path: Path, repo_name: str, llm_config: Dict[str, Any]
) -> Path:
    """Generate or copy the product constitution rules."""
    target_rules_dir = clone_dir / "constitution" / "product"
    target_rules_dir.mkdir(parents=True, exist_ok=True)
    target_rules_path = target_rules_dir / "product-rules.md"

    # Special case: if dotnet/eShop, we can copy the pre-drafted template
    if "eshop" in repo_name.lower():
        template_path = (
            META_REPO_ROOT
            / "specs"
            / "phase-0"
            / "03-product-constitution"
            / "templates"
            / "eshop-product-rules.md"
        )
        if template_path.is_file():
            print(f"Copying pre-drafted eShop product rules to {target_rules_path}...")
            shutil.copy(template_path, target_rules_path)
            return target_rules_path

    # General case: Use LLM to generate customized product rules based on codebase map
    print(f"Generating customized product rules for {repo_name} using Fireworks API...")
    with open(codebase_map_path, "r", encoding="utf-8") as f:
        codebase_map = json.load(f)

    # Summarize map to fit context window comfortably
    files_summary = [f["path"] for f in codebase_map.get("files", [])[:30]]
    endpoints_summary = [
        f"{ep.get('method', 'GET')} {ep.get('path')}"
        for ep in codebase_map.get("endpoints", [])[:15]
    ]
    entities_summary = [
        f"{ent.get('name')} (in {ent.get('file')})"
        for ent in codebase_map.get("entities", [])[:15]
    ]

    system_prompt = """You are an expert Software Architect and Product Understanding Agent.
Your task is to author a professional, highly specific 'Product Constitution' (product-rules.md) for a given codebase.

You must output a single Markdown document with exactly the following 7 sections:
1. # Product Overview — What the application does and its core domain.
2. # Repository Layout — Key directories and where important layers live.
3. # Knowledge Map — Pointers to critical files, models, and controllers.
4. # Data & Schema Rules — Database model naming, migrations, and conventions.
5. # API Rules — Routing conventions, HTTP methods, and controller patterns.
6. # Guardrails — Three tables: 'Always Do', 'Ask First', and 'Never Do' with specific rules.
7. # Change Impact Hints — Known high-risk patterns (e.g. how renaming a model field impacts other services).

Make the rules extremely specific to the files, endpoints, and entities provided. Do not use generic placeholders.
"""

    user_content = f"""Please generate the 'product-rules.md' for the repository '{repo_name}'.

Here is a summary of the codebase map:
- Scan Root: {codebase_map.get('root')}
- Sample Files: {files_summary}
- Sample Endpoints: {endpoints_summary}
- Sample Entities: {entities_summary}

Be thorough, professional, and highly specific to the stack detected from the file extensions (e.g. C#/.NET, Python, Node.js, etc.).
"""

    try:
        rules_md = call_fireworks(llm_config, system_prompt, user_content)
        target_rules_path.write_text(rules_md, encoding="utf-8")
        print(f"Custom product rules successfully generated and saved to {target_rules_path}")
    except Exception as e:
        print(f"Warning: Failed to generate custom rules via LLM: {e}. Using a fallback template.")
        fallback_content = f"""# Product Constitution: {repo_name}

## Product Overview
A software application bootstrapped for Phase 0 change impact analysis.

## Repository Layout
- `src/` or root: Source code files.
- `constitution/product/`: Product constitution and rules.

## Knowledge Map
Refer to `codebase-map.json` at the repository root for the full dependency graph.

## Data & Schema Rules
- Follow existing database/model naming conventions.
- Keep schemas clean and simple.

## API Rules
- Follow existing routing conventions.

## Guardrails
### Always Do
- Run local checks before pushing.
- Keep functions focused and simple.

### Ask First
- Introduce new dependencies.
- Rename core schema fields.

### Never Do
- Commit secrets or API keys.
- Bypass CI checks.

## Change Impact Hints
- Renaming core schema/model fields will break downstream endpoints and serializers.
"""
        target_rules_path.write_text(fallback_content, encoding="utf-8")

    return target_rules_path


def copy_runner_templates(clone_dir: Path):
    """Copy pu_context.py and run_check.py templates to the cloned repo root."""
    print("Copying pu_context.py and run_check.py templates to cloned repository root...")
    
    pu_template = META_REPO_ROOT / "templates" / "pu_context.py"
    run_template = META_REPO_ROOT / "templates" / "run_check.py"

    if not pu_template.is_file() or not run_template.is_file():
        raise FileNotFoundError("Templates for pu_context.py or run_check.py are missing in the meta-repo.")

    shutil.copy(pu_template, clone_dir / "pu_context.py")
    shutil.copy(run_template, clone_dir / "run_check.py")

    # Make run_check.py executable
    try:
        (clone_dir / "run_check.py").chmod(0o755)
    except Exception:
        pass

    # Create a requirements-run-check.txt inside the cloned repo
    reqs_path = clone_dir / "requirements-run-check.txt"
    reqs_path.write_text("requests>=2.31.0\n", encoding="utf-8")
    print(f"Created requirements-run-check.txt at {reqs_path}")


def setup_ci_workflow(clone_dir: Path):
    """Create the GitHub Actions workflow file in the cloned repository."""
    workflow_dir = clone_dir / ".github" / "workflows"
    workflow_dir.mkdir(parents=True, exist_ok=True)
    workflow_path = workflow_dir / "change-impact.yml"

    workflow_content = """# Change Impact Analysis CI Trigger Workflow (Model A)
# Reference: https://github.com/Mikhil1990/AI-Assisted-Software-Development/blob/main/specs/phase-0/06-ci-trigger/spec-plan.md

name: Change Impact Analysis

on:
  pull_request:
    types: [opened, synchronize, reopened]

permissions:
  contents: read
  pull-requests: write

jobs:
  impact:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0

      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"

      - name: Install run_check dependencies
        run: |
          pip install -r requirements-run-check.txt

      - name: Run change impact analysis
        env:
          FIREWORKS_API_KEY: ${{ secrets.FIREWORKS_API_KEY }}
          FIREWORKS_MODEL: accounts/fireworks/models/qwen3p7-plus
          FIREWORKS_API_URL: https://api.fireworks.ai/inference/v1/chat/completions
        run: |
          python run_check.py --base ${{ github.base_ref }} | tee impact-report.md

      - name: Post PR comment
        uses: marocchino/sticky-pull-request-comment@v2
        with:
          header: change-impact
          path: impact-report.md
"""
    workflow_path.write_text(workflow_content, encoding="utf-8")
    print(f"Created GitHub Actions workflow at {workflow_path}")


def select_and_apply_breaking_change(
    clone_dir: Path, codebase_map_path: Path, llm_config: Dict[str, Any]
) -> Dict[str, Any]:
    """Use LLM to select a breaking change from codebase-map.json and apply it on a new branch."""
    print("Selecting a breaking change using Fireworks API...")
    with open(codebase_map_path, "r", encoding="utf-8") as f:
        codebase_map = json.load(f)

    # Summarize map to fit context window comfortably
    files = [f["path"] for f in codebase_map.get("files", [])[:30]]
    entities = [
        {"name": ent.get("name"), "file": ent.get("file"), "fields": ent.get("fields", [])[:5]}
        for ent in codebase_map.get("entities", [])[:15]
    ]

    system_prompt = """You are an expert QA Engineer and Code Analyzer.
Your task is to select a highly effective, single-file breaking change to introduce into a repository for testing a Change Impact Agent.

The change must be a simple, realistic modification (like renaming or removing a field in a model or schema) that will break downstream files that import or reference it.

You MUST return a JSON object with EXACTLY the following keys (no markdown formatting, no extra text, just the raw JSON):
{
  "file_to_modify": "relative/path/to/file",
  "old_string": "exact string to replace",
  "new_string": "new string to replace it with",
  "description": "Short description of the breaking change",
  "expected_downstream": ["list", "of", "expected", "downstream", "files", "affected"],
  "expected_impact": "Detailed description of why this breaks the application downstream."
}
"""

    user_content = f"""Please select a breaking change based on these files and entities:
Files: {files}
Entities: {entities}

Choose a file that exists and has a clear definition we can modify. Make sure the old_string matches exactly what would be found in that file.
"""

    try:
        res_text = call_fireworks(llm_config, system_prompt, user_content)
        # Strip any markdown code fences if present
        res_text = re.sub(r"```json\s*|\s*```", "", res_text).strip()
        change_info = json.loads(res_text)
    except Exception as e:
        print(f"Warning: Failed to select breaking change via LLM: {e}. Using a fallback breaking change for eShop.")
        # Fallback breaking change for dotnet/eShop
        change_info = {
            "file_to_modify": "src/Catalog.API/Model/CatalogItem.cs",
            "old_string": "public decimal Price { get; set; }",
            "new_string": "public decimal CatalogItemPrice { get; set; }",
            "description": "Rename Price to CatalogItemPrice in CatalogItem model",
            "expected_downstream": [
                "src/Catalog.API/Controllers/CatalogController.cs",
                "src/Ordering.API/Services/OrderingService.cs"
            ],
            "expected_impact": "Renaming Price will break CatalogController which serializes CatalogItem, and OrderingService which references Price during order creation."
        }

    file_path = clone_dir / change_info["file_to_modify"]
    if not file_path.is_file():
        print(f"Warning: Selected file {file_path} does not exist. Searching for a fallback file...")
        # Fallback search: try to find CatalogItem.cs or another common file
        possible_files = list(clone_dir.glob("**/CatalogItem.cs"))
        if possible_files:
            file_path = possible_files[0]
            change_info["file_to_modify"] = str(file_path.relative_to(clone_dir))
            change_info["old_string"] = "public decimal Price { get; set; }"
            change_info["new_string"] = "public decimal CatalogItemPrice { get; set; }"
        else:
            raise FileNotFoundError(f"Could not find file to modify: {file_path}")

    print(f"Selected breaking change:\n{json.dumps(change_info, indent=2)}")

    # 1. Create and checkout test/breaking-change branch
    print("Creating and checking out branch 'test/breaking-change'...")
    run_command(["git", "checkout", "main"], clone_dir)  # Ensure we start from main
    run_command(["git", "checkout", "-b", "test/breaking-change"], clone_dir)

    # 2. Apply the modification
    print(f"Applying breaking change to {file_path}...")
    content = file_path.read_text(encoding="utf-8")
    if change_info["old_string"] not in content:
        # Try a simpler replace if exact match fails
        print(f"Warning: Exact old_string '{change_info['old_string']}' not found. Trying a simpler replacement...")
        # Let's search for a simpler pattern or raise error
        match = re.search(r"decimal\s+Price", content)
        if match:
            content = re.sub(r"decimal\s+Price", "decimal CatalogItemPrice", content)
        else:
            raise ValueError(f"Could not find old_string '{change_info['old_string']}' in {file_path}")
    else:
        content = content.replace(change_info["old_string"], change_info["new_string"])

    file_path.write_text(content, encoding="utf-8")
    print("Breaking change successfully applied.")

    return change_info


def commit_all_changes(clone_dir: Path, change_info: Dict[str, Any]):
    """Commit all bootstrapped files and the breaking change."""
    print("Committing bootstrapped files and breaking change...")

    # Configure local git identity if not set
    print("Configuring local git identity...")
    run_command(["git", "config", "user.name", "Mikhil1990"], clone_dir)
    run_command(["git", "config", "user.email", "shetty.mik@gmail.com"], clone_dir)

    # 1. Commit bootstrapped tools/configs to main first (optional but clean)
    # For Phase 0, we can commit everything on the test/breaking-change branch,
    # or commit the runner/map to main and the break to the branch.
    # Committing everything to test/breaking-change is simplest and keeps main clean.
    
    run_command(["git", "add", "codebase-map.json"], clone_dir)
    run_command(["git", "add", "constitution/product/product-rules.md"], clone_dir)
    run_command(["git", "add", "pu_context.py"], clone_dir)
    run_command(["git", "add", "run_check.py"], clone_dir)
    run_command(["git", "add", "requirements-run-check.txt"], clone_dir)
    run_command(["git", "add", ".github/workflows/change-impact.yml"], clone_dir)
    run_command(["git", "add", change_info["file_to_modify"]], clone_dir)

    commit_msg = f"""Introduce breaking change and bootstrap Phase 0 Change Impact workflow

Breaking Change: {change_info['description']}
Expected Downstream Impact: {change_info['expected_impact']}
"""
    code, out, err = run_command(["git", "commit", "-m", commit_msg], clone_dir)
    if code != 0:
        print(f"Warning/Error during commit: {err or out}")
    else:
        print("Successfully committed all changes to branch 'test/breaking-change'.")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo_url", help="GitHub repository URL (e.g., https://github.com/dotnet/eShop)")
    parser.add_argument("--clone-dir", help="Custom local clone directory path")
    parser.add_argument("--scan-root", default="src", help="Scan root directory inside the repository (default: src)")
    parser.add_argument("--dry-run", action="store_true", help="Dry run mode (no git/LLM operations)")
    args = parser.parse_args()

    print("==================================================")
    print("      PHASE 0 REPOSITORY BOOTSTRAP PIPELINE      ")
    print("==================================================")

    # 1. Load LLM Config
    llm_config = load_llm_config()
    if not llm_config["api_key"]:
        print("Error: FIREWORKS_API_KEY is missing from environment and config/local.json.", file=sys.stderr)
        return 1

    if args.dry_run:
        print("=== DRY RUN MODE ENABLED ===")

    # 2. Fork and Clone
    if args.dry_run:
        owner, repo_name = parse_github_url(args.repo_url)
        clone_dir = Path(args.clone_dir or (META_REPO_ROOT.parent / repo_name))
        username = "Mikhil1990"
        print(f"[Dry Run] Would fork {owner}/{repo_name} and clone to {clone_dir}")
    else:
        try:
            clone_dir, username = setup_fork_and_clone(args.repo_url, args.clone_dir)
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1

    # 3. Run Graphify
    if args.dry_run:
        print(f"[Dry Run] Would run Graphify extraction on {clone_dir}/{args.scan_root}")
        graph_json_path = clone_dir / args.scan_root / "graphify-out" / "graph.json"
        codebase_map_path = clone_dir / "codebase-map.json"
    else:
        try:
            graph_json_path = run_graphify_extraction(clone_dir, args.scan_root, llm_config)
            codebase_map_path = generate_codebase_map(graph_json_path, clone_dir, args.scan_root)
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1

    # 4. Product Constitution
    if args.dry_run:
        print(f"[Dry Run] Would generate Product Constitution at {clone_dir}/constitution/product/product-rules.md")
        product_rules_path = clone_dir / "constitution" / "product" / "product-rules.md"
    else:
        try:
            product_rules_path = generate_product_constitution(
                clone_dir, codebase_map_path, clone_dir.name, llm_config
            )
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1

    # 5. Copy Runner Templates
    if args.dry_run:
        print(f"[Dry Run] Would copy pu_context.py and run_check.py templates to {clone_dir}")
    else:
        try:
            copy_runner_templates(clone_dir)
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1

    # 6. Setup CI Workflow
    if args.dry_run:
        print(f"[Dry Run] Would create GitHub Actions workflow at {clone_dir}/.github/workflows/change-impact.yml")
    else:
        try:
            setup_ci_workflow(clone_dir)
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1

    # 7. Select and Apply Breaking Change
    if args.dry_run:
        print(f"[Dry Run] Would select breaking change and apply it on branch 'test/breaking-change'")
        change_info = {
            "file_to_modify": "src/Catalog.API/Model/CatalogItem.cs",
            "description": "Rename Price to CatalogItemPrice",
            "expected_impact": "Breaks CatalogController and OrderingService"
        }
    else:
        try:
            change_info = select_and_apply_breaking_change(clone_dir, codebase_map_path, llm_config)
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1

    # 8. Commit Changes
    if args.dry_run:
        print(f"[Dry Run] Would commit all changes to branch 'test/breaking-change'")
    else:
        try:
            commit_all_changes(clone_dir, change_info)
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1

    print("\n==================================================")
    print("      BOOTSTRAP PIPELINE COMPLETED SUCCESSFULLY!  ")
    print("==================================================")
    print(f"\nRepository: {args.repo_url}")
    print(f"Local Path: {clone_dir}")
    print(f"Branch:     test/breaking-change")
    print(f"Scan Root:  {args.scan_root}")
    print(f"Breaking Change Applied: {change_info['description']}")
    print("\nNext Steps to verify the workflow:")
    print(f"1. Push the branch to your fork:")
    print(f"   cd {clone_dir}")
    print(f"   git push -u origin test/breaking-change")
    print(f"2. Go to your fork on GitHub: https://github.com/{username}/{clone_dir.name}")
    print(f"3. Configure your Fireworks API Key in Repository Secrets:")
    print(f"   - Settings -> Secrets and variables -> Actions")
    print(f"   - Add a repository secret named 'FIREWORKS_API_KEY'")
    print(f"   - Value: (your Fireworks API Key)")
    print(f"4. Open a Pull Request from 'test/breaking-change' to 'main'.")
    print(f"5. Watch the 'Change Impact Analysis' GitHub Action run and post the report!")
    print("==================================================")

    return 0


if __name__ == "__main__":
    sys.exit(main())
