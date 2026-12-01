import json
import os
import base64
import requests
from testsynapse.utils.config import SQUASH_URL, ITERATION_ID, session
from testsynapse.utils.logger import logger
from testsynapse.utils.helpers import print_separator, file_to_base64

def fetch_test_plan():
    print_separator(logger, "Fetch Test Plan from Squash TM")
    url = f"{SQUASH_URL}/api/rest/latest/iterations/{ITERATION_ID}/test-plan"
    response = session.get(url, params={"page": 0, "size": 100}, timeout=30)
    response.raise_for_status()
    return response.json()

def fetch_test_case_detail(test_case_id):
    url = f"{SQUASH_URL}/api/rest/latest/test-cases/{test_case_id}"
    response = session.get(url, timeout=30)
    response.raise_for_status()
    return response.json()

def extract_test_cases_from_plan(data):
    result = []
    test_plan_items = data.get("_embedded", {}).get("test-plan", [])

    for item in test_plan_items:
        referenced = item.get("referenced_test_case")
        if referenced:
            referenced_dataset = item.get("referenced_dataset")
            if referenced_dataset:
                referenced = dict(referenced)
                referenced["referenced_dataset"] = referenced_dataset
            result.append(referenced)

    return result

def fetch_test_cases(iteration_id=None):
    data = fetch_test_plan(iteration_id=iteration_id)
    candidates = extract_test_cases_from_plan(data)
    test_cases = []

    print_separator(logger, "Test Plan Details Parsing")

    for item in candidates:
        test_case_id = item["id"]
        try:
            detail = fetch_test_case_detail(test_case_id)
        except Exception as e:
            logger.error(f"[Squash] TC={test_case_id} Failed to retrieve details: {e}")
            continue

        automated_ref = detail.get("automated_test_reference") or item.get("automated_test_reference")
        if not automated_ref:
            continue

        steps = detail.get("steps", [])
        if not steps:
            embedded = detail.get("_embedded", {})
            steps = embedded.get("test-steps", embedded.get("steps", []))

        datasets = detail.get("datasets", [])

        bound_dataset = item.get("referenced_dataset")

        test_case = {
            "id": detail.get("id", test_case_id),
            "reference": detail.get("reference"),
            "name": detail.get("name") or item.get("name"),
            "automated_test_reference": automated_ref,
            "steps": steps or [],
            "datasets": datasets or [],
            "referenced_dataset": bound_dataset,
            "raw": detail,
        }
        test_cases.append(test_case)
        dataset_names = [x.get("name") for x in datasets if isinstance(x, dict)]
        logger.info(f"[Squash] TC={test_case['id']} | {test_case['name']} | AutomatedRef={automated_ref} | Steps={len(test_case['steps'])} | Datasets={dataset_names} | BoundDataset={bound_dataset}")

    return test_cases

def parse_automated_reference(reference):
    if "#" not in reference:
        raise ValueError(f"Invalid automated reference: {reference}")
    repo_name, test_function = reference.split("#", 1)
    parts = repo_name.split("/", 1)
    if len(parts) != 2:
        raise ValueError(f"Invalid automated reference path: {reference}")
    return {"repository": parts[0], "file_path": parts[1], "test_function": test_function}

def build_test_result(result):
    test_case = result["test_case"]

    payload = {
        "reference": test_case["automated_test_reference"],
        "status": result["status"],
        "duration": result["duration"],
    }

    if test_case.get("referenced_dataset"):
        dataset_info = test_case["referenced_dataset"]
        if isinstance(dataset_info, dict):
            payload["dataset"] = dataset_info.get("name")

    if result["failure_details"]:
        payload["failure_details"] = [result["failure_details"]]

    text_content = generate_text_report(result)
    payload["attachments"] = [{
        "name": f"TC_{test_case['id']}_execution.txt",
        "content": base64.b64encode(text_content.encode("utf-8")).decode("utf-8")
    }]

    step_count = len(test_case.get("steps", []))
    if step_count > 0:
        step_status = "SUCCESS" if result["status"] == "SUCCESS" else "FAILURE"
        payload["test_steps"] = [{"status": step_status} for _ in range(step_count)]

    return payload

def report_results_to_squash(execution_results, suite_report_file, suite_status, iteration_id=None):
    print_separator(logger, "Submit execution results to Squash TM")
    tests_payload = [build_test_result(res) for res in execution_results]

    payload = {
        "automated_test_suite": {
            "status": suite_status,
            "attachments": [{"name": "agent_execution_report.html", "content": file_to_base64(suite_report_file)}],
        },
        "tests": tests_payload,
    }

    target_iteration_id = iteration_id if iteration_id else ITERATION_ID
    url = f"{SQUASH_URL}/api/rest/latest/import/results/{target_iteration_id}"
    try:
        response = session.post(url, json=payload, timeout=60)
        logger.info(f"[Squash API] HTTP {response.status_code}")
        if response.status_code == 204:
            logger.info("[Squash API] All test results have been imported successfully.")
            return {"success": True, "status_code": 204, "response": None, "payload": payload}
        elif response.status_code == 207:
            logger.warning("[Squash API] Some results have been imported successfully.")
            return {"success": False, "status_code": 207, "response": response.text, "payload": payload}
        else:
            logger.error(f"[Squash API] Result import failed: {response.text}")
            return {"success": False, "status_code": response.status_code, "response": response.text, "payload": payload}
    except requests.exceptions.RequestException as e:
        logger.error(f"[Squash API] Request exception: {e}")
        return {"success": False, "status_code": -1, "response": str(e), "payload": payload}

