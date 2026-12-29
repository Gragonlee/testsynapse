
import ast
import os

from testsynapse.utils.config import FRAMEWORK_OPTIONS
from testsynapse.utils.logger import logger


class PytestSourceParser:
    """
    Pytest 源码解析器。

    负责扫描 Pytest 自动化测试代码，
    提取测试函数、Docstring、Allure Steps 等信息。

    不负责测试报告解析，也不负责仓库同步状态管理。
    """

    def __init__(self):
        pytest_options = FRAMEWORK_OPTIONS.get("pytest", {})

        # 支持指定测试目录，例如 tests
        # auto 表示自动识别
        self.test_dir = pytest_options.get("test_dir", "auto")

        # 自动扫描时跳过的目录
        self.excluded_dirs = {
            ".git",
            ".venv",
            "venv",
            "__pycache__",
            "node_modules",
            ".pytest_cache",
            ".mypy_cache",
            ".tox",
            "site-packages",
            "build",
            "dist",
            "reports",
            "results",
            "allure-results",
            "allure-report",
        }

    def scan_test_cases(self, repo_dir: str, repo_name: str) -> list:
        """
        扫描仓库中的 Pytest 测试用例。

        Args:
            repo_dir: 本地仓库目录
            repo_name: GitLab 仓库名称

        Returns:
            统一格式的测试用例列表
        """

        test_root = self._find_test_root(repo_dir)

        if not test_root:
            logger.warning(
                f"[PytestSourceParser] No pytest test directory found in: {repo_dir}"
            )
            return []

        logger.info(
            f"[PytestSourceParser] Scanning pytest test directory: {test_root}"
        )

        discovered_cases = []

        for root, dirs, files in os.walk(test_root):

            # 原地过滤目录，避免进入无关目录
            dirs[:] = sorted([
                d for d in dirs
                if d not in self.excluded_dirs and not d.startswith(".")
            ])

            for file in sorted(files):

                if not (
                    file.endswith(".py")
                    and (
                        file.startswith("test_")
                        or file.endswith("_test.py")
                    )
                ):
                    continue

                file_path_abs = os.path.join(root, file)

                # 计算相对于测试根目录的路径
                rel_path = os.path.relpath(file_path_abs, test_root)

                dir_path_rel = os.path.dirname(rel_path)

                folder_path_parts = [
                    p for p in dir_path_rel.split(os.sep) if p
                ]

                try:
                    with open(
                        file_path_abs,
                        "r",
                        encoding="utf-8"
                    ) as f:
                        file_content = f.read()

                    tree = ast.parse(
                        file_content,
                        filename=file_path_abs
                    )

                    for node in ast.walk(tree):

                        if not (
                            isinstance(node, ast.FunctionDef)
                            and node.name.startswith("test_")
                        ):
                            continue

                        docstring = ast.get_docstring(node)

                        case_name = (
                            docstring.strip().split("\n")[0]
                            if docstring
                            else node.name
                        )

                        full_rel_path = os.path.relpath(
                            file_path_abs,
                            repo_dir
                        )

                        automated_ref = (
                            f"{repo_name}/{full_rel_path}#{node.name}"
                        )

                        # 提取 Allure Step
                        allure_steps = []

                        for sub_node in ast.walk(node):

                            if not isinstance(sub_node, ast.With):
                                continue

                            for item in sub_node.items:

                                context_expr = item.context_expr

                                if not (
                                    isinstance(context_expr, ast.Call)
                                    and isinstance(
                                        context_expr.func,
                                        ast.Attribute
                                    )
                                    and context_expr.func.attr == "step"
                                    and context_expr.args
                                ):
                                    continue

                                arg = context_expr.args[0]

                                if (
                                    isinstance(arg, ast.Constant)
                                    and isinstance(arg.value, str)
                                ):
                                    allure_steps.append(arg.value)

                                # 兼容旧版本 Python AST
                                elif isinstance(arg, ast.Str):
                                    allure_steps.append(arg.s)

                        discovered_cases.append({
                            "name": case_name,
                            "reference": node.name.upper(),
                            "automated_test_reference": automated_ref,
                            "description": (
                                docstring
                                or "Auto-synced by TestSynapse"
                            ),
                            "folder_path": folder_path_parts,
                            "steps": allure_steps
                        })

                except Exception as e:
                    logger.error(
                        f"[PytestSourceParser] Failed to parse file "
                        f"{file_path_abs}: {e}"
                    )

        logger.info(
            f"[PytestSourceParser] Static scan completed. "
            f"Discovered {len(discovered_cases)} test cases."
        )

        return discovered_cases

    def _find_test_root(self, repo_dir: str):
        """
        根据配置定位测试用例目录。

        test_dir:
            auto  -> 自动识别
            tests -> 使用仓库下的 tests 目录
            other -> 使用指定的相对路径
        """

        if not os.path.isdir(repo_dir):
            logger.warning(
                f"[PytestSourceParser] Repository directory not found: {repo_dir}"
            )
            return None

        # 1. 显式指定测试目录
        if self.test_dir and self.test_dir.lower() != "auto":

            test_root = os.path.abspath(
                os.path.join(repo_dir, self.test_dir)
            )

            # 防止配置路径越过仓库目录
            try:
                if os.path.commonpath([
                    os.path.abspath(repo_dir),
                    test_root
                ]) != os.path.abspath(repo_dir):
                    logger.error(
                        f"[PytestSourceParser] Invalid test directory: "
                        f"{self.test_dir}"
                    )
                    return None
            except ValueError:
                return None

            if os.path.isdir(test_root):
                return test_root

            logger.warning(
                f"[PytestSourceParser] Configured test directory "
                f"does not exist: {test_root}"
            )
            return None

        # 2. 自动识别测试目录
        candidate_dirs = []

        for root, dirs, files in os.walk(repo_dir):

            dirs[:] = [
                d for d in dirs
                if d not in self.excluded_dirs and not d.startswith(".")
            ]

            has_test_file = any(
                f.endswith(".py")
                and (
                    f.startswith("test_")
                    or f.endswith("_test.py")
                )
                for f in files
            )

            if has_test_file:
                candidate_dirs.append(root)

        if not candidate_dirs:
            return None

        # 优先寻找常见的测试根目录
        preferred_names = {
            "tests",
            "test",
            "testing",
        }

        for candidate in sorted(
            candidate_dirs,
            key=lambda p: (p.count(os.sep), len(p))
        ):
            current = candidate

            while current != repo_dir:
                if os.path.basename(current).lower() in preferred_names:
                    return current

                parent = os.path.dirname(current)

                if parent == current:
                    break

                current = parent

        # 没有常见目录名称时，取所有测试文件所在目录的公共祖先
        try:
            common_root = os.path.commonpath(candidate_dirs)
        except ValueError:
            return None

        return common_root