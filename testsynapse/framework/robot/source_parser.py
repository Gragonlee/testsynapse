"""Discover Robot Framework test cases from project source files."""
from pathlib import Path
from typing import Any, Dict, List, Sequence

from robot.api.parsing import Token, get_model

from testsynapse.utils.logger import logger
from testsynapse.utils.config import FRAMEWORK_OPTIONS


class RobotSourceParser:
    """Parse Robot source files and normalize cases for TestSynapse/GitLab sync."""

    EXCLUDED_DIRS = {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        "node_modules",
        ".robot",
        "results",
        "reports",
        "jenkins",
        "data",
        "libs",
        "resources",
        "commands",
        "config",
        "vars",
    }

    def __init__(self):
        robot_options = FRAMEWORK_OPTIONS.get("robot", {}) or {}
        self.test_dir = robot_options.get("test_dir", "auto")

    def scan_test_cases(
        self,
        repo_dir: str,
        repo_name: str
    ) -> List[Dict[str, Any]]:
        """Scan Robot test cases and return normalized test case data."""

        repo_path = Path(repo_dir).resolve()

        if not repo_path.is_dir():
            raise ValueError(f"Robot 项目目录不存在: {repo_path}")

        test_root = self._find_test_root(repo_path)

        if not test_root.is_dir():
            raise ValueError(
                f"Robot 测试目录不存在: {test_root}"
            )

        discovered: List[Dict[str, Any]] = []

        robot_files = sorted(
            file_path
            for file_path in test_root.rglob("*")
            if file_path.is_file()
            and file_path.suffix.lower() == ".robot"
            and not self._is_excluded(file_path, test_root)
        )

        for file_path in robot_files:
            try:
                # Only parse files that actually contain test cases.
                if not self._has_test_cases(file_path):
                    continue

                discovered.extend(
                    self.parse_file(
                        file_path=file_path,
                        repo_path=repo_path,
                        test_root=test_root,
                        repo_name=repo_name,
                    )
                )

            except Exception as exc:
                logger.error(
                    "[Robot Parser] 解析文件失败 %s: %s",
                    file_path,
                    exc,
                )

        logger.info(
            "[Robot Parser] Static scan completed. "
            "Framework=robot, Root=%s, Discovered=%s",
            test_root,
            len(discovered),
        )

        return discovered

    def scan_project(
        self,
        repo_dir: str,
        repo_name: str
    ) -> List[Dict[str, Any]]:
        """Compatibility alias for the previous scan_project interface."""

        return self.scan_test_cases(repo_dir, repo_name)

    def _find_test_root(self, repo_path: Path) -> Path:
        """
        Resolve Robot test root.

        Priority:
        1. Use configured test_dir when explicitly specified.
        2. Otherwise automatically detect directories containing
           Robot files with actual Test Cases.
        """

        configured_dir = self.test_dir

        if configured_dir and str(configured_dir).lower() != "auto":

            configured_path = Path(configured_dir)

            if not configured_path.is_absolute():
                configured_path = repo_path / configured_path

            configured_path = configured_path.resolve()

            # Prevent scanning outside the repository.
            try:
                configured_path.relative_to(repo_path)
            except ValueError:
                raise ValueError(
                    f"Robot test_dir 不能位于仓库目录之外: "
                    f"{configured_path}"
                )

            if not configured_path.is_dir():
                raise ValueError(
                    f"配置的 Robot 测试目录不存在: {configured_path}"
                )

            logger.info(
                "[Robot Parser] Using configured test directory: %s",
                configured_path,
            )

            return configured_path

        # Auto detection:
        # Find .robot files that contain actual Test Cases.
        test_files: List[Path] = []

        for file_path in sorted(repo_path.rglob("*.robot")):

            if self._is_excluded(file_path, repo_path):
                continue

            try:
                if self._has_test_cases(file_path):
                    test_files.append(file_path.resolve())

            except Exception as exc:
                logger.warning(
                    "[Robot Parser] Cannot inspect Robot file %s: %s",
                    file_path,
                    exc,
                )

        if not test_files:
            logger.warning(
                "[Robot Parser] No Robot test case files found in %s",
                repo_path,
            )
            return repo_path

        # Determine the common parent directory of all test files.
        # This avoids hardcoding Testsuites / tests / other names.
        common_parent = Path(
            __import__("os").path.commonpath(
                [str(file_path.parent) for file_path in test_files]
            )
        ).resolve()

        logger.info(
            "[Robot Parser] Automatically detected test root: %s "
            "(%s test files)",
            common_parent,
            len(test_files),
        )

        return common_parent

    def _is_excluded(
        self,
        file_path: Path,
        test_root: Path
    ) -> bool:
        """Check whether a file belongs to an excluded directory."""

        try:
            relative_parts = file_path.resolve().relative_to(
                test_root.resolve()
            ).parts[:-1]

        except ValueError:
            relative_parts = file_path.parts

        return any(
            part.lower() in self.EXCLUDED_DIRS
            or part.startswith(".")
            for part in relative_parts
        )

    @staticmethod
    def _has_test_cases(file_path: Path) -> bool:
        """Check whether a Robot file contains actual Test Case nodes."""

        model = get_model(str(file_path))

        for section in getattr(model, "sections", []):

            if section.__class__.__name__ != "TestCaseSection":
                continue

            for node in getattr(section, "body", []):

                if node.__class__.__name__ == "TestCase":
                    return True

        return False

    def parse_file(
        self,
        file_path: Path,
        repo_path: Path,
        test_root: Path,
        repo_name: str,
    ) -> List[Dict[str, Any]]:
        """Parse a Robot file and normalize all its test cases."""

        model = get_model(str(file_path))

        suite_tags = self._get_suite_tags(model)

        cases: List[Dict[str, Any]] = []

        for section in getattr(model, "sections", []):

            if section.__class__.__name__ != "TestCaseSection":
                continue

            for test_node in getattr(section, "body", []):

                if test_node.__class__.__name__ != "TestCase":
                    continue

                robot_test_name = self._test_name(test_node)

                if not robot_test_name:
                    continue

                documentation, own_tags, steps = (
                    self._extract_test_details(test_node)
                )

                tags = list(dict.fromkeys(suite_tags + own_tags))

                relative_path = (
                    file_path.resolve()
                    .relative_to(repo_path)
                    .as_posix()
                )

                # Documentation is the business test case name.
                # Fall back to the Robot test case name when absent.
                case_name = documentation or robot_test_name

                # Keep the original directory hierarchy and use the
                # Robot file name as the final menu level.
                relative_parent = (
                    file_path.resolve()
                    .parent
                    .relative_to(test_root.resolve())
                )

                folder_path = [
                    part
                    for part in relative_parent.parts
                    if part not in ("", ".")
                ]

                folder_path.append(file_path.stem)

                # Reference identifies the exact executable test case.
                case_reference = f"{relative_path}#{robot_test_name}"

                cases.append({
                    "name": case_name,
                    "reference": case_reference,
                    "automated_test_reference": (
                        f"{repo_name}/{relative_path}#{robot_test_name}"
                    ),
                    "description": (
                        documentation
                        or "Auto-synced by TestSynapse"
                    ),
                    "folder_path": folder_path,
                    "steps": steps,
                    "tags": tags,
                })

        return cases

    @staticmethod
    def _test_name(test_node) -> str:
        """Extract the original Robot test case name."""

        header = getattr(test_node, "header", None)

        if header is not None:
            try:
                return (
                    header.get_value(Token.TESTCASE_NAME, "") or ""
                )
            except Exception:
                pass

        return getattr(test_node, "name", "") or ""

    @staticmethod
    def _get_suite_tags(model) -> List[str]:
        """Extract suite-level tags."""

        tags: List[str] = []

        for section in getattr(model, "sections", []):

            if section.__class__.__name__ != "SettingSection":
                continue

            for statement in getattr(section, "body", []):

                statement_type = getattr(statement, "type", "")

                if statement_type in {
                    "FORCE TAGS",
                    "DEFAULT TAGS",
                    "TEST TAGS",
                }:
                    tags.extend(
                        getattr(statement, "values", ()) or ()
                    )

        return list(dict.fromkeys(tags))

    def _extract_test_details(
        self,
        test_node
    ) -> tuple[str, List[str], List[str]]:
        """
        Extract Documentation, Tags and Comment steps.

        Only explicit Comment keywords are treated as business steps.
        Other Robot keyword calls are implementation details and ignored.
        """

        documentation: List[str] = []
        tags: List[str] = []
        steps: List[str] = []

        def visit_body(body: Sequence[Any]):

            for node in body:

                node_type = getattr(node, "type", "")

                if node_type == "DOCUMENTATION":

                    value = getattr(node, "value", None)

                    if value:
                        documentation.append(str(value).strip())

                elif node_type == "TAGS":

                    tags.extend(
                        getattr(node, "values", ()) or ()
                    )

                elif node_type == "KEYWORD":

                    keyword = str(
                        getattr(node, "keyword", "") or ""
                    ).strip()

                    # Only retain Comment keyword calls.
                    if keyword.casefold() == "comment":

                        args = list(
                            getattr(node, "args", ()) or ()
                        )

                        comment = " ".join(
                            str(arg).strip()
                            for arg in args
                            if str(arg).strip()
                        ).strip()

                        if comment:
                            steps.append(comment)

                # Recursively inspect control structures while
                # preserving source order.
                nested_body = getattr(node, "body", None)

                if nested_body:
                    visit_body(nested_body)

        visit_body(getattr(test_node, "body", []) or [])

        return (
            "\n".join(documentation).strip(),
            list(dict.fromkeys(tags)),
            steps,
        )
