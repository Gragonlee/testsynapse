# testsynapse/model/collector.py
import os
import json
from datetime import datetime
from testsynapse.utils.logger import logger


MODEL_DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
FAILURES_DATASET_FILE = os.path.join(MODEL_DATA_DIR, "failures.jsonl")

def save_failure_sample(test_case, failure_details, output, status):
    """
    Clean and persist the feature data of failed test cases for subsequent model training and manual labeling.
    """
    try:
        os.makedirs(MODEL_DATA_DIR, exist_ok=True)

        sample = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "test_case_id": test_case.get("id"),
            "test_case_name": test_case.get("name"),
            "automated_reference": test_case.get("automated_test_reference"),
            "execution_status": status,  # FAILURE 或 ERROR
            "failure_details": failure_details or "",
            "raw_output": output or "",
            "label": ""
        }

        with open(FAILURES_DATASET_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(sample, ensure_ascii=False) + "\n")

        logger.info(f"[Model Collector] Successfully persisted the failed test case samples: TC-{test_case.get('id')}")
    except Exception as e:
        logger.error(f"[Model Collector] Saving failed sample exception: {e}")
