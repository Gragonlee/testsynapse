"""Factory for framework-specific execution, parsing and artifact collection."""
from testsynapse.framework.pytest.executor import PytestExecutor
from testsynapse.framework.pytest.parser import PytestParser
from testsynapse.framework.pytest.collector import PytestArtifactCollector
from testsynapse.framework.robot.executor import RobotExecutor
from testsynapse.framework.robot.parser import RobotParser
from testsynapse.framework.robot.collector import RobotArtifactCollector


class FrameworkFactory:
    _EXECUTORS = {"pytest": PytestExecutor, "robot": RobotExecutor}
    _PARSERS = {"pytest": PytestParser, "robot": RobotParser}
    _COLLECTORS = {"pytest": PytestArtifactCollector, "robot": RobotArtifactCollector}

    @classmethod
    def register(cls, framework, executor, parser, collector):
        name = framework.strip().lower()
        if not name:
            raise ValueError("framework 不能为空")
        cls._EXECUTORS[name] = executor
        cls._PARSERS[name] = parser
        cls._COLLECTORS[name] = collector

    @classmethod
    def get_components(cls, framework):
        try:
            return (
                cls._EXECUTORS[framework](),
                cls._PARSERS[framework](),
                cls._COLLECTORS[framework](),
            )
        except KeyError:
            raise ValueError(f"框架 {framework} 尚未实现 Executor/Parser/ArtifactCollector")
