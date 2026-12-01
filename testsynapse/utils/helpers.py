import base64
from datetime import datetime

def now_string():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def timestamp_for_run():
    return datetime.now().strftime("%Y%m%d_%H%M%S")

def file_to_base64(file_path):
    with open(file_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")

def text_to_base64(text):
    return base64.b64encode(text.encode("utf-8", errors="replace")).decode("utf-8")

def print_separator(logger, title=None):
    logger.info("=" * 70)
    if title:
        logger.info(title)
        logger.info("=" * 70)
