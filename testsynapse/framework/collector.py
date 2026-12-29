"""Public artifact-collection facade."""
from testsynapse.framework.detector import Detector
from testsynapse.framework.factory import FrameworkFactory


class FrameworkArtifactCollector:
    def __init__(self, detector=None):
        self.detector = detector or Detector()

    def collect_artifacts(self, execution_data, parsed_result):
        framework = execution_data.get("framework") or self.detector.detect(
            project_path=execution_data.get("repo_dir")
        )
        _, _, collector = FrameworkFactory.get_components(framework)
        return collector.collect_artifacts(execution_data, parsed_result)
