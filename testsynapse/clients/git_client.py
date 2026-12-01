import os
import subprocess
from testsynapse.utils.config import CONFIG, WORKSPACE_BASE
from testsynapse.utils.logger import logger
from testsynapse.utils.helpers import print_separator

def get_git_commit(repo_dir):
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repo_dir, capture_output=True, text=True, check=True
        )
        return result.stdout.strip()
    except Exception:
        return "UNKNOWN"

def get_git_branch(repo_dir):
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=repo_dir, capture_output=True, text=True, check=True
        )
        return result.stdout.strip()
    except Exception:
        return "UNKNOWN"

def sync_repository(repo_name):
    print_separator(logger, f"Git Repository Sync: [{repo_name}]")

    repo_cfg = CONFIG["repositories"].get(repo_name)
    if not repo_cfg:
        raise ValueError(f"Git configuration for project [{repo_name}] not found in config.yaml!")

    git_url = repo_cfg.get("git_url") or repo_cfg.get("url")
    branch = repo_cfg.get("branch", "main")
    repo_dir = os.path.join(WORKSPACE_BASE, repo_name)

    os.makedirs(WORKSPACE_BASE, exist_ok=True)

    if not os.path.exists(os.path.join(repo_dir, ".git")):
        logger.info(f"[Git] Initial pull of project code [{repo_name}]...")
        subprocess.run(["git", "clone", "-b", branch, git_url, repo_dir], check=True)
    else:
        logger.info(f"[Git] Update project code [{repo_name}]...")
        subprocess.run(["git", "-C", repo_dir, "fetch", "--all"], check=True, stdout=subprocess.DEVNULL)
        subprocess.run(["git", "-C", repo_dir, "reset", "--hard", f"origin/{branch}"], check=True, stdout=subprocess.DEVNULL)
        subprocess.run(["git", "-C", repo_dir, "clean", "-fd"], check=True, stdout=subprocess.DEVNULL)

    commit = get_git_commit(repo_dir)
    current_branch = get_git_branch(repo_dir)

    logger.info(f"[Git] Branch : {current_branch}")
    logger.info(f"[Git] Commit : {commit}")

    return {
        "repo_dir": repo_dir,
        "branch": current_branch,
        "commit": commit,
    }
