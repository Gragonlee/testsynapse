"""Public parser facade; framework-specific parsers are selected by factory."""
from testsynapse.framework.detector import Detector
from testsynapse.framework.factory import FrameworkFactory


class FrameworkParser:
    def __init__(self, detector=None):
        self.detector = detector or Detector()

    def parse_result(self, execution_data):
        framework = execution_data.get("framework") or self.detector.detect(
            project_path=execution_data.get("repo_dir")
        )
        _, parser, _ = FrameworkFactory.get_components(framework)
        return parser.parse_result(execution_data)
