"""Docker-based Pytest execution."""
import os
import subprocess
import time
from typing import Any, Dict

from testsynapse.utils.config import DOCKER_IMAGE
from testsynapse.framework.base import BaseExecutor
from testsynapse.utils.logger import logger


def build_docker_command(repo_dir, test_file, test_function, junit_path, allure_dir):
    # Keep the existing command semantics unchanged during the migration.
    test_target = f"{test_file}::{test_function}"
    return [
        "docker", "run", "--rm", "-v", f"{repo_dir}:/workspace",
        DOCKER_IMAGE, "pytest", test_target, "-v",
        f"--junitxml=/workspace/{junit_path}",
    ]


class PytestExecutor(BaseExecutor):
    def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        test_case = context["test_case"]
        parsed_reference = context["parsed_reference"]
        repo_dir = context["repo_dir"]
        test_case_id = test_case["id"]
        junit_relative_path = f"results/{test_case_id}_junit.xml"
        allure_relative_dir = f"results/allure_{test_case_id}"

        import shutil
        results_base = os.path.join(repo_dir, "results")
        os.makedirs(results_base, exist_ok=True)
        allure_host_dir = os.path.join(repo_dir, allure_relative_dir)
        if os.path.exists(allure_host_dir):
            try:
                shutil.rmtree(allure_host_dir)
            except Exception:
                pass
        os.makedirs(allure_host_dir, exist_ok=True)

        command = build_docker_command(
            repo_dir, parsed_reference["file_path"], parsed_reference["test_function"],
            junit_relative_path, allure_relative_dir,
        )
        execution_start = time.time()
        logger.info("[Docker] TC=%s CMD: %s", test_case_id, " ".join(command))
        process = subprocess.run(command, cwd=repo_dir, capture_output=True, text=True)
        duration_ms = int((time.time() - execution_start) * 1000)
        output = (process.stdout or "") + (
            f"\n\n================ STDERR ================\n{process.stderr}"
            if process.stderr else ""
        )
        return {
            "framework": "pytest",
            "test_case": test_case,
            "git_info": context["git_info"],
            "test_case_dir": context["test_case_dir"],
            "repo_dir": repo_dir,
            "duration": duration_ms,
            "exit_code": process.returncode,
            "output": output,
            "junit_file": os.path.join(repo_dir, junit_relative_path),
            "allure_dir": os.path.join(repo_dir, allure_relative_dir),
        }
