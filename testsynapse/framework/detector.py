"""Automatic detection of the test framework used by a project."""
import ast
import os
import re
from pathlib import Path
from typing import Callable, Dict, Optional, Set, Union

from testsynapse.utils.config import FRAMEWORK
from testsynapse.utils.logger import logger


class FrameworkDetectionError(Exception):
    """Raised when a framework cannot be identified unambiguously."""


class Detector:
    EXCLUDE_DIRS = {
        ".git", ".venv", "venv", "__pycache__", "node_modules",
        ".pytest_cache", "allure-results", "allure-report", "results",
        "reports", "dist", "build",
    }

    def __init__(self):
        self._detectors: Dict[str, Callable[[Path], bool]] = {}
        self.register("pytest", self._is_pytest)
        self.register("robot", self._is_robot)

    def register(self, framework: str, detector: Callable[[Path], bool]):
        name = framework.strip().lower()
        if not name:
            raise ValueError("framework 不能为空")
        self._detectors[name] = detector
        logger.debug("注册框架检测器: %s", name)

    def detect(
        self,
        project_path: Optional[Union[str, Path]] = None,
        framework: Optional[str] = None,
    ) -> str:
        # Per-call explicit choice takes precedence; global config is optional.
        selected = framework if framework is not None else FRAMEWORK
        if selected is not None and str(selected).strip():
            selected = str(selected).strip().lower()
            if selected not in self._detectors:
                raise FrameworkDetectionError(f"不支持的自动化测试框架: {selected}")
            logger.info("根据配置识别到测试框架: %s", selected)
            return selected
        if not project_path:
            raise FrameworkDetectionError("未配置 framework，且未提供 project_path")
        return self._detect_from_directory(project_path)

    def _detect_from_directory(self, project_path: Union[str, Path]) -> str:
        path = Path(project_path)
        if not path.exists():
            raise FrameworkDetectionError(f"测试路径不存在: {path}")
        if not (path.is_dir() or path.is_file()):
            raise FrameworkDetectionError(f"不支持的测试路径: {path}")

        detected: Set[str] = set()
        walk_items = os.walk(path) if path.is_dir() else [(str(path.parent), [], [path.name])]
        for root, dirs, files in walk_items:
            dirs[:] = [d for d in dirs if d not in self.EXCLUDE_DIRS and not d.startswith(".")]
            for filename in files:
                file_path = Path(root) / filename
                for name, detector in self._detectors.items():
                    try:
                        if detector(file_path):
                            detected.add(name)
                            logger.debug("检测到框架 %s: %s", name, file_path)
                    except (OSError, UnicodeError, SyntaxError) as exc:
                        logger.warning("文件解析失败 %s: %s", file_path, exc)
                if len(detected) > 1:
                    raise FrameworkDetectionError(
                        "检测到多个自动化测试框架: " + ", ".join(sorted(detected))
                        + "。请在配置文件中明确指定 framework。"
                    )
        if not detected:
            raise FrameworkDetectionError(f"未能识别自动化测试框架: {project_path}")
        result = detected.pop()
        logger.info("自动识别测试框架成功: %s", result)
        return result

    @staticmethod
    def _is_pytest(file_path: Path) -> bool:
        if file_path.suffix.lower() != ".py":
            return False
        filename = file_path.name
        if not (filename.startswith("test_") or filename.endswith("_test.py")):
            return False
        tree = ast.parse(file_path.read_text(encoding="utf-8-sig"))
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                return True
            if isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
                if any(
                    isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and item.name.startswith("test_") for item in node.body
                ):
                    return True
        return False

    @staticmethod
    def _is_robot(file_path: Path) -> bool:
        if file_path.suffix.lower() != ".robot":
            return False
        content = file_path.read_text(encoding="utf-8-sig")
        in_test_section = False
        for line in content.splitlines():
            stripped = line.strip()
            section = re.match(r"^\*{3}\s*(.*?)\s*\*{3}$", stripped)
            if section:
                section_name = re.sub(r"\s+", "", section.group(1)).lower()
                in_test_section = section_name in {"testcases", "tasks"}
                continue
            if not in_test_section or not stripped or stripped.startswith("#"):
                continue
            # Test names are unindented; keyword steps are indented.
            if line == line.lstrip() and not stripped.startswith("..."):
                return True
        return False
