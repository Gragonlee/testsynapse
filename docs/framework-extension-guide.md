🌐 **Documentation**
- [简体中文](README.zh-CN.md) | [English](README.md)
- [User Guide](docs/user-guide.md)
- [Architecture](docs/architecture.md)
- [Framework Extension Guide](docs/framework-extension-guide.md)
- [CHANGELOG](docs/CHANGELOG.md)
- [FAQ](docs/faq.md)

# Framework Extension Guide

This guide explains how to integrate a new automation testing framework into TestSynapse.

TestSynapse uses a modular framework architecture. Each automation framework has its own implementation for test discovery, execution, and result parsing, while the central orchestration workflow remains unchanged.

The purpose of this design is to allow developers to integrate their preferred automation testing frameworks without modifying the core orchestration mechanism.

## 1. Architecture Overview

The framework integration layer consists of four main responsibilities:

| Component | Responsibility |
|---|---|
| Detector | Identifies the automation framework used by a test project. |
| Source Parser | Discovers test cases and extracts test case metadata from source files. |
| Executor | Executes selected test cases using the corresponding framework. |
| Result Parser | Parses execution reports and converts results into the unified result structure. |

The general workflow is:

```text
              TestSynapse Agent
                      |
                  Detector
                      |
              Framework Adapter
                      |
          +-----------+-----------+
          |           |           |
      Source       Executor     Result
      Parser                    Parser
          |           |           |
          +-----------+-----------+
                      |
             Unified Test Results
                      |
                   Squash TM
```

Each framework implements its own adapter components, while the orchestration layer handles test scheduling, concurrency, execution lifecycle, and result synchronization.

## 2. Existing Framework Implementations

The following implementations can be used as references when developing a new framework adapter.

### Pytest

Directory:

```text
framework/
└── pytest/
    ├── source_parser.py
    ├── executor.py
    └── parser.py
```

Pytest is the reference implementation for Python-based automated testing.

It can also execute tests built with libraries such as Selenium and Playwright, provided those tests follow the Pytest execution model.

### Robot Framework

Directory:

```text
framework/
└── robot/
    ├── source_parser.py
    ├── executor.py
    └── parser.py
```

Robot Framework demonstrates how a framework with a different test structure, execution command, and report format can be integrated into TestSynapse.

## 3. Implementing a New Framework

When integrating a new framework, implement the corresponding components following the existing project interfaces.

### Step 1: Implement Framework Detection

Add detection logic so TestSynapse can identify the framework used by the repository.

Detection should rely on framework-specific project files or other reliable indicators.

For example:

| Framework | Possible Detection Indicators |
|---|---|
| Pytest | `pytest.ini`, `pyproject.toml`, `conftest.py`, test source files |
| Robot Framework | `.robot` files |
| Behave | `features/` directory and `.feature` files |
| JUnit / TestNG | Maven or Gradle configuration and Java test annotations |

Avoid relying on a single indicator when it could produce false positives.

### Step 2: Implement the Source Parser

The source parser is responsible for discovering automated test cases.

It should extract the metadata required by TestSynapse, such as:

- Test case name
- Test case description
- Test case reference
- Automated test reference
- Test case steps, when available
- Folder hierarchy

The parser should return test case data using the same structure expected by the existing TestSynapse synchronization workflow.

Keep framework-specific source parsing logic inside the corresponding framework directory.

### Step 3: Implement the Executor

The executor is responsible for running the selected test case.

It should:

1. Receive the test case and repository execution information.
2. Construct the appropriate framework command.
3. Execute the test inside the Runner Docker container.
4. Collect the execution output and exit code.
5. Return the execution result using the existing TestSynapse result contract.

The executor must preserve the result structure consumed by the central orchestration and result synchronization components.

Framework-specific execution logic should not be added to the central Orchestrator.

### Step 4: Implement the Result Parser

Different frameworks generate different report formats.

For example:

| Framework | Typical Report Format |
|---|---|
| Pytest | JUnit XML |
| Robot Framework | `output.xml` |
| Behave | JSON / JUnit XML |
| JUnit | JUnit XML |
| TestNG | TestNG XML |

The result parser should extract relevant information, including:

- Execution status
- Execution duration
- Failure details
- Error messages
- Report locations

Convert the parsed information into the unified TestSynapse result structure.

This ensures that Squash TM does not need to understand the internal report format of each automation framework.

## 4. Runner Environment and Dependencies

A framework adapter may require additional dependencies in the Runner Docker image.

For example:

- Pytest requires the corresponding Python testing dependencies.
- Robot Framework requires Robot Framework and any third-party libraries used by the test project.
- Java-based frameworks require a suitable JDK and their corresponding build tools.

Framework-specific dependencies should be included in the Runner environment rather than unnecessarily installed in the TestSynapse Agent environment.

For projects with different dependency requirements, developers should prepare an appropriate Runner image.

TestSynapse also provides a dependency scanning utility to help identify Robot Framework Library declarations in existing projects.

## 5. Integration Principles

When adding a new framework, follow these principles:

1. **Keep framework logic isolated.** Avoid introducing framework-specific logic into the central Orchestrator.
2. **Preserve the unified result contract.** All framework executors should return compatible execution results.
3. **Keep test discovery independent.** The source parser should handle framework-specific source structures without changing the existing test synchronization workflow.
4. **Reuse the existing execution infrastructure.** Use the established Docker execution and result synchronization mechanisms whenever possible.
5. **Avoid unnecessary duplication.** For example, Selenium and Playwright tests that use Pytest do not require separate framework executors.

## 6. Contribution

Developers are welcome to contribute additional framework adapters.

When submitting a new framework integration, please include:

- Framework detection implementation
- Source parser
- Executor
- Result parser
- Required Runner dependencies
- Basic usage documentation
- Execution and result parsing validation

The objective is to make TestSynapse adaptable to different automation testing ecosystems while keeping the central orchestration architecture stable.

**One orchestration platform, multiple automation frameworks.**