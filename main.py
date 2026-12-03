import sys
import time
import threading
from testsynapse.agents.gitlab_agent import GitLabAgent
from testsynapse.agents.squash_agent import SquashTMAgent
from testsynapse.core.orchestrator import TestOrchestrator
from testsynapse.utils.logger import logger
from testsynapse.utils.config import REPO_NAME


def background_sync_worker(orchestrator: TestOrchestrator, interval_minutes: int = 15):
    """Background scheduled synchronization thread: Periodically performs bidirectional alignment and synchronization of GitLab test cases to Squash TM."""
    logger.info(f"[Worker] Background test case synchronization daemon thread started. Synchronization interval: {interval_minutes} minutes")
    while True:
        try:
            logger.info("[Worker] Starting scheduled test case synchronization...")
            orchestrator.run_synchronization()
        except Exception as e:
            logger.error(f"[Worker] Scheduled synchronization exception occurred: {e}")
        time.sleep(interval_minutes * 60)


if __name__ == "__main__":
    target_repo = REPO_NAME
    scm_agent = GitLabAgent(repo_name=target_repo)
    tms_agent = SquashTMAgent()

    orchestrator = TestOrchestrator(scm_agent=scm_agent, tms_agent=tms_agent, repo_name=target_repo)

    if len(sys.argv) > 1 and sys.argv[1] == "sync":
        orchestrator.run_synchronization()
    else:
        logger.info("================ TestSynapse Daemon Agent Start ================")

        sync_thread = threading.Thread(
            target=background_sync_worker, 
            args=(orchestrator, 15), 
            daemon=True
        )

        scanner_thread = threading.Thread(
            target=orchestrator.background_scanner_worker,
            args=(10,),
            daemon=True
        )

        dispatcher_thread = threading.Thread(
            target=orchestrator.background_dispatcher_worker,
            daemon=True
        )

        sync_thread.start()
        scanner_thread.start()
        dispatcher_thread.start()

        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            logger.info("TestSynapse Daemon Agent received termination signal, shutting down safely...")