def save_payload(report_dir, payload):
    payload_file = os.path.join(report_dir, "squash_import_payload.json")
    with open(payload_file, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    return payload_file

import datetime

def generate_text_report(result) -> str:
    """
    Generate a classic plain text report that is completely consistent with the previous one, including AI analysis and full Pytest output.
    """
    test_case = result.get("test_case", {})
    tc_id = test_case.get("id", "N/A")
    reference = test_case.get("reference", "N/A")
    name = test_case.get("name", "Unknown Test")
    auto_ref = test_case.get("automated_test_reference", "N/A")

    steps_list = test_case.get("steps", [])
    steps_count = len(steps_list) if isinstance(steps_list, list) else 0

    datasets = test_case.get("datasets", "None")
    if isinstance(datasets, list):
        dataset_names = []
        for d in datasets:
            if isinstance(d, dict):
                dataset_names.append(d.get("name") or d.get("label") or str(d))
            else:
                dataset_names.append(str(d))
        datasets = ", ".join(dataset_names) if dataset_names else "None"
    elif not datasets:
        datasets = "None"

    execution_time = result.get("execution_time") or datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    agent_version = result.get("agent_version", "0.3.0")
    branch = result.get("branch", "main")
    commit = result.get("commit", "7444cdab66def580b92d9f73bac5d87589dc99d6")
    duration = result.get("duration", 0)
    status = result.get("status", "UNKNOWN")
    exit_code = result.get("exit_code", 0 if status == "SUCCESS" else 1)

    failure_details = result.get("failure_details")
    ai_analysis = result.get("ai_analysis")
    terminal_output = result.get("output") or result.get("terminal_output", "")

    lines = [
        "=" * 70,
        "Squash TM Automated Test Execution",
        "=" * 70,
        "",
        f"Execution Time     : {execution_time}",
        f"Agent Version      : {agent_version}",
        "",
        "Test Case",
        "-" * 70,
        f"Test Case ID       : {tc_id}",
        f"Reference          : {reference}",
        f"Test Case Name     : {name}",
        f"Automated Reference:",
        f"{auto_ref}",
        f"Steps              : {steps_count}",
        f"Datasets           : {datasets}",
        "",
        "Repository",
        "-" * 70,
        f"Branch             : {branch}",
        f"Commit             : {commit}",
        "",
        "Execution",
        "-" * 70,
        "Execution Engine   : Docker + Pytest + Playwright",
        "Browser            : Chromium",
        f"Duration           : {duration} ms",
        f"Exit Code          : {exit_code}",
        f"Status             : {status}",
        ""
    ]

    if failure_details:
        lines.extend([
            "Failure Details",
            "-" * 70,
            str(failure_details),
            ""
        ])

    if ai_analysis:
        lines.extend([
            "AI Analysis & Recommendation",
            "-" * 70,
            f"Category        : {ai_analysis.get('category', 'N/A')}",
            f"Confidence      : {ai_analysis.get('confidence', 'N/A')}%",
            f"Root Cause      : {ai_analysis.get('root_cause', 'N/A')}",
            f"Suggestion      : {ai_analysis.get('suggestion', 'N/A')}",
            ""
        ])

    if terminal_output:
        lines.extend([
            "Pytest Output",
            "-" * 70,
            str(terminal_output),
            ""
        ])

    lines.append("=" * 70)
    return "\n".join(lines)


def create_test_case_in_squash(test_case_data: dict) -> bool:
    """
    Register/Create test cases in Squash TM via API.
    The test_case_data includes: name, reference, automated_test_reference, and description.
    """

    url = f"{SQUASH_URL}/api/v1/test-cases"

    payload = {
        "name": test_case_data.get("name"),
        "reference": test_case_data.get("reference"),
        "automated_test_reference": test_case_data.get("automated_test_reference"),
        "description": test_case_data.get("description", "")
    }

    try:
        response = requests.post(url, json=payload, timeout=10)
        if response.status_code in (200, 201):
            return True
        else:
            logger.error(f"[Squash API] Failed to create the test case: HTTP {response.status_code} - {response.text}")
            return False
    except Exception as e:
        logger.error(f"[Squash API] Test case creation request exception: {e}")
        return False
