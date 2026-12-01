import os
import ast
import json
from testsynapse.agents.base import BaseSCMAgent
from testsynapse.clients.git_client import sync_repository
from testsynapse.utils.logger import logger

class GitLabAgent(BaseSCMAgent):
    def __init__(self, repo_name: str, state_file: str = ".sync_state.json"):
        self.repo_name = repo_name
        self.state_file = state_file

    def sync_repository(self) -> dict:
        logger.info(f"[GitLabAgent] Syncing the Git repository...: {self.repo_name}")
        return sync_repository(self.repo_name)

    def _load_local_state(self) -> dict:
        """Load the locally persisted synchronization state."""
        if os.path.exists(self.state_file):
            try:
                with open(self.state_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"[GitLabAgent] Error reading the local state file.: {e}")
        return {}

    def _save_local_state(self, state_data: dict):
        """Save the synchronization state to local persistent storage."""
        try:
            with open(self.state_file, "w", encoding="utf-8") as f:
                json.dump(state_data, f, ensure_ascii=False, indent=4)
        except Exception as e:
            logger.error(f"[GitLabAgent] Error saving the local state file.: {e}")

    def get_latest_commit_hash(self, repo_dir: str) -> str:
        """Get the latest Git commit hash of the local repository to determine whether the code has changed."""
        git_head_path = os.path.join(repo_dir, ".git", "HEAD")
        if not os.path.exists(git_head_path):
            return ""
        try:
            with open(git_head_path, "r", encoding="utf-8") as f:
                head_content = f.read().strip()

            if head_content.startswith("ref:"):
                ref_path = os.path.join(repo_dir, ".git", head_content.split(" ")[1])
                if os.path.exists(ref_path):
                    with open(ref_path, "r", encoding="utf-8") as f:
                        return f.read().strip()
            return head_content
        except Exception as e:
            logger.warning(f"[GitLabAgent] Error Git Commit Hash.: {e}")
            return ""

    def is_repository_changed(self, repo_dir: str) -> bool:
        """
        Compare the current repository commit hash with the last persisted state.
        Returns False if they are identical (no synchronization required);
        otherwise, returns True.
        """
        current_commit = self.get_latest_commit_hash(repo_dir)
        if not current_commit:
            return True

        state = self._load_local_state()
        repo_states = state.get("repositories", {})
        last_commit = repo_states.get(self.repo_name, {}).get("last_commit", "")

        logger.info(f"[GitLabAgent] repository: [{self.repo_name}] last Commit: {last_commit}, current Commit: {current_commit}")
        return current_commit != last_commit

    def update_repository_state(self, repo_dir: str):
        """Update and persist the current repository state."""
        current_commit = self.get_latest_commit_hash(repo_dir)
        state = self._load_local_state()
        if "repositories" not in state:
            state["repositories"] = {}

        state["repositories"][self.repo_name] = {
            "last_commit": current_commit
        }
        self._save_local_state(state)
        logger.info(f"[GitLabAgent] The latest commit hash for repository [{self.repo_name}] has been persisted.")

    def scan_test_cases(self, repo_dir: str, repo_name: str) -> list:
        """Add a pre-execution check to determine whether the repository code has been updated."""
        if not self.is_repository_changed(repo_dir):
            logger.info(f"[GitLabAgent] Repository [{repo_name}] has no code changes since the last synchronization. Skipping scan and sync.")
            return []

        tests_dir = os.path.join(repo_dir, "tests")
        discovered_cases = []

        if not os.path.exists(tests_dir):
            logger.warning(f"[GitLabAgent] Directory not found in the repository: {tests_dir}")
            return discovered_cases

        for root, _, files in os.walk(tests_dir):
            for file in files:
                if file.endswith(".py") and (file.startswith("test_") or file.endswith("_test.py")):
                    file_path_abs = os.path.join(root, file)
                    rel_path = os.path.relpath(file_path_abs, tests_dir)

                    dir_path_rel = os.path.dirname(rel_path)
                    folder_path_parts = [p for p in dir_path_rel.split(os.sep) if p]

                    try:
                        with open(file_path_abs, "r", encoding="utf-8") as f:
                            file_content = f.read()
                            tree = ast.parse(file_content, filename=file)

                        for node in ast.walk(tree):
                            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                                docstring = ast.get_docstring(node)
                                case_name = docstring.strip().split("\n")[0] if docstring else node.name

                                full_rel_path = os.path.relpath(file_path_abs, repo_dir)
                                automated_ref = f"{repo_name}/{full_rel_path}#{node.name}"

                                allure_steps = []
                                for sub_node in ast.walk(node):
                                    if isinstance(sub_node, ast.With):
                                        for item in sub_node.items:
                                            context_expr = item.context_expr
                                            if (isinstance(context_expr, ast.Call) and
                                                    isinstance(context_expr.func, ast.Attribute) and
                                                    context_expr.func.attr == "step" and
                                                    context_expr.args):
                                                arg = context_expr.args[0]
                                                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                                                    allure_steps.append(arg.value)
                                                elif isinstance(arg, ast.Str):
                                                    allure_steps.append(arg.s)

                                discovered_cases.append({
                                    "name": case_name,
                                    "reference": f"{node.name.upper()}",
                                    "automated_test_reference": automated_ref,
                                    "description": docstring or "Auto-synced by TestSynapse",
                                    "folder_path": folder_path_parts,
                                    "steps": allure_steps
                                })
                    except Exception as e:
                        logger.error(f"[GitLabAgent AST] Failed to parse file {file_path_abs}: {e}")

        self.update_repository_state(repo_dir)

        logger.info(f"[GitLabAgent] Static scan completed. Discovered {len(discovered_cases)} test cases.")
        return discovered_cases
