"""Framework extension contracts used by TestSynapse."""
from abc import ABC, abstractmethod
from typing import Any, Dict


class BaseExecutor(ABC):
    """Run framework-specific tests and return raw execution data."""

    @abstractmethod
    def execute(self, context: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError


class BaseParser(ABC):
    """Translate raw framework output into TestSynapse result fields."""

    @abstractmethod
    def parse_result(self, execution_data: Dict[str, Any]) -> Dict[str, Any]:
        raise NotImplementedError


class BaseArtifactCollector(ABC):
    """Collect framework-native files and TestSynapse report artifacts."""

    @abstractmethod
    def collect_artifacts(
        self, execution_data: Dict[str, Any], parsed_result: Dict[str, Any]
    ) -> Dict[str, Any]:
        raise NotImplementedError
