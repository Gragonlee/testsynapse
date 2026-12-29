"""Backward-compatible runner API used by the existing Orchestrator."""
from testsynapse.framework.executor import FrameworkExecutor
from testsynapse.framework.parser import FrameworkParser
from testsynapse.framework.collector import FrameworkArtifactCollector
from testsynapse.framework.pytest.executor import build_docker_command
from testsynapse.framework.pytest.parser import extract_failure_details
from testsynapse.framework.pytest.collector import build_execution_report


_framework_executor = FrameworkExecutor()
_framework_parser = FrameworkParser()
_artifact_collector = FrameworkArtifactCollector()


def run_test_in_docker(test_case, git_info, test_report_dir):
    """Keep the legacy signature and result schema while dispatching by framework."""
    execution_data = _framework_executor.execute(test_case, git_info, test_report_dir)
    parsed_result = _framework_parser.parse_result(execution_data)
    artifacts = _artifact_collector.collect_artifacts(execution_data, parsed_result)
    return {
        "test_case": test_case,
        "status": parsed_result["status"],
        "duration": parsed_result.get("duration", execution_data["duration"]),
        "exit_code": execution_data["exit_code"],
        "failure_details": parsed_result["failure_details"],
        "ai_analysis": parsed_result["ai_analysis"],
        "execution_file": artifacts["execution_file"],
        "output": execution_data["output"],
        "test_case_dir": artifacts["test_case_dir"],
        "junit_file": artifacts.get("junit_file"),
        "allure_dir": artifacts.get("allure_dir"),
        # Additive fields for framework-specific reporting; legacy consumers can ignore them.
        "framework": execution_data.get("framework", "pytest"),
        "artifacts": artifacts.get("robot_artifacts", {}),
    }
