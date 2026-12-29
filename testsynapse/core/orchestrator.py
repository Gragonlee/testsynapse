import os, time
import threading
from queue import Queue, Empty
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from testsynapse.agents.base import BaseSCMAgent, BaseTMSAgent
from testsynapse.core.runner import run_test_in_docker
from testsynapse.utils.logger import logger
from testsynapse.utils.helpers import now_string, timestamp_for_run, print_separator
from testsynapse.utils.config import REPORT_BASE, ITERATION_ID, AGENT_VERSION, session, runner_cfg
from testsynapse.clients.squash_client import fetch_test_cases, report_results_to_squash, save_payload
from testsynapse.clients.git_client import sync_repository
from testsynapse.core.scheduler import build_suite_report


class TestOrchestrator:
    """Test Coordination Center Scheduling Hub (for Plugin Agent Orchestration)"""

    def __init__(self, scm_agent: BaseSCMAgent, tms_agent: BaseTMSAgent, repo_name: str):
        self.scm_agent = scm_agent
        self.tms_agent = tms_agent
        self.repo_name = repo_name

        self.running_iterations = set()
        self.task_queue = Queue()
        self.processed_iteration_signatures = set()
        self.lock = threading.Lock()

    def calculate_dynamic_concurrency(self, total_cases: int) -> int:
        """
        Dynamically calculate the optimal concurrency based on the step interval strategy in the configuration file, combined with the host CPU core count and the global upper limit.
        """
        cpu_cores = os.cpu_count() or 2

        max_configured = int(runner_cfg.get("max_concurrent_containers", 4))

        tiers = runner_cfg.get("concurrency_tiers", [
            {"max_cases": 30, "containers": 1},
            {"max_cases": 60, "containers": 2},
            {"max_cases": 90, "containers": 3}
        ])

        sorted_tiers = sorted(tiers, key=lambda x: x["max_cases"])

        suggested = max_configured
        for tier in sorted_tiers:
            if total_cases <= tier["max_cases"]:
                suggested = tier["containers"]
                break

        effective_concurrency = min(max_configured, cpu_cores, suggested, total_cases)
        return max(1, effective_concurrency)

    def fetch_test_cases_for_iteration(self, iteration_id: int) -> list:
        """Get test case details from the test plan by specified iteration ID."""
        test_plan_items = self.tms_agent.fetch_iteration_test_plan(iteration_id)
        detailed_cases = []

        for item in test_plan_items:
            ref_tc = item.get("referenced_test_case")
            if not ref_tc:
                continue

            tc_id = ref_tc.get("id")
            tc_name = ref_tc.get("name")
            tc_ref = ref_tc.get("reference")

            tc_link = ref_tc.get("_links", {}).get("self", {}).get("href")
            
            case_data = None
            if tc_link:
                try:
                    resp = session.get(tc_link, timeout=10)
                    if resp.status_code == 200:
                        case_data = resp.json()
                except Exception as e:
                    logger.error(f"[Orchestrator] Exception occurred while retrieving test case details: {e}")

            if not case_data:
                case_data = {
                    "id": tc_id,
                    "name": tc_name,
                    "automated_test_reference": tc_ref
                }
            else:
                if "automated_test_reference" not in case_data and "reference" in case_data:
                    case_data["automated_test_reference"] = case_data["reference"]

            if case_data:
                detailed_cases.append(case_data)

        logger.info(f"[Orchestrator] Successfully parsed {len(detailed_cases)} executable test cases for iteration [{iteration_id}].")
        return detailed_cases

    def run_poll_and_dispatch(self):
        """Main loop for continuous polling and time-queue-based task scheduling (with silent noise-reduction logging)"""
        print_separator(logger, "TestSynapse Intelligent Scheduling Listener Service Started")

        last_empty_log_time = 0

        while True:
            try:
                tasks = self.tms_agent.fetch_executable_iterations()
                ready_tasks = tasks["ready"]
                scheduled_tasks = tasks["scheduled"]

                if ready_tasks:
                    task = ready_tasks.pop(0)
                    logger.info(f"[Orchestrator] Instant ready tasks discovered: [{task['name']}] (Iteration ID: {task['iteration_id']})")
                    self.run_execution_for_iteration(task['iteration_id'])
                    continue

                elif scheduled_tasks:
                    next_task = scheduled_tasks[0]
                    wait_seconds = (next_task["exec_time"] - datetime.now()).total_seconds()

                    if wait_seconds > 0:
                        logger.info(
                            f"[Orchestrator] No immediate tasks available. Latest scheduled task: [{next_task['name']}] "
                            f"Scheduled to execute at {next_task['exec_time'].isoformat()}, waiting for approximately {int(wait_seconds)} seconds..."
                        )
                        sleep_interval = min(30, wait_seconds)
                        time.sleep(sleep_interval)
                        continue
                    else:
                        logger.info(f"[Orchestrator] Scheduled task time reached, starting execution: [{next_task['name']}]")
                        self.run_execution_for_iteration(next_task['iteration_id'])
                        continue

                else:
                    current_time = time.time()
                    if current_time - last_empty_log_time > 60:
                        logger.info("[Orchestrator] There are no new pending tasks for the moment, and the Agent is running secure monitoring in the background......")
                        last_empty_log_time = current_time
                    time.sleep(10)
            except Exception as e:
                logger.error(f"[Orchestrator] Polling scheduling exception: {e}")
                time.sleep(30)

    def run_synchronization(self):
        """Two-way alignment and synchronization process for test cases"""
        print_separator(logger, "TestSynapse Test Case Synchronization Service Started......")

        try:
            git_info = self.scm_agent.sync_repository()
        except ValueError as e:
            logger.error(f"[Orchestrator] Repository configuration validation failed: {e}")
            logger.error(
                f"[Orchestrator] Hint: Please verify that the Git repository URL and branch for project [{self.repo_name}] are correctly configured in the local config.yaml file.")
            return
        except Exception as e:
            logger.error(f"[Orchestrator] An unknown exception occurred while synchronizing the GitLab repository.: {e}")
            return

        git_cases = self.scm_agent.scan_test_cases(git_info["repo_dir"], self.repo_name)
        if not git_cases:
            logger.warning(f"[Orchestrator] No test cases that meet the specifications were scanned in the repository [{self.repo_name}].")
            return

        project_id = self.tms_agent._get_or_create_project(self.repo_name)
        if not project_id:
            logger.error(f"[Orchestrator] Unable to find or create the project in Squash TM: {self.repo_name}")
            return

        existing_cases = self.tms_agent.fetch_test_cases(self.repo_name)

        existing_ref_to_object = {}
        for tc in existing_cases:
            auto_ref = tc.get("automated_test_reference")
            if auto_ref:
                existing_ref_to_object[auto_ref] = tc

        logger.info(f"[Orchestrator] Matching automation references already exist in Squash TM: {len(existing_ref_to_object)}")

        synced_count = 0
        updated_count = 0
        
        for tc in git_cases:
            auto_ref = tc["automated_test_reference"]
            if auto_ref not in existing_ref_to_object:
                logger.info(f"[Orchestrator] New test cases detected; preparing to synchronize with Squash. -> {tc['name']} ({auto_ref})")
                if self.tms_agent.create_test_case(tc, self.repo_name):
                    synced_count += 1
            else:
                existing_id = existing_ref_to_object[auto_ref]
                logger.debug(f"[Orchestrator] Test case already exists; performing incremental update: {auto_ref} (ID: {existing_id})")
                if self.tms_agent.update_test_case(existing_id, tc):
                    updated_count += 1

        logger.info(f"[Orchestrator] Synchronization completed! Added {synced_count} test cases, updated {updated_count} test cases.")


    def run_execution(self):
        """Test Execution and Container Scheduling Process"""
        print_separator(logger, "TestSynapse scheduling task started")

        run_id = f"run_{timestamp_for_run()}"
        current_report_dir = os.path.join(REPORT_BASE, run_id)
        os.makedirs(current_report_dir, exist_ok=True)

        logger.info(f"[Report] Current execution directory: {current_report_dir}")
        suite_start = now_string()

        test_cases = fetch_test_cases()
        if not test_cases:
            logger.warning("[Agent] No executable automated tests found.")
            return

        execution_results = []
        last_git_info = {"branch": "main", "commit": "UNKNOWN"}

        for index, test_case in enumerate(test_cases, start=1):
            print_separator(logger, f"Execute the test {index}/{len(test_cases)}: {test_case['name']}")
            auto_ref = test_case["automated_test_reference"]
            repo_name = auto_ref.split("/")[0]

            try:
                git_info = sync_repository(repo_name)
                last_git_info = git_info

                result = run_test_in_docker(
                    test_case=test_case,
                    git_info=git_info,
                    test_report_dir=current_report_dir,
                )
            except Exception as e:
                logger.error(f"[Agent ERROR] TC={test_case['id']} {e}")
                result = {
                    "test_case": test_case,
                    "status": "ERROR",
                    "duration": 0,
                    "exit_code": -1,
                    "failure_details": str(e),
                    "ai_analysis": {
                        "category": "ENVIRONMENT_ISSUE",
                        "confidence": 1.0,
                        "root_cause": str(e),
                        "suggestion": "Check the runtime environment, Docker status, or dependency configuration."
                    },
                    "execution_file": None,
                    "output": str(e),
                    "test_case_dir": None,
                    "junit_file": None,
                    "allure_dir": None,
                }

            execution_results.append(result)

        has_error = any(x["status"] == "ERROR" for x in execution_results)
        has_failure = any(x["status"] == "FAILURE" for x in execution_results)
        suite_status = "FAILURE" if (has_error or has_failure) else "SUCCESS"
        suite_end = now_string()

        suite_report = build_suite_report(
            run_id=run_id,
            git_info=last_git_info,
            execution_results=execution_results,
            suite_status=suite_status,
            suite_start=suite_start,
            suite_end=suite_end,
        )

        suite_report_file = os.path.join(current_report_dir, "agent_execution_report.html")
        with open(suite_report_file, "w", encoding="utf-8") as f:
            f.write(suite_report)

        report_result = report_results_to_squash(
            execution_results=execution_results,
            suite_report_file=suite_report_file,
            suite_status=suite_status,
        )

        save_payload(current_report_dir, report_result["payload"])

        if ITERATION_ID:
            total_planned = len(test_cases)
            total_executed = len(execution_results)

            if total_executed >= total_planned > 0:
                iteration_status = "FINISHED"
                summary_desc = (
                    f"<p><b>TestSynapse Agent Execution completed</b></p>"
                    f"<p>Planned test cases: {total_planned} | Actually completed: {total_executed}</p>"
                    f"<p>Overall suite status: {suite_status} | Time: {now_string()}</p>"
                )
            else:
                iteration_status = "IN_PROGRESS"
                summary_desc = (
                    f"<p><b> TestSynapse Agent Abnormally interrupted or incompletely executed</b></p>"
                    f"<p>Planned test cases: {total_planned} | Actually completed: {total_executed}</p>"
                    f"<p>Please check the Agent logs to troubleshoot the cause of the crash.</p>"
                )

            try:
                self.tms_agent.update_iteration_status(
                    iteration_id=int(ITERATION_ID),
                    status=iteration_status,
                    description=summary_desc
                )
            except Exception as e:
                logger.error(f"[Orchestrator] Failed to write back the iteration status to Squash TM: {e}")

        print_separator(logger, "Agent Execution Finished")
        logger.info(f"Suite Status: {suite_status} | HTTP Status: {report_result['status_code']}")

    def run_execution_for_iteration(self, iteration_id: int):
        """Complete execution process for the specified Iteration ID (supports intelligent concurrent scheduling of multiple containers)"""
        with self.lock:
            keys_to_remove = [sig for sig in self.processed_iteration_signatures if sig.startswith(f"{iteration_id}_")]
            for k in keys_to_remove:
                self.processed_iteration_signatures.remove(k)

        print_separator(logger, f"TestSynapse scheduling task started [Iteration ID: {iteration_id}]")

        run_id = f"run_{timestamp_for_run()}"
        current_report_dir = os.path.join(REPORT_BASE, run_id)
        os.makedirs(current_report_dir, exist_ok=True)

        logger.info(f"[Report] Current execution directory：{current_report_dir}")
        suite_start = now_string()

        test_cases = self.fetch_test_cases_for_iteration(iteration_id)
        if not test_cases:
            logger.warning(f"[Agent] No executable automated tests found in Iteration [{iteration_id}].")
            self.tms_agent.update_iteration_status(iteration_id, "FINISHED", "<p>No test cases found in test plan.</p>")
            return

        last_git_info = {"branch": "main", "commit": "UNKNOWN"}

        try:
            sample_auto_ref = test_cases[0].get("automated_test_reference", "")
            if sample_auto_ref:
                repo_name = sample_auto_ref.split("/")[0]
                last_git_info = sync_repository(repo_name)
        except Exception as e:
            logger.error(f"[Orchestrator] Pre-sync code repository exception: {e}")

        max_containers = int(runner_cfg.get("max_concurrent_containers", 4))
        concurrency_limit = self.calculate_dynamic_concurrency(len(test_cases))
    
        logger.info(f"[Orchestrator] Dynamic concurrency scheduling strategy: Total test cases={len(test_cases)}, Enabled concurrent containers={concurrency_limit} (Maximum allowed={max_containers})")

        execution_results = [None] * len(test_cases)

        def execute_single_case(index, test_case):
            """Single Test Case Execution Worker"""
            test_name = test_case.get('name')
            logger.info(f"▶ Starting test execution {index+1}/{len(test_cases)}: {test_name}")
            auto_ref = test_case.get("automated_test_reference")
        
            if not auto_ref:
                logger.warning(f"[Agent] Test case [{test_name}] is missing automated_test_reference, skipping.")
                return index, {
                    "test_case": test_case,
                    "status": "SKIPPED",
                    "duration": 0,
                    "exit_code": -1,
                    "failure_details": "Missing automated_test_reference",
                    "execution_file": None,
                    "output": "Skipped",
                    "junit_file": None,
                    "allure_dir": None,
                }

            try:
                result = run_test_in_docker(
                    test_case=test_case,
                    git_info=last_git_info,
                    test_report_dir=current_report_dir,
                )
            except Exception as e:
                logger.error(f"[Agent ERROR] TC={test_case.get('id')} {e}")
                result = {
                    "test_case": test_case,
                    "status": "ERROR",
                    "duration": 0,
                    "exit_code": -1,
                    "failure_details": str(e),
                    "ai_analysis": {
                        "category": "ENVIRONMENT_ISSUE",
                        "confidence": 1.0,
                        "root_cause": str(e),
                        "suggestion": "Check the runtime environment, Docker status, or dependency configuration."
                    },
                    "execution_file": None,
                    "output": str(e),
                    "test_case_dir": None,
                    "junit_file": None,
                    "allure_dir": None,
                }
            return index, result

        with ThreadPoolExecutor(max_workers=concurrency_limit) as executor:
            futures = [
                executor.submit(execute_single_case, idx, tc) 
                for idx, tc in enumerate(test_cases)
            ]
            for future in as_completed(futures):
                try:
                    idx, res = future.result()
                    execution_results[idx] = res
                    logger.info(f"[Result] Asynchronous task completed: TC={res['test_case'].get('id')} | Status={res['status']}")
                except Exception as exc:
                    logger.error(f"[Orchestrator] Unknown exception thrown during concurrent test case execution: {exc}")

        for res in execution_results:
            if res and res.get("status") == "ERROR":
                res["status"] = "FAILURE"

        has_error = any(
            x and x.get("status") == "ERROR"
            for x in execution_results
        )

        has_failure = any(
            x and x.get("status") == "FAILURE"
            for x in execution_results
        )
        suite_status = "FAILURE" if (has_error or has_failure) else "SUCCESS"
        suite_end = now_string()

        suite_report = build_suite_report(
            run_id=run_id,
            git_info=last_git_info,
            execution_results=execution_results,
            suite_status=suite_status,
            suite_start=suite_start,
            suite_end=suite_end,
        )

        suite_report_file = os.path.join(current_report_dir, "agent_execution_report.html")
        with open(suite_report_file, "w", encoding="utf-8") as f:
            f.write(suite_report)

        report_result = report_results_to_squash(
            execution_results=execution_results,
            suite_report_file=suite_report_file,
            suite_status=suite_status,
            iteration_id=iteration_id
        )

        save_payload(current_report_dir, report_result["payload"])

        total_planned = len(test_cases)
        total_executed = len([r for r in execution_results if r])
        if total_executed >= total_planned > 0:
            iteration_status = "FINISHED"
            summary_desc = (
                f"<p><b>TestSynapse Agent execution completed (Concurrency: {concurrency_limit})</b></p>"
                f"<p>Planned test cases: {total_planned} | Actually completed: {total_executed}</p>"
                f"<p>Overall Suite Status: {suite_status} | Time: {now_string()}</p>"
            )
        else:
            iteration_status = "IN_PROGRESS"
            summary_desc = f"<p><b> TestSynapse Agent Abnormally Interrupted</b></p>"

        try:
            self.tms_agent.update_iteration_status(
                iteration_id=int(iteration_id),
                status=iteration_status,
                description=summary_desc
            )
        except Exception as e:
            logger.error(f"[Orchestrator] Failed to write back the iteration status to Squash TM: {e}")

        print_separator(logger, "Agent Execution Finished")
        logger.info(f"Suite Status: {suite_status} | HTTP Status: {report_result['status_code']}")

    def background_scanner_worker(self, scan_interval: int = 10):
        """
        Producer Thread:
            High-frequency scanning of Squash TM to detect eligible new tasks (immediate or scheduled) and automatically append them to the task queue,
            thoroughly decoupling "scanning" from "execution".
        """
        logger.info("[Worker] The background task scanning daemon thread has been started...")
        while True:
            try:
                tasks = self.tms_agent.fetch_executable_iterations()
                ready_tasks = tasks.get("ready", [])
                scheduled_tasks = tasks.get("scheduled", [])

                with self.lock:
                    for task in ready_tasks:
                        iter_id = task["iteration_id"]

                        signature = f"{iter_id}_ready"


                        if iter_id in self.running_iterations:
                            continue

                        if signature not in self.processed_iteration_signatures:
                            self.task_queue.put(task)
                            self.processed_iteration_signatures.add(signature)
                            logger.info(f"[Orchestrator] New immediate task detected and successfully enqueued: [{task['name']}] (Iteration ID: {iter_id})")

                    for task in scheduled_tasks:
                        iter_id = task["iteration_id"]
                        exec_time_str = task["exec_time"].isoformat()
                        signature = f"{iter_id}_{exec_time_str}"

                        if datetime.now() >= task["exec_time"]:
                            if signature not in self.processed_iteration_signatures:
                                self.task_queue.put(task)
                                self.processed_iteration_signatures.add(signature)
                                logger.info(f"[Orchestrator] The scheduled task has reached its execution time and has been successfully enqueued: [{task['name']}] (Iteration ID: {iter_id})")

            except Exception as e:
                logger.error(f"[Orchestrator] Scanning task exception: {e}")

            time.sleep(scan_interval)

    def background_dispatcher_worker(self):
        """
        Consumer Thread:
            Continuously retrieves tasks from the task queue and safely schedules their execution.
            Even during long-running executions, the scanning thread continues to append new tasks to the queue in the background.
        """
        logger.info("[Worker] The background task scheduling and execution daemon thread has been started...")
        while True:
            try:
                task = self.task_queue.get(timeout=1)
                iteration_id = task["iteration_id"]
                task_name = task["name"]

                with self.lock:
                    self.running_iterations.add(iteration_id)

                try:
                    logger.info(f"[Orchestrator] Start dequeuing and executing tasks: [{task_name}] (Iteration ID: {iteration_id})")

                    self.run_execution_for_iteration(iteration_id)
                    logger.info(f"[Orchestrator] Task execution completed: [{task_name}] (Iteration ID: {iteration_id})")
                except Exception as e:
                    import traceback
                    logger.error(f"[Orchestrator] Task scheduling and execution exception: {e}\n{traceback.format_exc()}")
                finally:
                    with self.lock:
                        self.running_iterations.discard(iteration_id)
                    try:
                        self.task_queue.task_done()
                        logger.info(f"[Orchestrator] Task execution completed: [{task_name}] (Iteration ID: {iteration_id})")
                    except ValueError:
                        pass

            except Empty:
                continue
            except Exception as e:
                logger.error(f"[Orchestrator] Task scheduling and execution exception: {e}\n{traceback.format_exc()}")
