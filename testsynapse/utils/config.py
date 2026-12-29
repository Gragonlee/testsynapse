import os
from pathlib import Path
import requests
import yaml


ROOT_DIR = Path(__file__).resolve().parent.parent.parent
CONFIG_FILE = ROOT_DIR / "config.yaml"

if not CONFIG_FILE.exists():
    raise FileNotFoundError(f"Configuration file {CONFIG_FILE} does not exist. Please check!")

with open(CONFIG_FILE, "r", encoding="utf-8") as f:
    CONFIG = yaml.safe_load(f)

SQUASH_URL = CONFIG["squash"]["url"].rstrip("/")
SQUASH_TOKEN = CONFIG["squash"]["token"]
ITERATION_ID = CONFIG["squash"]["iteration_id"]

REPO_NAME = next(iter(CONFIG["repositories"]))
REPO_INFO = CONFIG["repositories"][REPO_NAME]

runner_cfg = CONFIG.get("runner", {})
WORKSPACE_BASE = str(ROOT_DIR / runner_cfg.get("workspace_base", "workspaces"))
REPORT_BASE = str(ROOT_DIR / runner_cfg.get("reports_base", "reports"))
DOCKER_IMAGE = runner_cfg.get("docker_image", "squash-playwright-runner:latest")
FRAMEWORK = runner_cfg.get("framework")  # Optional: pytest / robot; empty means auto-detect
FRAMEWORK_OPTIONS = runner_cfg.get("framework_options", {})
AGENT_VERSION = CONFIG.get("agent", {}).get("version", "0.3.0")


session = requests.Session()
session.headers.update({
    "Authorization": f"Bearer {SQUASH_TOKEN}",
    "Accept": "application/json",
    "Content-Type": "application/json",
})

AI_Intelligent_Analysis_Configuration = CONFIG.get("ai_engine")