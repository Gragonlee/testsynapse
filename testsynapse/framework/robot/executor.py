"""Docker-based Robot Framework execution."""
import os
import subprocess
import time
from typing import Any, Dict, List

from testsynapse.framework.base import BaseExecutor
from testsynapse.utils.config import DOCKER_IMAGE
from testsynapse.utils.logger import logger


def build_robot_docker_command(repo_dir: str, test_file: str, test_name: str, output_dir: str) -> List[str]:
    """Build a Docker command that executes one Robot test case."""
    normalized_test_file = test_file.replace("\\", "/")
    normalized_output_dir = output_dir.replace("\\", "/")
    return [
        "docker", "run", "--rm",
        "-v", f"{repo_dir}:/workspace",
        "-w", "/workspace",
        DOCKER_IMAGE,
        "robot",
        "--outputdir", f"/workspace/{normalized_output_dir}",
        "--output", "output.xml",
        "--log", "log.html",
        "--report", "report.html",
        "--pythonpath", "/workspace",
        "--test", test_name,
        normalized_test_file,
    ]


class RobotExecutor(BaseExecutor):
    def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        test_case = context["test_case"]
        parsed_reference = context["parsed_reference"]
        repo_dir = context["repo_dir"]
        test_case_id = test_case["id"]

        output_relative_dir = f"results/robot_{test_case_id}"
        output_host_dir = os.path.join(repo_dir, output_relative_dir)
        os.makedirs(output_host_dir, exist_ok=True)

        # Remove stale outputs so a previous run cannot be mistaken for this run.
        for filename in ("output.xml", "log.html", "report.html"):
            stale_path = os.path.join(output_host_dir, filename)
            if os.path.exists(stale_path):
                os.remove(stale_path)

        command = build_robot_docker_command(
            repo_dir=repo_dir,
            test_file=parsed_reference["file_path"],
            test_name=parsed_reference["test_function"],
            output_dir=output_relative_dir,
        )

        start = time.time()
        logger.info("[Docker][Robot] TC=%s CMD: %s", test_case_id, " ".join(command))
        process = subprocess.run(command, cwd=repo_dir, capture_output=True, text=True)
        duration_ms = int((time.time() - start) * 1000)
        output = (process.stdout or "")
        if process.stderr:
            output += f"\n\n================ STDERR ================\n{process.stderr}"

        return {
            "framework": "robot",
            "test_case": test_case,
            "test_name": parsed_reference["test_function"],
            "git_info": context["git_info"],
            "repo_dir": repo_dir,
            "test_case_dir": context["test_case_dir"],
            "duration": duration_ms,
            "exit_code": process.returncode,
            "output": output,
            "robot_output_xml": os.path.join(output_host_dir, "output.xml"),
            "robot_log_file": os.path.join(output_host_dir, "log.html"),
            "robot_report_file": os.path.join(output_host_dir, "report.html"),
        }
