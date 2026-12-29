"""Parse Robot Framework output.xml into TestSynapse's common result fields."""
from typing import Any, Dict, Optional

from testsynapse.ai.analyzer import analyze_test_failure
from testsynapse.framework.base import BaseParser
from testsynapse.model.collector import save_failure_sample
from testsynapse.utils.logger import logger


class RobotParser(BaseParser):
    def parse_result(self, execution_data: Dict[str, Any]) -> Dict[str, Any]:
        from robot.api import ExecutionResult, ResultVisitor

        output_xml = execution_data["robot_output_xml"]
        expected_name = execution_data.get("test_name") or execution_data["test_case"].get("name")
        failure_details: Optional[str] = None
        ai_analysis = None
        status = "ERROR"
        duration = execution_data.get("duration", 0)

        try:
            result = ExecutionResult(output_xml)

            class SelectedTestVisitor(ResultVisitor):
                def __init__(self, name):
                    self.name = name
                    self.test = None

                def visit_test(self, test):
                    if test.name == self.name:
                        self.test = test

            visitor = SelectedTestVisitor(expected_name)
            result.visit(visitor)
            test_result = visitor.test

            if test_result is None:
                failure_details = (
                    f"Robot output.xml 中未找到目标测试用例: {expected_name}。"
                    "请检查 Automated Reference 中的用例名称是否与 Robot 文件完全一致。"
                )
            else:
                duration = getattr(test_result, "elapsedtime", duration) or duration
                robot_status = str(getattr(test_result, "status", "")).upper()
                message = (getattr(test_result, "message", "") or "").strip()

                if robot_status == "PASS":
                    status = "SUCCESS"
                elif robot_status == "FAIL":
                    status = "FAILURE"
                    failure_details = message or "Robot test failed."
                elif robot_status == "SKIP":
                    status = "SKIPPED"
                    failure_details = message or "Robot test was skipped."
                else:
                    status = "ERROR"
                    failure_details = message or f"Unknown Robot test status: {robot_status}"

        except Exception as exc:
            logger.exception("[Robot Parser] 解析 output.xml 失败: %s", exc)
            failure_details = f"无法解析 Robot 执行结果: {exc}"

        if status == "ERROR" and not failure_details:
            output = execution_data.get("output", "")
            failure_details = "\n".join([line for line in output.splitlines()[-10:] if line.strip()])
            failure_details = failure_details or "Robot execution failed without a readable output.xml."

        if status in ("FAILURE", "ERROR"):
            test_case = execution_data["test_case"]
            output = execution_data.get("output", "")
            save_failure_sample(test_case, failure_details, output, status)
            ai_analysis = analyze_test_failure(test_case, failure_details, output, framework="robot")

        return {
            "status": status,
            "failure_details": failure_details,
            "ai_analysis": ai_analysis,
            "duration": duration,
        }
