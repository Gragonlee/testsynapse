"""Interpret Pytest process output as TestSynapse result data."""
from typing import Any, Dict

from testsynapse.ai.analyzer import analyze_test_failure
from testsynapse.model.collector import save_failure_sample
from testsynapse.framework.base import BaseParser


def extract_failure_details(output):
    lines = output.splitlines()
    candidates = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if any(k in stripped for k in ["AssertionError:", "E    AssertionError", "Error:", "FAILED"]):
            candidates.append(stripped)
    if candidates:
        return " | ".join(candidates[-3:])
    if output:
        last_lines = [x.strip() for x in lines[-10:] if x.strip()]
        if last_lines:
            return " | ".join(last_lines[-3:])
    return "Execution failed."


class PytestParser(BaseParser):
    def parse_result(self, execution_data: Dict[str, Any]) -> Dict[str, Any]:
        exit_code = execution_data["exit_code"]
        output = execution_data["output"]
        test_case = execution_data["test_case"]
        if exit_code == 0:
            status = "SUCCESS"
        else:
            status = "FAILURE" if any(
                marker in output for marker in ["FAILED", "AssertionError", "assert "]
            ) else "ERROR"
        failure_details = extract_failure_details(output) if status in ("FAILURE", "ERROR") else None
        ai_analysis = None
        if status in ("FAILURE", "ERROR"):
            save_failure_sample(test_case, failure_details, output, status)
            ai_analysis = analyze_test_failure(test_case, failure_details, output)
        return {
            "status": status,
            "failure_details": failure_details,
            "ai_analysis": ai_analysis,
        }
