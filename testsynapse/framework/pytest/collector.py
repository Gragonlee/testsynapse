"""Collect Pytest report files and TestSynapse HTML execution report."""
import os
from typing import Any, Dict

from testsynapse.utils.logger import logger
from testsynapse.utils.config import AGENT_VERSION
from testsynapse.utils.helpers import now_string
from testsynapse.framework.base import BaseArtifactCollector


def build_execution_report(test_case, git_info, status, duration_ms, exit_code, output, failure_details, ai_analysis=None):
    dataset_names = [d.get("name") for d in test_case.get("datasets", []) if isinstance(d, dict) and d.get("name")]
    dataset_text = ", ".join(dataset_names) if dataset_names else "None"

    badge_cls = "badge-success" if status == "SUCCESS" else ("badge-danger" if status == "FAILURE" else "badge-warning")

    ai_html = ""
    if ai_analysis:
        ai_html = f"""
        <div class="ai-box">
            <div class="ai-title"> AI Analysis &amp; Recommendation</div>
            <div><strong>Category:</strong> <span class="tag">{ai_analysis.get('category', 'UNKNOWN')}</span></div>
            <div><strong>Confidence:</strong> {int(ai_analysis.get('confidence', 0) * 100)}%</div>
            <div><strong>Root Cause:</strong> {ai_analysis.get('root_cause', 'N/A')}</div>
            <div><strong>Suggestion:</strong> {ai_analysis.get('suggestion', 'N/A')}</div>
        </div>
        """

    failure_html = ""
    if failure_details:
        failure_html = f"""
        <div class="section-title">Failure Details</div>
        <div class="failure-detail">{failure_details}</div>
        """

    html_content = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <title>TestSynapse Execution Report - TC-{test_case['id']}</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; background-color: #f4f6f9; color: #333; margin: 0; padding: 20px; }}
        .container {{ max-width: 900px; margin: auto; background: #fff; padding: 30px; border-radius: 8px; box-shadow: 0 4px 12px rgba(0,0,0,0.05); }}
        h1 {{ font-size: 22px; border-bottom: 2px solid #eaeaea; padding-bottom: 10px; color: #111; display: flex; justify-content: space-between; align-items: center; }}
        .meta-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; background: #f8f9fa; padding: 15px; border-radius: 6px; margin-bottom: 20px; font-size: 14px; }}
        .section-title {{ font-weight: bold; font-size: 15px; margin: 20px 0 8px 0; color: #444; border-left: 3px solid #3498db; padding-left: 8px; }}
        .badge {{ padding: 4px 10px; border-radius: 4px; font-size: 12px; font-weight: bold; color: #fff; }}
        .badge-success {{ background-color: #28a745; }}
        .badge-danger {{ background-color: #dc3545; }}
        .badge-warning {{ background-color: #ffc107; color: #212529; }}
        .failure-detail {{ background: #fff5f5; border-left: 4px solid #dc3545; padding: 10px; font-family: monospace; font-size: 13px; color: #c0392b; word-break: break-all; }}
        .ai-box {{ background: #f0f4f8; border-left: 4px solid #3498db; padding: 12px; margin-top: 15px; border-radius: 0 4px 4px 0; font-size: 14px; line-height: 1.5; }}
        .ai-title {{ font-weight: bold; color: #2980b9; margin-bottom: 6px; }}
        .tag {{ background: #e1ecf4; color: #39739d; padding: 2px 6px; border-radius: 4px; font-size: 12px; font-weight: bold; }}
        pre {{ background: #1e1e1e; color: #d4d4d4; padding: 15px; border-radius: 6px; font-family: Consolas, Monaco, monospace; font-size: 12px; overflow-x: auto; line-height: 1.4; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>
            <span>🧪 TC-{test_case['id']}: {test_case.get('name')}</span>
            <span class="badge {badge_cls}">{status}</span>
        </h1>

        <div class="meta-grid">
            <div><strong>Reference:</strong> {test_case.get('reference')}</div>
            <div><strong>Execution Time:</strong> {now_string()}</div>
            <div><strong>Agent Version:</strong> {AGENT_VERSION}</div>
            <div><strong>Duration:</strong> {duration_ms} ms</div>
            <div><strong>Branch / Commit:</strong> {git_info['branch']} ({git_info['commit'][:7]})</div>
            <div><strong>Exit Code:</strong> {exit_code}</div>
        </div>

        <div class="muted" style="font-size: 13px; color: #666; margin-bottom: 10px;">
            <strong>Automated Reference:</strong> {test_case['automated_test_reference']} | <strong>Datasets:</strong> {dataset_text}
        </div>

        {failure_html}
        {ai_html}

        <div class="section-title">Pytest Terminal Output</div>
        <pre>{output.rstrip()}</pre>
    </div>
</body>
</html>
"""
    return html_content


class PytestArtifactCollector(BaseArtifactCollector):
    def collect_artifacts(self, execution_data: Dict[str, Any], parsed_result: Dict[str, Any]) -> Dict[str, Any]:
        test_case = execution_data["test_case"]
        git_info = execution_data["git_info"]
        test_case_dir = execution_data["test_case_dir"]
        os.makedirs(test_case_dir, exist_ok=True)
        execution_html = build_execution_report(
            test_case, git_info, parsed_result["status"], execution_data["duration"],
            execution_data["exit_code"], execution_data["output"],
            parsed_result["failure_details"], ai_analysis=parsed_result["ai_analysis"],
        )
        execution_file = os.path.join(test_case_dir, "execution.html")
        with open(execution_file, "w", encoding="utf-8") as report_file:
            report_file.write(execution_html)
        logger.info("[Result] TC=%s | %s | %s ms", test_case["id"], parsed_result["status"], execution_data["duration"])
        return {
            "execution_file": execution_file,
            "test_case_dir": test_case_dir,
            "junit_file": execution_data["junit_file"],
            "allure_dir": execution_data["allure_dir"],
        }
