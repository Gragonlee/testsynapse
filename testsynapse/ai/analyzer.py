import os
from testsynapse.utils.logger import logger
from testsynapse.utils.config import AI_Intelligent_Analysis_Configuration


def analyze_test_failure(test_case: dict, failure_details: str, output: str) -> dict:
    """
    AI Failure Analysis Engine

    Parameters:

        test_case: Detailed test case information (including id, name, automated_test_reference, datasets, etc.)
        failure_details: Extracted core error stack traces or assertion messages
        output: Complete pytest terminal output

    Returns:

        dict: A structured result containing category, confidence, root_cause, and suggestion.
    """
    ai_enabled = AI_Intelligent_Analysis_Configuration["enabled"]
    base_url = AI_Intelligent_Analysis_Configuration["base_url"]
    model_name = AI_Intelligent_Analysis_Configuration["model_name"]
    api_key = AI_Intelligent_Analysis_Configuration["api_key"]

    if not ai_enabled or not api_key:
        return {
            "category": "--",
            "confidence": 0.0,
            "root_cause": failure_details,
            "suggestion": "AI analysis is not enabled or the API Key is not configured. Please check the system settings."
        }

    try:
        # =========================================================================
        # [Code Stub] This section can be replaced with a real LLM API call later (e.g., OpenAI / Claude / Internal Large Model)
        # Prompt example:
        #   Analyze the cause of the following Playwright test failure:
        #   Test Case Name: {test_case.get('name')}
        #   Error Details: {failure_details}
        #   Please classify it as one of the following: PRODUCT_BUG, TEST_SCRIPT_ISSUE, UI_CHANGE, ENVIRONMENT_ISSUE, DATA_ISSUE, FLAKY_TEST, UNKNOWN
        # =========================================================================

        logger.info(f"[AI Analyzer] Calling AI model to analyze the failure reason for test case [{test_case.get('name')}]...")

        if "TimeoutError" in (failure_details or "") or "net::" in output:
            category = "ENVIRONMENT_ISSUE"
            confidence = 0.90
            root_cause = "Environment network timeout or target service did not respond."
            suggestion = "Please check the network connectivity of the test environment and the status of the service under test."
        elif "NoSuchElement" in (failure_details or "") or "locator" in output:
            category = "UI_CHANGE"
            confidence = 0.88
            root_cause = "Page element location failed; the UI structure may have changed."
            suggestion = "It is recommended to check if the front-end page element IDs or XPaths have changed, and update the Pytest locators accordingly."
        else:
            category = "UNKNOWN"
            confidence = 0.60
            root_cause = failure_details or "Unknown assertion failure"
            suggestion = "Please manually review by combining the Allure screenshots and the complete terminal logs."

        return {
            "category": category,
            "confidence": confidence,
            "root_cause": root_cause,
            "suggestion": suggestion
        }

    except Exception as e:
        logger.error(f"[AI Analyzer] An exception occurred during the AI analysis process.: {e}")
        return {
            "category": "UNKNOWN",
            "confidence": 0.0,
            "root_cause": f"{failure_details}. An exception occurred during the AI analysis process: {str(e)}",
            "suggestion": "Please check the backend logs to troubleshoot AI service connectivity."
        }
