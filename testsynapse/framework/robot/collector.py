"""Collect Robot native reports and create a TestSynapse execution report."""
import html
import os
import shutil
from typing import Any, Dict

from testsynapse.framework.base import BaseArtifactCollector
from testsynapse.utils.config import AGENT_VERSION
from testsynapse.utils.helpers import now_string
from testsynapse.utils.logger import logger


class RobotArtifactCollector(BaseArtifactCollector):
    def collect_artifacts(self, execution_data: Dict[str, Any], parsed_result: Dict[str, Any]) -> Dict[str, Any]:
        test_case = execution_data["test_case"]
        git_info = execution_data["git_info"]
        test_case_dir = execution_data["test_case_dir"]
        os.makedirs(test_case_dir, exist_ok=True)

        copied_artifacts = {}
        for key, filename in (
            ("robot_output_xml", "robot_output.xml"),
            ("robot_log_file", "robot_log.html"),
            ("robot_report_file", "robot_report.html"),
        ):
            source = execution_data.get(key)
            if source and os.path.isfile(source):
                destination = os.path.join(test_case_dir, filename)
                shutil.copy2(source, destination)
                copied_artifacts[key] = destination

        status = parsed_result["status"]
        badge_class = "badge-success" if status == "SUCCESS" else (
            "badge-danger" if status == "FAILURE" else "badge-warning"
        )
        failure_html = ""
        if parsed_result.get("failure_details"):
            failure_html = (
                '<div class="section-title">Failure Details</div>'
                f'<pre class="failure">{html.escape(str(parsed_result["failure_details"]))}</pre>'
            )

        links = []
        for artifact_key, label in (
            ("robot_log_file", "Robot Log"),
            ("robot_report_file", "Robot Report"),
            ("robot_output_xml", "Robot output.xml"),
        ):
            artifact_path = copied_artifacts.get(artifact_key)
            if artifact_path:
                links.append(f'<li><a href="{html.escape(os.path.basename(artifact_path))}">{label}</a></li>')
        artifacts_html = "<ul>" + "".join(links) + "</ul>" if links else "<p>未生成 Robot 原生报告文件。</p>"

        branch = html.escape(str(git_info.get("branch", "unknown")))
        commit = html.escape(str(git_info.get("commit", "unknown"))[:7])
        test_name = html.escape(str(test_case.get("name", "Unknown")))
        reference = html.escape(str(test_case.get("automated_test_reference", "N/A")))
        output = html.escape(str(execution_data.get("output", "")))
        ai_html = ""
        analysis = parsed_result.get("ai_analysis")
        if analysis:
            ai_html = f"""
            <div class="section-title">AI Analysis</div>
            <p><strong>Category:</strong> {html.escape(str(analysis.get('category', 'UNKNOWN')))}</p>
            <p><strong>Root Cause:</strong> {html.escape(str(analysis.get('root_cause', 'N/A')))}</p>
            <p><strong>Suggestion:</strong> {html.escape(str(analysis.get('suggestion', 'N/A')))}</p>
            """

        report = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8"><title>TestSynapse Robot Execution</title>
<style>
body{{font-family:Arial,sans-serif;background:#f4f6f9;color:#333;padding:24px}}.container{{max-width:960px;margin:auto;background:#fff;padding:28px;border-radius:8px}}
h1{{border-bottom:1px solid #ddd;padding-bottom:12px}}.badge{{padding:5px 10px;border-radius:4px;color:#fff;background:#888}}
.badge-success{{background:#28a745}}.badge-danger{{background:#dc3545}}.badge-warning{{background:#d39e00}}
.meta{{display:grid;grid-template-columns:1fr 1fr;gap:10px;background:#f8f9fa;padding:14px}}
.section-title{{font-weight:bold;margin-top:22px;border-left:3px solid #3498db;padding-left:8px}}
pre{{white-space:pre-wrap;overflow-wrap:anywhere;background:#1e1e1e;color:#eee;padding:14px;border-radius:5px}}
.failure{{background:#fff5f5;color:#a22;border-left:4px solid #dc3545}}a{{color:#1672b8}}
</style></head><body><div class="container">
<h1>TC-{html.escape(str(test_case.get('id')))}: {test_name} <span class="badge {badge_class}">{html.escape(status)}</span></h1>
<div class="meta"><div><b>Execution Time:</b> {html.escape(now_string())}</div>
<div><b>Agent Version:</b> {html.escape(str(AGENT_VERSION))}</div>
<div><b>Branch / Commit:</b> {branch} ({commit})</div>
<div><b>Duration:</b> {int(parsed_result.get('duration', execution_data.get('duration', 0)))} ms</div>
<div><b>Exit Code:</b> {execution_data.get('exit_code')}</div>
<div><b>Automated Reference:</b> {reference}</div></div>
{failure_html}{ai_html}
<div class="section-title">Robot Framework Reports</div>{artifacts_html}
<div class="section-title">Robot Terminal Output</div><pre>{output}</pre>
</div></body></html>"""

        execution_file = os.path.join(test_case_dir, "execution.html")
        with open(execution_file, "w", encoding="utf-8") as report_file:
            report_file.write(report)

        logger.info(
            "[Result][Robot] TC=%s | %s | %s ms",
            test_case.get("id"), status, parsed_result.get("duration", execution_data.get("duration", 0)),
        )
        return {
            "execution_file": execution_file,
            "test_case_dir": test_case_dir,
            "junit_file": None,
            "allure_dir": None,
            "robot_artifacts": copied_artifacts,
        }
