import os
from datetime import datetime
from testsynapse.utils.config import REPORT_BASE, ITERATION_ID, AGENT_VERSION

def build_suite_report(run_id, git_info, execution_results, suite_status, suite_start, suite_end):
    total = len(execution_results)
    passed = sum(1 for x in execution_results if x["status"] == "SUCCESS")
    failed = sum(1 for x in execution_results if x["status"] == "FAILURE")
    errors = sum(1 for x in execution_results if x["status"] == "ERROR")
    skipped = sum(1 for x in execution_results if x["status"] == "SKIPPED")

    total_duration = sum(x["duration"] for x in execution_results)
    pass_rate = (passed / total) * 100 if total else 0

    duration_str = "N/A"
    try:
        fmt = "%Y-%m-%d %H:%M:%S"
        start_dt = datetime.strptime(suite_start, fmt)
        end_dt = datetime.strptime(suite_end, fmt)
        sec = int((end_dt - start_dt).total_seconds())
        if sec < 60:
            duration_str = f"{sec} second"
        else:
            m, s = divmod(sec, 60)
            duration_str = f"{m} minute {s} second"
    except Exception:
        pass

    ai_categories = {"PRODUCT_BUG": 0, "TEST_SCRIPT_ISSUE": 0, "UI_CHANGE": 0, "ENVIRONMENT_ISSUE": 0, "UNKNOWN": 0}
    for res in execution_results:
        analysis = res.get("ai_analysis")
        if analysis and "category" in analysis:
            cat = analysis["category"]
            if cat in ai_categories:
                ai_categories[cat] += 1
        elif res["status"] in ("FAILURE", "ERROR"):
            ai_categories["UNKNOWN"] += 1

    status_badge_class = "badge-success" if suite_status == "SUCCESS" else "badge-danger"

    cases_html = ""
    for result in execution_results:
        tc = result["test_case"]
        status = result["status"]
        badge_cls = "badge-success" if status == "SUCCESS" else ("badge-danger" if status == "FAILURE" else "badge-warning")

        datasets = [x.get("name") for x in tc.get("datasets", []) if isinstance(x, dict)]
        datasets_str = ', '.join(datasets) if datasets else 'None'

        ai_html = ""
        analysis = result.get("ai_analysis")
        if analysis:
            ai_html = f"""
            <div class="ai-box">
                <div class="ai-title"> AI Analysis &amp; Recommendation</div>
                <div><strong>Category:</strong> <span class="tag">{analysis.get('category', 'UNKNOWN')}</span></div>
                <div><strong>Confidence:</strong> {int(analysis.get('confidence', 0) * 100)}%</div>
                <div><strong>Root Cause:</strong> {analysis.get('root_cause', 'N/A')}</div>
                <div><strong>Suggestion:</strong> {analysis.get('suggestion', 'N/A')}</div>
            </div>
            """

        failure_html = ""
        if result["failure_details"]:
            failure_html = f"""<div class="failure-detail"><strong>Failure Details:</strong> {result['failure_details']}</div>"""

        is_failed = status in ("FAILURE", "ERROR")
        details_style = "display: block;" if is_failed else "display: none;"
        toggle_text = "折叠/收起" if is_failed else "展开详情"

        cases_html += f"""
        <div class="test-card" data-status="{status}">
            <div class="test-header" onclick="toggleCard(this)">
                <div>
                    <span class="badge {badge_cls}" style="margin-right: 8px;">{status}</span>
                    <span class="test-name">[{tc.get('reference', 'N/A')}] {tc.get('name', 'Unknown')}</span>
                </div>
                <span class="toggle-hint" style="font-size: 12px; color: #666;">{toggle_text} ▾</span>
            </div>
            <div class="test-body" style="{details_style}">
                <div><strong>ID:</strong> {tc.get('id')} | <strong>Duration:</strong> {result.get('duration', 0)} ms | <strong>Datasets:</strong> {datasets_str}</div>
                <div class="muted"><strong>Automated Reference:</strong> {tc.get('automated_test_reference', 'N/A')}</div>
                {failure_html}
                {ai_html}
            </div>
        </div>
        """

    html_content = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <title>TestSynapse Automated Execution Report</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; background-color: #f4f6f9; color: #333; margin: 0; padding: 20px; }}
        .container {{ max-width: 1000px; margin: auto; background: #fff; padding: 30px; border-radius: 8px; box-shadow: 0 4px 12px rgba(0,0,0,0.05); }}
        h1 {{ font-size: 24px; border-bottom: 2px solid #eaeaea; padding-bottom: 10px; color: #111; }}
        .meta-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 10px; background: #f8f9fa; padding: 15px; border-radius: 6px; margin-bottom: 20px; font-size: 14px; }}
        .summary-box {{ display: flex; gap: 15px; margin-bottom: 25px; }}
        .summary-card {{ flex: 1; background: #fff; border: 1px solid #e1e4e8; padding: 15px; border-radius: 6px; text-align: center; cursor: pointer; transition: all 0.2s; }}
        .summary-card:hover {{ border-color: #3498db; box-shadow: 0 2px 8px rgba(52,152,219,0.15); }}
        .summary-card .number {{ font-size: 22px; font-weight: bold; margin-top: 5px; }}
        .badge {{ padding: 4px 10px; border-radius: 4px; font-size: 12px; font-weight: bold; color: #fff; }}
        .badge-success {{ background-color: #28a745; }}
        .badge-danger {{ background-color: #dc3545; }}
        .badge-warning {{ background-color: #ffc107; color: #212529; }}
        
        /* 筛选与搜索控制栏 */
        .control-bar {{ display: flex; gap: 12px; margin-bottom: 20px; align-items: center; flex-wrap: wrap; }}
        .filter-btn {{ padding: 6px 14px; border: 1px solid #cbd5e1; background: #fff; border-radius: 4px; cursor: pointer; font-size: 13px; font-weight: 500; color: #475569; transition: all 0.2s; }}
        .filter-btn.active {{ background: #3498db; color: #fff; border-color: #3498db; }}
        .search-input {{ padding: 7px 12px; border: 1px solid #cbd5e1; border-radius: 4px; flex-grow: 1; font-size: 13px; }}

        .test-card {{ border: 1px solid #e1e4e8; border-radius: 6px; margin-bottom: 12px; overflow: hidden; background: #fff; }}
        .test-header {{ background: #f8f9fa; padding: 12px 15px; display: flex; justify-content: space-between; align-items: center; cursor: pointer; user-select: none; }}
        .test-header:hover {{ background: #f1f3f5; }}
        .test-name {{ font-weight: bold; font-size: 15px; color: #1e293b; }}
        .test-body {{ padding: 15px; font-size: 14px; line-height: 1.6; border-top: 1px solid #eaeaea; }}
        .muted {{ color: #666; font-size: 13px; margin-top: 5px; }}
        .failure-detail {{ background: #fff5f5; border-left: 4px solid #dc3545; padding: 10px; margin-top: 10px; font-family: monospace; font-size: 13px; color: #c0392b; word-break: break-all; }}
        .ai-box {{ background: #f0f4f8; border-left: 4px solid #3498db; padding: 12px; margin-top: 12px; border-radius: 0 4px 4px 0; }}
        .ai-title {{ font-weight: bold; color: #2980b9; margin-bottom: 6px; }}
        .tag {{ background: #e1ecf4; color: #39739d; padding: 2px 6px; border-radius: 4px; font-size: 12px; font-weight: bold; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>🧠⚡ TestSynapse Execution Report</h1>

        <div class="meta-grid">
            <div><strong>Execution ID:</strong> {run_id}</div>
            <div><strong>Iteration ID:</strong> {ITERATION_ID}</div>
            <div><strong>Agent Version:</strong> {AGENT_VERSION}</div>
            <div><strong>Start Time:</strong> {suite_start}</div>
            <div><strong>End Time:</strong> {suite_end}</div>
            <div><strong>Total Duration:</strong> <span style="color: #2980b9; font-weight: bold;">{duration_str}</span></div>
            <div><strong>Repository:</strong> {git_info['branch']} ({git_info['commit'][:7]})</div>
        </div>

        <h3>📊 Summary &amp; AI Triage</h3>
        <div class="summary-box">
            <div class="summary-card" onclick="filterCases('all')"><div>Total</div><div class="number">{total}</div></div>
            <div class="summary-card" style="color: #28a745;" onclick="filterCases('SUCCESS')"><div>Passed</div><div class="number">{passed}</div></div>
            <div class="summary-card" style="color: #dc3545;" onclick="filterCases('FAILURE')"><div>Failed</div><div class="number">{failed}</div></div>
            <div class="summary-card" onclick="filterCases('all')"><div>Pass Rate</div><div class="number">{pass_rate:.1f}%</div></div>
        </div>

        <div class="meta-grid" style="grid-template-columns: repeat(5, 1fr); text-align: center;">
            <div>PRODUCT_BUG<br><strong>{ai_categories['PRODUCT_BUG']}</strong></div>
            <div>TEST_SCRIPT<br><strong>{ai_categories['TEST_SCRIPT_ISSUE']}</strong></div>
            <div>UI_CHANGE<br><strong>{ai_categories['UI_CHANGE']}</strong></div>
            <div>ENVIRONMENT<br><strong>{ai_categories['ENVIRONMENT_ISSUE']}</strong></div>
            <div>UNKNOWN<br><strong>{ai_categories['UNKNOWN']}</strong></div>
        </div>

        <h3>📋 Test Cases Details</h3>
        
        <!-- 交互控制栏：支持状态快速过滤与关键字实时检索 -->
        <div class="control-bar">
            <button class="filter-btn active" onclick="filterCases('all')">全部 ({total})</button>
            <button class="filter-btn" onclick="filterCases('SUCCESS')">仅看成功 ({passed})</button>
            <button class="filter-btn" onclick="filterCases('FAILURE')">仅看失败 ({failed})</button>
            <input type="text" id="searchInput" class="search-input" placeholder="输入用例名称、ID 或编号进行实时检索..." onkeyup="searchCases()">
        </div>

        <div id="testCardsContainer">
            {cases_html}
        </div>

        <div style="text-align: center; margin-top: 30px; font-size: 13px; color: #888;">
            Suite Status: <span class="badge {status_badge_class}">{suite_status}</span> | Powered by <strong>TestSynapse</strong>
        </div>
    </div>

    <script>
        // 折叠/展开单个卡片
        function toggleCard(headerEl) {{
            const bodyEl = headerEl.nextElementSibling;
            const hintEl = headerEl.querySelector('.toggle-hint');
            if (bodyEl.style.display === 'none') {{
                bodyEl.style.display = 'block';
                hintEl.innerText = '折叠/收起 ▾';
            }} else {{
                bodyEl.style.display = 'none';
                hintEl.innerText = '展开详情 ▸';
            }}
        }}

        // 状态筛选逻辑
        function filterCases(status) {{
            // 更新按钮激活状态
            document.querySelectorAll('.filter-btn').forEach(btn => {{
                btn.classList.remove('active');
                if ((status === 'all' && btn.innerText.includes('全部')) ||
                    (status === 'SUCCESS' && btn.innerText.includes('成功')) ||
                    (status === 'FAILURE' && btn.innerText.includes('失败'))) {{
                    btn.classList.add('active');
                }}
            }});

            const cards = document.querySelectorAll('.test-card');
            cards.forEach(card => {{
                const cardStatus = card.dataset.status;
                if (status === 'all' || cardStatus === status) {{
                    card.style.display = 'block';
                }} else {{
                    card.style.display = 'none';
                }}
            }});
        }}

        // 关键字实时搜索
        function searchCases() {{
            const query = document.getElementById('searchInput').value.toLowerCase();
            const cards = document.querySelectorAll('.test-card');
            cards.forEach(card => {{
                const text = card.innerText.toLowerCase();
                if (text.includes(query)) {{
                    card.style.display = 'block';
                }} else {{
                    card.style.display = 'none';
                }}
            }});
        }}
    </script>
</body>
</html>
"""
    return html_content
