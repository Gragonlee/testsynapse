import re
from datetime import datetime
from testsynapse.agents.base import BaseTMSAgent
from testsynapse.utils.logger import logger
from testsynapse.utils.config import SQUASH_URL, session  # 引入全局配置的 session
from testsynapse.clients.squash_client import report_results_to_squash


class SquashTMAgent(BaseTMSAgent):

    def _get_or_create_project(self, repo_name: str) -> int:
        """
        Check whether a project corresponding to the repository name exists in Squash TM.

        If no such project exists, automatically create a new one via the API
        and return the project ID.
        """
        projects_url = f"{SQUASH_URL}/api/rest/latest/projects"

        page = 0
        while True:
            try:
                response = session.get(f"{projects_url}?page={page}&size=50", timeout=10)
                if response.status_code != 200:
                    logger.error(
                        f"[SquashAgent] Failed to retrieve the project list: HTTP {response.status_code} - {response.text}")
                    break

                data = response.json()
                projects = data.get("_embedded", {}).get("projects", [])

                for proj in projects:
                    if proj.get("name") == repo_name:
                        logger.info(
                            f"[SquashAgent] Found a matching Squash project: {repo_name} (ID: {proj.get('id')})")
                        return proj.get("id")

                page_info = data.get("page", {})
                if page + 1 >= page_info.get("totalPages", 1):
                    break
                page += 1
            except Exception as e:
                logger.error(f"[SquashAgent] Failed to query the project: {e}")
                break

        logger.info(f"[SquashAgent] Project [{repo_name}] not found. Creating it automatically...")
        payload = {
            "_type": "project",
            "name": repo_name,
            "label": "Auto-created by TestSynapse",
            "description": f"<p>Auto-synced project for repository {repo_name}</p>"
        }

        try:
            response = session.post(projects_url, json=payload, timeout=10)
            if response.status_code in (200, 201):
                new_proj = response.json()
                proj_id = new_proj.get("id")
                logger.info(f"[SquashAgent] Successfully created the Squash project: {repo_name} (ID: {proj_id})")
                return proj_id
            else:
                logger.error(
                    f"[SquashAgent] Failed to create the project: HTTP {response.status_code} - {response.text}")
        except Exception as e:
            logger.error(f"[SquashAgent] Error to create project: {e}")

        return None

    def fetch_test_cases(self, repo_name: str = "squash-playwright-demo") -> list:
        """
        Retrieve all test cases under the specified project and populate their
        automated_test_reference by querying the test case detail endpoints.
        """
        project_id = self._get_or_create_project(repo_name)
        if not project_id:
            return []

        url = f"{SQUASH_URL}/api/rest/latest/projects/{project_id}/test-cases?page=0&size=10000"
        detailed_cases = []

        try:
            response = session.get(url, timeout=10)
            if response.status_code != 200:
                logger.error(
                    f"[SquashAgent] Failed to retrieve the project test case list: HTTP {response.status_code} - {response.text}")
                return []

            data = response.json()
            basic_cases = data.get("_embedded", {}).get("test-cases", [])

            for bc in basic_cases:
                self_href = bc.get("_links", {}).get("self", {}).get("href")
                if not self_href:
                    continue

                detail_resp = session.get(self_href, timeout=10)
                if detail_resp.status_code == 200:
                    tc_detail = detail_resp.json()
                    detailed_cases.append(tc_detail)
                else:
                    logger.warning(f"[SquashAgent] Failed to retrieve test case details: {self_href}")

        except Exception as e:
            logger.error(f"[SquashAgent] Error to retrieve test case: {e}")

        logger.info(
            f"[SquashAgent] Successfully pulled {len(detailed_cases)} test case details from the Squash project [{repo_name}].")
        return detailed_cases

    def update_test_case(self, existing_tc: dict, test_case_data: dict) -> bool:
        """
        Full-Feature Intelligent Alignment:

        Basic attributes (e.g., name) are updated via PATCH /test-cases/{id}.
        Test steps are updated using an atomic overwrite strategy: explicitly GET to retrieve,
        batch DELETE to clear existing steps, and then batch POST to write the latest steps.
        """
        tc_id = existing_tc.get("id")
        test_case_url = f"{SQUASH_URL}/api/rest/latest/test-cases/{tc_id}"

        old_name = existing_tc.get("name", "")
        new_name = test_case_data.get("name", "")
        if old_name != new_name:
            payload = {
                "_type": "test-case",
                "name": new_name
            }
            try:
                resp = session.patch(test_case_url, json=payload, timeout=10)
                if resp.status_code not in (200, 204):
                    logger.error(
                        f"[SquashAgent] Failed to update test case name: HTTP {resp.status_code} - {resp.text}")
                    return False
                logger.info(f"[SquashAgent] Test case name updated successfully: '{old_name}' -> '{new_name}'")
            except Exception as e:
                logger.error(f"[SquashAgent] Exception occurred while updating test case name: {e}")
                return False

        steps_base_url = f"{SQUASH_URL}/api/rest/latest/test-cases/{tc_id}/steps"

        try:
            steps_resp = session.get(steps_base_url, timeout=10)
            if steps_resp.status_code == 200:
                data = steps_resp.json()
                existing_steps = data.get("_embedded", {}).get("steps", [])
                step_ids = [str(step.get("id")) for step in existing_steps if step.get("id")]

                logger.info(f"[SquashAgent-Debug] Parsed old steps IDs: {step_ids}")

                if step_ids:
                    ids_str = ",".join(step_ids)
                    batch_del_url = f"{SQUASH_URL}/api/rest/latest/test-steps/{ids_str}"
                    logger.info(f"[SquashAgent-Debug] Requesting batch deletion: {batch_del_url}")

                    del_resp = session.delete(batch_del_url, timeout=10)
                    if del_resp.status_code in (200, 204):
                        logger.info(
                            f"[SquashAgent] Successfully batch cleared old steps for test case [ID: {tc_id}] with IDs: {ids_str}")
                    else:
                        logger.error(
                            f"[SquashAgent] Failed to batch clear steps: HTTP {del_resp.status_code} - {del_resp.text}")
        except Exception as e:
            logger.warning(f"[SquashAgent] Exception occurred while clearing old steps: {e}")

        extracted_step_texts = test_case_data.get("steps", [])
        for step_text in extracted_step_texts:
            step_post_payload = {
                "_type": "action-step",
                "action": f"<p>{step_text}</p>",
                "expected_result": "<p>自动执行断言成功</p>"
            }
            try:
                post_resp = session.post(steps_base_url, json=step_post_payload, timeout=10)
                if post_resp.status_code not in (200, 201):
                    logger.error(
                        f"[SquashAgent] Failed to write steps: HTTP {post_resp.status_code} - {post_resp.text}")
            except Exception as e:
                logger.error(f"[SquashAgent] Exception occurred while writing steps: {e}")

        logger.info(
            f"[SquashAgent] Successfully completed intelligent alignment for test case -> [{new_name}] (ID: {tc_id}) [Step count: {len(extracted_step_texts)}]")
        return True

    def _get_or_create_folder_path(self, project_id: int, folder_parts: list) -> int:
        """
        Recursively check or create nested folders in Squash TM and return the ID of the deepest folder.
        """
        if not folder_parts:
            return project_id

        if not hasattr(self, "_folder_cache"):
            self._folder_cache = {}

        current_parent_id = project_id
        current_parent_type = "project"

        for i in range(len(folder_parts)):
            sub_path = tuple(folder_parts[:i + 1])
            cache_key = (project_id, sub_path)

            if cache_key in self._folder_cache:
                current_parent_id = self._folder_cache[cache_key]
                current_parent_type = "test-case-folder"
                continue

            folder_name_clean = folder_parts[i].strip()

            if current_parent_type == "project":
                content_url = f"{SQUASH_URL}/api/rest/latest/projects/{current_parent_id}/content?size=500"
            else:
                content_url = f"{SQUASH_URL}/api/rest/latest/test-case-folders/{current_parent_id}/content?size=500"

            found_folder_id = None
            try:
                resp = session.get(content_url, timeout=10)
                if resp.status_code == 200:
                    items = resp.json().get("_embedded", {}).get("content", [])
                    for item in items:
                        item_type = item.get("_type", "")
                        item_name = item.get("name", "").strip()
                        if item_type in ("test-case-folder", "folder") and item_name == folder_name_clean:
                            found_folder_id = item.get("id")
                            break
            except Exception as e:
                logger.error(f"[SquashAgent] Exception occurred while querying directory [{folder_name_clean}]: {e}")

            if not found_folder_id:
                folder_api = f"{SQUASH_URL}/api/rest/latest/test-case-folders"
                payload = {
                    "_type": "test-case-folder",
                    "name": folder_name_clean,
                    "description": "Auto-created folder by TestSynapse",
                    "parent": {
                        "_type": current_parent_type,
                        "id": current_parent_id
                    }
                }
                try:
                    create_resp = session.post(folder_api, json=payload, timeout=10)
                    if create_resp.status_code in (200, 201):
                        found_folder_id = create_resp.json().get("id")
                        logger.info(
                            f"[SquashAgent] Successfully created Squash directory: [{folder_name_clean}] (ID: {found_folder_id})")
                    else:
                        logger.warning(
                            f"[SquashAgent] Directory [{folder_name_clean}] already exists (412), re-verifying...")
                        retry_resp = session.get(content_url, timeout=10)
                        if retry_resp.status_code == 200:
                            for item in retry_resp.json().get("_embedded", {}).get("content", []):
                                if item.get("name", "").strip() == folder_name_clean:
                                    found_folder_id = item.get("id")
                                    break
                except Exception as e:
                    logger.error(f"[SquashAgent] Exception occurred while creating directory: {e}")

            if not found_folder_id:
                logger.error(f"[SquashAgent] Unable to locate the ID for directory [{folder_name_clean}].")
                break

            self._folder_cache[cache_key] = found_folder_id
            current_parent_id = found_folder_id
            current_parent_type = "test-case-folder"

        return current_parent_id

    def create_test_case(self, test_case_data: dict, repo_name: str = "squash-playwright-demo") -> bool:
        """
        Register new test cases scanned from GitLab (including directories and extracted steps) into the corresponding Squash TM project.
        """
        project_id = self._get_or_create_project(repo_name)
        if not project_id:
            return False

        folder_path_parts = test_case_data.get("folder_path", [])
        parent_id = self._get_or_create_folder_path(project_id, folder_path_parts)
        parent_type = "project" if parent_id == project_id else "test-case-folder"

        url = f"{SQUASH_URL}/api/rest/latest/test-cases"

        extracted_steps = test_case_data.get("steps", [])
        squash_steps = []
        for step_text in extracted_steps:
            squash_steps.append({
                "_type": "action-step",
                "action": f"<p>{step_text}</p>",
                "expected_result": "<p>自动执行断言成功</p>"
            })
        raw_ref = test_case_data.get("reference", "REF_AUTO")
        chinese_part = raw_ref[:50]

        payload = {
            "_type": "test-case",
            "name": test_case_data.get("name"),
            "reference": chinese_part,
            "parent": {
                "_type": parent_type,
                "id": parent_id
            },
            "importance": "MEDIUM",
            "status": "UNDER_REVIEW",
            "nature": {
                "code": "NAT_FUNCTIONAL_TESTING"
            },
            "type": {
                "code": "TYP_COMPLIANCE_TESTING"
            },
            "description": f"<p>{test_case_data.get('description', '')}</p><p><b> Automated Reference:</b> {test_case_data.get('automated_test_reference')}</p>",
            "automated_test_reference": test_case_data.get("automated_test_reference"),
            "steps": squash_steps
        }

        try:
            response = session.post(url, json=payload, timeout=10)
            if response.status_code in (200, 201):
                logger.info(
                    f"[SquashAgent] Successfully registered test case in Squash (including directory and steps) -> [{test_case_data.get('name')}]")
                return True
            else:
                logger.error(
                    f"[SquashAgent] Failed to register test case: HTTP {response.status_code} - {response.text}")
                return False
        except Exception as e:
            logger.error(f"[SquashAgent] Exception occurred while registering test case: {e}")
            return False

    def report_results(self, execution_results: list, suite_report_file: str, suite_status: str) -> dict:
        return report_results_to_squash(
            execution_results=execution_results,
            suite_report_file=suite_report_file,
            suite_status=suite_status
        )

    def fetch_iteration_test_plan(self, iteration_id: int) -> list:
        """
        Retrieve the list of test plan tasks for the specified iteration (automatically handle pagination to fetch all test cases).
        """
        url = f"{SQUASH_URL}/api/rest/latest/iterations/{iteration_id}/test-plan"
        all_test_plan_items = []

        params = {
            "page": 0,
            "size": 50
        }

        try:
            while True:
                response = session.get(url, params=params, timeout=10)
                if response.status_code == 200:
                    data = response.json()

                    embedded = data.get("_embedded", {})
                    items = embedded.get("test-plan", [])
                    all_test_plan_items.extend(items)

                    page_info = data.get("page", {})
                    current_page = page_info.get("number", 0)
                    total_pages = page_info.get("totalPages", 1)

                    logger.info(
                        f"[SquashAgent] Successfully retrieved page {current_page + 1}/{total_pages} for iteration [{iteration_id}], containing {len(items)} items.")

                    if current_page + 1 >= total_pages or not items:
                        break

                    params["page"] += 1
                else:
                    logger.error(
                        f"[SquashAgent] Failed to retrieve iteration test plan: HTTP {response.status_code} - {response.text}")
                    break

            logger.info(
                f"[SquashAgent] Test plan retrieval for iteration [{iteration_id}] completed, with a total of {len(all_test_plan_items)} test cases.")
            return all_test_plan_items

        except Exception as e:
            logger.error(f"[SquashAgent] Exception occurred while retrieving iteration test plan: {e}")
            return []

    def update_iteration_status(self, iteration_id: int, status: str = "FINISHED", description: str = None) -> bool:
        """
        Update the status and description of the specified iteration (e.g., write back the status after test execution is complete).
        Optional status values: 'UNDEFINED', 'PLANNED', 'IN_PROGRESS', 'FINISHED', 'ARCHIVED'
        """
        url = f"{SQUASH_URL}/api/rest/latest/iterations/{iteration_id}"

        payload = {
            "_type": "patched iteration",
            "status": status,
            "actual_end_auto": True
        }

        if description:
            payload["description"] = description

        try:
            response = session.patch(url, json=payload, timeout=10)
            if response.status_code in (200, 204):
                logger.info(f"[SquashAgent] Successfully updated iteration [{iteration_id}] status to: {status}")
                return True
            else:
                logger.error(
                    f"[SquashAgent] Failed to update iteration status: HTTP {response.status_code} - {response.text}")
                return False
        except Exception as e:
            logger.error(f"[SquashAgent] Exception occurred while updating iteration status: {e}")
            return False

    def poll_next_executable_iteration(self) -> int:
        """
        Automatically poll all Campaigns to dynamically identify Iteration IDs requiring execution based on their status and the EXEC_TIME specified in the description.

        Matching Rules:

        1. Check for EXEC_TIME in description:

            If the format "EXEC_TIME: YYYY-MM-DDTHH:MM:SS" is present, trigger execution if the current time is greater than or equal to EXEC_TIME and the status is not DONE.

        2. Check for new Web-created tasks:

            If status is "UNDEFINED" and progress_status is "READY", trigger execution (indicating a ready task created via the Web interface).

        3. Skip completed tasks:

            If progress_status is "DONE", skip by default (unless a new EXEC_TIME overrides this state).
        """
        campaigns_url = f"{SQUASH_URL}/api/rest/latest/campaigns"
        page = 0
        current_time = datetime.now()

        while True:
            try:
                response = session.get(f"{campaigns_url}?page={page}&size=50", timeout=10)
                if response.status_code != 200:
                    logger.error(
                        f"[SquashAgent] Failed to retrieve Campaign list: HTTP {response.status_code} - {response.text}")
                    break

                data = response.json()
                campaigns = data.get("_embedded", {}).get("campaigns", [])

                for camp_basic in campaigns:
                    camp_id = camp_basic.get("id")

                    detail_resp = session.get(f"{campaigns_url}/{camp_id}", timeout=10)
                    if detail_resp.status_code != 200:
                        continue

                    camp = detail_resp.json()
                    progress_status = camp.get("progress_status")
                    status = camp.get("status")
                    description = camp.get("description") or ""

                    exec_time_match = re.search(r"EXEC_TIME:\s*([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})",
                                                description)
                    is_time_triggered = False
                    if exec_time_match:
                        exec_time_str = exec_time_match.group(1)
                        try:
                            exec_time = datetime.fromisoformat(exec_time_str)
                            if current_time >= exec_time and progress_status != "DONE":
                                is_time_triggered = True
                        except ValueError:
                            pass

                    is_ready_new = (status == "UNDEFINED" and progress_status == "READY")

                    if is_time_triggered or is_ready_new:
                        iterations = camp.get("iterations", [])
                        if iterations:
                            target_iter_id = iterations[0].get("id")
                            logger.info(
                                f"[SquashAgent] Discovered pending task! Campaign: [{camp.get('name')} (ID: {camp_id})], Iteration ID: {target_iter_id}")
                            return target_iter_id

                page_info = data.get("page", {})
                if page + 1 >= page_info.get("totalPages", 1):
                    break
                page += 1
            except Exception as e:
                logger.error(f"[SquashAgent] Exception occurred while polling Campaigns: {e}")
                break

        logger.info("[SquashAgent] No new tasks requiring execution were found.")
        return None

    def fetch_executable_iterations(self) -> dict:
        """
        Full-Feature Task Scanner:

        Prioritize checking EXEC_TIME: Trigger execution when the time is reached or in the future, overriding status restrictions.
        Secondly, check status-driven logic: If the status is reverted to PLANNED or UNDEFINED and test plan cases exist, immediately enter the Ready queue for execution.
        """
        campaigns_url = f"{SQUASH_URL}/api/rest/latest/campaigns"
        page = 0
        current_time = datetime.now()

        ready_tasks = []
        scheduled_tasks = []

        while True:
            try:
                response = session.get(f"{campaigns_url}?page={page}&size=100", timeout=10)
                if response.status_code != 200:
                    break

                data = response.json()
                campaigns = data.get("_embedded", {}).get("campaigns", [])

                for camp_basic in campaigns:
                    camp_id = camp_basic.get("id")
                    detail_resp = session.get(f"{campaigns_url}/{camp_id}", timeout=10)
                    if detail_resp.status_code != 200:
                        continue

                    camp = detail_resp.json()
                    camp_name = camp.get("name")
                    camp_description = camp.get("description") or ""

                    iterations = camp.get("iterations", [])
                    for iter_basic in iterations:
                        iter_id = iter_basic.get("id")

                        iter_resp = session.get(f"{SQUASH_URL}/api/rest/latest/iterations/{iter_id}", timeout=10)
                        if iter_resp.status_code != 200:
                            continue

                        iter_detail = iter_resp.json()
                        iter_status = iter_detail.get("status")
                        iter_name = iter_detail.get("name") or "Iteration"
                        iter_description = iter_detail.get("description") or camp_description

                        test_plan_resp = session.get(f"{SQUASH_URL}/api/rest/latest/iterations/{iter_id}/test-plan",
                                                     timeout=10)
                        test_plan_items = []
                        if test_plan_resp.status_code == 200:
                            test_plan_data = test_plan_resp.json()
                            test_plan_items = test_plan_data.get("_embedded", {}).get("test-plan", [])

                        if not test_plan_items:
                            logger.info(
                                f"[SquashAgent] Iteration [{iter_id}] ({iter_name}) has an empty test plan, skipping.")
                            continue

                        logger.info(
                            f"[SquashAgent] Successfully retrieved test plan for iteration [{iter_id}], with a total of {len(test_plan_items)} test cases.")

                        task_full_name = f"{camp_name} -> {iter_name}"

                        exec_time_match = re.search(
                            r"EXEC_TIME:\s*([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})", iter_description)
                        if exec_time_match:
                            try:
                                exec_time = datetime.fromisoformat(exec_time_match.group(1))
                                task_info = {
                                    "campaign_id": camp_id,
                                    "iteration_id": iter_id,
                                    "name": task_full_name,
                                    "exec_time": exec_time
                                }
                                if current_time >= exec_time:
                                    ready_tasks.append(task_info)
                                else:
                                    scheduled_tasks.append(task_info)
                                continue
                            except ValueError:
                                pass

                        if iter_status in ("DONE", "FINISHED"):
                            continue

                        if iter_status in ("UNDEFINED", "PLANNED", None):
                            ready_tasks.append({
                                "campaign_id": camp_id,
                                "iteration_id": iter_id,
                                "name": task_full_name,
                                "exec_time": None
                            })

                page_info = data.get("page", {})
                if page + 1 >= page_info.get("totalPages", 1):
                    break
                page += 1
            except Exception as e:
                logger.error(f"[SquashAgent] Exception occurred while scanning Iteration tasks: {e}")
                break

        scheduled_tasks.sort(key=lambda x: x["exec_time"])
        logger.info(
            f"[SquashAgent] Scanning Iteration tasks, immediate tasks: {ready_tasks}, scheduled tasks: {scheduled_tasks}")

        return {
            "ready": ready_tasks,
            "scheduled": scheduled_tasks
        }

