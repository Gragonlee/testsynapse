"""Framework-neutral execution dispatcher."""
import os
from typing import Any, Dict

from testsynapse.clients.squash_client import parse_automated_reference
from testsynapse.framework.detector import Detector
from testsynapse.framework.factory import FrameworkFactory


class FrameworkExecutor:
    def __init__(self, detector=None):
        self.detector = detector or Detector()

    def execute(self, test_case, git_info, test_report_dir) -> Dict[str, Any]:
        repo_dir = git_info["repo_dir"]
        framework = self.detector.detect(project_path=repo_dir)
        executor, _, _ = FrameworkFactory.get_components(framework)
        parsed_reference = parse_automated_reference(test_case["automated_test_reference"])
        test_case_dir = os.path.join(test_report_dir, f"TC_{test_case['id']}")
        os.makedirs(test_case_dir, exist_ok=True)
        context = {
            "framework": framework,
            "test_case": test_case,
            "git_info": git_info,
            "repo_dir": repo_dir,
            "parsed_reference": parsed_reference,
            "test_case_dir": test_case_dir,
        }
        execution_data = executor.execute(context)
        execution_data["framework"] = framework
        return execution_data
