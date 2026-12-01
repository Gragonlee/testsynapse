import os
import ast
from testsynapse.utils.logger import logger
from testsynapse.clients.git_client import sync_repository
from testsynapse.clients.squash_client import fetch_test_cases, create_test_case_in_squash


def parse_python_tests_via_ast(repo_dir, repo_name):
    """
    Use Python AST to statically parse the tests directory of the specified repository,
    extracting test functions, automation references, and Chinese descriptions (Docstrings) from all test files.
    """
    tests_dir = os.path.join(repo_dir, "tests")
    discovered_cases = []

    if not os.path.exists(tests_dir):
        logger.warning(f"[Sync] Directory {tests_dir} not found in repository {repo_name}")
        return discovered_cases

    for root, _, files in os.walk(tests_dir):
        for file in files:
            if file.endswith(".py") and file.startswith("test_"):
                file_path_abs = os.path.join(root, file)
                rel_path = os.path.relpath(file_path_abs, repo_dir)

                try:
                    with open(file_path_abs, "r", encoding="utf-8") as f:
                        file_content = f.read()

                    tree = ast.parse(file_content, filename=file)

                    for node in ast.walk(tree):
                        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                            docstring = ast.get_docstring(node)
                            case_name = docstring.strip().split("\n")[0] if docstring else node.name

                            automated_ref = f"{repo_name}/{rel_path}#{node.name}"

                            discovered_cases.append({
                                "name": case_name,
                                "reference": f"REF_{node.name.upper()}",
                                "automated_test_reference": automated_ref,
                                "description": docstring or "Auto-synced from Git by TestSynapse"
                            })
                except Exception as e:
                    logger.error(f"[Sync AST] File parsing error {file_path_abs}: {e}")

    logger.info(f"[Sync] Static scan of Git repository [{repo_name}] discovered {len(discovered_cases)} executable test cases.")
    return discovered_cases


def synchronize_git_tests_to_squash(repo_name: str):
    """
    Core Synchronization Service:

        1. Pull/synchronize the latest code from the Git repository.
        2. Statically parse test cases in the code (including Chinese names and automation references).
        3. Retrieve existing test cases under the current project in Squash TM.
        4. Compare differences (Diff) and automatically register (POST) new test cases from Git to Squash TM.
    """
    logger.info(f"[Sync Service] Starting bidirectional alignment synchronization of test cases from Git to Squash TM... Target repository: {repo_name}")

    try:
        git_info = sync_repository(repo_name)
        repo_dir = git_info["repo_dir"]
    except Exception as e:
        logger.error(f"[Sync Service] Git repository synchronization failed: {e}")
        return {"status": "FAILED", "message": str(e)}

    git_test_cases = parse_python_tests_via_ast(repo_dir, repo_name)
    if not git_test_cases:
        logger.warning("[Sync Service] No test cases parsed from the Git repository; skipping synchronization.")
        return {"status": "SUCCESS", "synced_count": 0}

    existing_squash_cases = fetch_test_cases()
    existing_refs = {tc.get("automated_test_reference") for tc in existing_squash_cases if
                     tc.get("automated_test_reference")}

    logger.info(f"[Sync Service] Squash TM currently has {len(existing_refs)} test cases with associated automation references.")

    synced_count = 0
    for tc in git_test_cases:
        auto_ref = tc["automated_test_reference"]
        if auto_ref not in existing_refs:
            logger.info(f"[Sync Service] New test cases discovered; preparing to automatically register them in Squash TM. -> [{tc['name']}] ({auto_ref})")
            try:
                success = create_test_case_in_squash(tc)
                if success:
                    synced_count += 1
                    logger.info(f"[Sync Service] Test cases successfully synchronized to Squash TM: {tc['name']}")
                else:
                    logger.warning(f"[Sync Service] Test case synchronization failed: {tc['name']}")
            except Exception as e:
                logger.error(f"[Sync Service] Test case creation exception {tc['name']}: {e}")
        else:
            logger.debug(f"[Sync Service] Test case already exists; skipping.: {auto_ref}")

    logger.info(f"[Sync Service] Synchronization completed! A total of {synced_count} new test cases have been successfully added and synchronized to Squash TM this time.")
    return {
        "status": "SUCCESS",
        "scanned_in_git": len(git_test_cases),
        "synced_count": synced_count
    }