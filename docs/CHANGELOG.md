🌐 **Documentation**
- [简体中文](README.zh-CN.md) | [English](README.md)
- [User Guide](docs/user-guide.md)
- [Architecture](docs/architecture.md)
- [Framework Extension Guide](docs/framework-extension-guide.md)
- [CHANGELOG](docs/CHANGELOG.md)
- [FAQ](docs/faq.md)

# Changelog

All notable changes to this project will be documented in this file.

This project follows [Semantic Versioning](https://semver.org/).

## [1.1.0] - 2026-12-29

### Added

- Added a pluggable test framework architecture to support multiple automation testing frameworks.
- Added framework detection and factory mechanisms for framework-specific components.
- Added Robot Framework integration, including source parsing, test execution, and result parsing.
- Added a framework extension mechanism to simplify the integration of additional testing frameworks.

### Changed

- Refactored the original Pytest implementation into the new framework adapter architecture.
- Separated framework-specific source parsing, execution, and result parsing from the core orchestration workflow.
- Improved the extensibility of the execution architecture while keeping the central orchestration workflow framework-independent.

### Compatibility

- Existing Pytest-based projects remain compatible with the new architecture.
- Preserved the existing execution interface and unified result structure.
- No changes are required to the existing Squash TM test management workflow.

## [1.0.0] - YYYY-MM-DD

### Added

- Initial stable release of TestSynapse.
- Introduced test-plan-driven automated test orchestration based on Squash TM, GitLab, and Docker.
- Added automated synchronization of test automation assets from GitLab.
- Added automated test task polling and execution scheduling through TestSynapse Agent.
- Added containerized and parallel execution of automated test cases.
- Added automated synchronization of execution results back to Squash TM.