from abc import ABC, abstractmethod


class BaseSCMAgent(ABC):
    """Abstract Base Class for the Source Code Management (SCM) Agent"""

    @abstractmethod
    def sync_repository(self) -> dict:
        """Synchronize or pull the repository and return a dictionary containing the repository directory (repo_dir),
        branch (branch), and commit hash (commit)"""
        pass

    @abstractmethod
    def scan_test_cases(self, repo_dir: str, repo_name: str) -> list:
        """Scan the repository for test cases and their Chinese descriptions using AST-based static analysis."""
        pass


class BaseTMSAgent(ABC):
    """Abstract base class for the Test Management System (TMS) Agent."""

    @abstractmethod
    def fetch_test_cases(self) -> list:
        """Retrieve the list of all test cases associated with automated test references from the platform."""
        pass

    @abstractmethod
    def create_test_case(self, test_case_data: dict) -> bool:
        """Automatically register or create new test cases on the platform."""
        pass

    @abstractmethod
    def report_results(self, execution_results: list, suite_report_file: str, suite_status: str) -> dict:
        """Report execution results, status, and test report paths back to the platform."""
        pass