🌐 **Documentation**
- [简体中文](README.zh-CN.md) | [English](README.md)
- [User Guide](docs/user-guide.md)
- [Architecture](docs/architecture.md)
- [Framework Extension Guide](docs/framework-extension-guide.md)
- [FAQ](docs/faq.md)


# TestSynapse 

**Test Plan-Driven Automation Execution Orchestration Platform**

TestSynapse connects test management with automated test execution. It uses a Python-based orchestration agent to retrieve test tasks from Squash TM, synchronize automation code from GitLab, execute automated tests using different supported frameworks in isolated Docker containers, and report execution results back to the test management platform.

> Turn test plans into executable automation workflows.

---


## Why TestSynapse?

Most test management platforms help teams organize and manage test plans.  
Most automation frameworks help engineers write and execute automated tests.

But connecting test planning, automation code, execution infrastructure, and result reporting often requires additional integration work.

In many QA organizations:
* Test plans and business test cases are managed in platforms such as Squash TM.
* Automated tests are maintained in Git repositories.
* Execution environments are configured and maintained separately.
* Test execution results need to be collected and synchronized back to management platforms.

These separate workflows create integration overhead, duplicated maintenance, and inconsistent execution processes.

TestSynapse fills this gap with a dedicated orchestration layer.  
It makes the test management platform the entry point for execution, while keeping business test assets, automation implementation, and execution infrastructure independently managed.

### Why the Name "TestSynapse"?

In neuroscience, a synapse is the connection through which signals are transmitted between neurons.

TestSynapse plays a similar role in a QA ecosystem:
* Translating test management tasks into executable workflows.
* Connecting business test cases with automation implementations.
* Coordinating isolated execution environments.
* Synchronizing execution feedback back to the test management platform.

It acts as the connection between:

```text
Test Management ⇄ Test Automation ⇄ Execution Infrastructure
```

---

## Key Design Principles

### 1. Test Plan-Driven Execution
Test execution starts from test tasks managed in Squash TM.

Testers organize business test cases into execution tasks or plans. The TestSynapse Agent polls the platform, retrieves pending work, and coordinates the corresponding automation execution.

The test management platform remains the place where testers organize and track their testing activities.

### 2. Decoupled Business Test Cases and Automation Code
TestSynapse separates business-facing test assets from their technical implementation.

* **Squash TM**: Manages business test cases, test plans, and execution results.
* **GitLab**: Stores and maintains executable automation code.
* **TestSynapse Agent**: Synchronizes automation code and resolves test references.

The mapping is established through Squash TM's **Automated Reference** field.

An automated reference identifies the Git repository, test file, and test function. For example:
```text
test-demo/tests/Home/test_adduser.py#test_addeuser
```

The Agent uses this reference to locate the corresponding automated test in the synchronized repository.

Business test steps can be extracted from `allure.step()` definitions in automation code and synchronized to Squash TM.

This separation allows implementation details such as element locators and execution logic to evolve without requiring business test cases to be rewritten, as long as the business steps and their mappings remain consistent.

### 3. Isolated Execution with Configurable Dynamic Concurrency
The Agent determines the number of Docker Runner containers based on the number of test cases and the configured concurrency tiers.

The configured maximum container count acts as a hard upper limit. The tier strategy determines the intended container count for different test suite sizes.

Each execution uses disposable containers:
```bash
docker run --rm
```

Containers are removed after execution, helping keep the host environment clean and execution environments consistent.

---

## Key Features

### Test Management Integration
* Retrieve execution tasks from Squash TM.
* Resolve automation references from the Automated Reference field.
* Synchronize business test steps extracted from `allure.step()`.
* Report execution results back to Squash TM.

### Git-Based Automation Synchronization
* Synchronize automation code from GitLab repositories.
* Reuse local Git workspaces.
* Support incremental repository updates.
* Keep automation implementation under version control.

### Docker-Based Dynamic Parallel Execution
* Execute automated tests using supported frameworks in isolated Docker containers.
* Allocate containers based on configurable test-count tiers.
* Enforce a maximum concurrent container limit.
* Clean up disposable containers after execution.

### Flexible Result Reporting
TestSynapse provides two report formats for execution feedback:
* **TXT execution output**: A text-based report similar to standard Pytest terminal output.
* **HTML test report**: A generated HTML report containing structured test execution details.

These formats provide a practical reporting path without depending on Squash TM fields that require a commercial license for uploading certain result data.

The Agent submits execution feedback to Squash TM using the supported reporting interfaces.

### Service-Ready Deployment
The installation script supports:
* Docker environment verification and installation.
* Runner image retrieval, with local Dockerfile build fallback when needed.
* `systemd` service registration.
* Service startup and management.
* Uninstallation through the installation script.

Suitable for dedicated QA servers and self-hosted Linux infrastructure.

---

## Multi-Framework Support

TestSynapse is designed with an extensible multi-framework architecture. It does not replace existing automation testing frameworks. Instead, it provides a unified orchestration layer that integrates different frameworks into a centralized test plan execution workflow.

### Currently Supported Frameworks

| Framework | Status | Description |
|---|---|---|
| Pytest | Supported | Supports Python-based automated testing, including Selenium, Playwright, and other testing libraries integrated with Pytest. |
| Robot Framework | Supported | Supports keyword-driven automation testing and Robot Framework libraries. |

### Extensible Architecture

Different automation frameworks have different test case structures, execution commands, and reporting formats.

TestSynapse isolates these differences through framework-specific adapters:

- **Detector** — Identifies the automation framework used by a test project.
- **Source Parser** — Discovers automated test cases from the project source code and extracts relevant metadata.
- **Executor** — Executes selected test cases using the corresponding framework.
- **Result Parser** — Parses framework-specific execution results and converts them into the unified TestSynapse result structure.

The framework-specific components are independent of the central orchestration workflow.

This means developers can integrate additional automation frameworks without redesigning the core orchestration mechanism.

### Planned Extension Possibilities

The architecture can be extended to support other automation ecosystems, depending on actual project requirements:

- Behave
- JUnit
- TestNG
- Other custom automation frameworks

These are potential extension directions, not currently implemented integrations.

**The goal is not to support every automation framework out of the box, but to provide a consistent way to integrate different frameworks into one test orchestration platform.**

---

## Architecture

TestSynapse consists of several cooperating components:
* **Squash TM**: Test management and execution task entry point.
* **GitLab**: Automation code repository.
* **TestSynapse Agent**: Task polling, reference resolution, code synchronization, execution orchestration, and result reporting.
* **Docker Runner**: Isolated execution environment.
* **Playwright**: Framework Adapters: Framework-specific test discovery, execution, and result parsing.

* Overall Architecture
* Business Workflow
* Execution Sequence
* Docker Dynamic Scheduling

> For more architectural details, see Architecture Documentation.

---

## Execution Workflow

A typical execution workflow looks like this:

1. Testers create or organize test execution tasks in Squash TM.
2. The Agent polls Squash TM for pending execution tasks.
3. The Agent reads the Automated Reference field to resolve the corresponding repository, test file, and test function.
4. Automation code is synchronized from GitLab.
5. The Agent determines the container count based on the configured concurrency tiers and maximum limit.
6. Selected automated tests are executed using the corresponding framework in isolated Docker containers.
7. The Agent collects execution results and generates TXT and HTML reports.
8. Execution feedback is asynchronously synchronized back to Squash TM.

This makes test execution a managed workflow rather than a collection of manually triggered scripts.

---

## Docker Dynamic Concurrency Strategy

TestSynapse supports a configurable, test-count-based container allocation strategy.

Example configuration:
```yaml
runner:
  workspace_base: "workspaces"
  reports_base: "reports"
  docker_image: "longgerlee/testsynapse-runner:latest"
  framework: null                 # 可选：pytest / robot；留空时自动检测当前项目
  framework_options:
    pytest:
      test_dir: "tests"
    robot:
      test_dir: "auto" # 或者指定 test_dir: "Testsuites"
  max_concurrent_containers: 4

  concurrency_tiers:
    - max_cases: 30
      containers: 1
    - max_cases: 60
      containers: 2
    - max_cases: 90
      containers: 3
```

In this example:

| Test Case Count | Configured Container Count |
| :--- | :--- |
| 1–30 | 1 |
| 31–60 | 2 |
| 61–90 | 3 |
| Above 90 | Up to the configured maximum of 4 |

`max_concurrent_containers` is the hard upper limit. The tier configuration determines the intended container count for each test suite size.

> These values are configurable examples, not universal optimal settings. Actual performance depends on test characteristics and available infrastructure resources.

---

## Benchmark Highlights

TestSynapse was evaluated using 135 real-world Playwright Web UI test cases.

**Test environment:**
* Ubuntu 22.04 LTS
* 8 vCPU
* 32 GB RAM
* Chromium Headless
* 135 Playwright UI test cases

| Docker Containers | Total Duration | Speedup | Avg. CPU | Avg. Memory |
| :--- | :--- | :--- | :--- | :--- |
| 1 | 136m 10s | 1.00× | 9.69% | 3.12% |
| 2 | 68m 50s | 1.98× | 17.08% | 3.95% |
| 3 | 50m 41s | 2.69× | 22.18% | 4.78% |
| 4 | 36m 01s | 3.78× | 24.72% | 5.63% |

With four concurrent containers, total execution time decreased by approximately **73.6%** compared with a single container.

The observed results show that parallel Docker execution can significantly reduce regression execution time in this test environment.

> During this benchmark, observed test failures were application assertion failures rather than orchestration or scheduling failures. This observation is limited to the benchmark runs and should not be interpreted as a general reliability guarantee.

---

## Project Structure

```text
TestSynapse/
├── main.py
├── config.yaml
├── Dockerfile
├── requirements.txt
├── README.md
├── README.zh-CN.md
├── install.sh
│
├── testsynapse/
│   ├── agents/
│   ├── ai/
│   ├── core/
│   ├── clients/
│   ├── model/
│   ├── services/
│   └── utils/
│
├── framework/
│   ├── pytest/
│   └── robot/
│ 
├── workspaces/
├── logs/
└── docs/
    ├── architecture.md
    ├── faq.md
    ├── user-guide.md
    ├── framework-extension-guide.md
    └── screenshots/
```

---

## Quick Start

### Prerequisites
* Linux host
* Python 3.10+
* Docker Engine
* Git

> Validated on Ubuntu 22.04 LTS.

### 1. Clone the Repository
```bash
git clone https://github.com/Gragonlee/testsynapse.git
cd TestSynapse
```

### 2. Configure TestSynapse
Edit `config.yaml` and configure:
* Squash TM connection
* Git repository settings
* Project and repository mappings
* Docker Runner settings
* Maximum concurrent containers
* Test-count-based concurrency tiers

### 3. Install
```bash
sudo bash install.sh
```

The installer will:
1. Verify the Docker environment and install Docker when required.
2. Retrieve the prebuilt Runner image when available.
3. Fall back to a local Dockerfile build when image retrieval is unavailable.
4. Register the `testsynapse` systemd service.
5. Configure the service for startup.

### 4. Verify the Service
```bash
sudo systemctl status testsynapse
```

Follow service logs:
```bash
sudo tail -f log/agent.log
```

### 5. Uninstall
```bash
sudo bash install.sh --uninstall
```

> For detailed configuration and usage instructions, see User Guide.

---

## Failure Data and AI Roadmap

Reliable failure analysis requires structured execution data.

TestSynapse provides a foundation for collecting and organizing failed execution samples. These samples can support future failure classification and diagnostic capabilities.

Potential failure categories include:

| Category | Examples |
| :--- | :--- |
| Environment | DNS, VPN, infrastructure |
| Network | Timeout, connectivity |
| Browser | Chromium, Playwright |
| Application | Product defects, assertion failures |
| Script | Locator and automation logic issues |
| Test Data | Invalid or inconsistent test data |
| Captcha | Verification and access restrictions |
| Other | Unknown or unclassified failures |

### Long-Term Vision

```text
Execution Data
      ↓
Structured Failure Samples
      ↓
Community-Contributed Datasets
      ↓
Failure Classification Models
      ↓
Intelligent Diagnostics
```

Potential future capabilities:
* Failure classification
* Failure clustering
* Similar issue discovery
* Root cause recommendations
* Failure trend analysis
* AI-assisted diagnostics

> **Important:** AI-powered failure classification and diagnostic capabilities are part of the roadmap, not currently delivered features.

### Privacy and Data Safety

Failure samples are designed with user control in mind:
* Stored locally by default.
* Never uploaded automatically.
* Shared only through an explicit user action.

Before contributing samples to the community, review and sanitize potentially sensitive information, including:
* Internal IP addresses and domains
* URLs and infrastructure details
* Credentials, cookies, and tokens
* Proprietary feature and business names
* Sensitive test data
* Logs, screenshots, and file paths

Users are responsible for reviewing and sanitizing samples before sharing them.

---

## Roadmap

### Near Term
* Event-driven webhook integration
* Git Push triggers
* Merge Request triggers
* Enhanced execution artifact management
* Improved Agent recovery and result submission reliability

### Mid Term
* Duration-aware scheduling
* Smarter queue balancing
* Distributed execution workers
* More flexible execution strategies

### Long Term
* Jira adapter
* ZenTao adapter
* Failure classification models
* AI diagnostic assistant
* Community-driven failure intelligence

> Roadmap items are planned directions and may change as the project evolves.

---

## Contributing

Contributions are welcome!

You can help improve TestSynapse through:
* Feature requests
* Bug reports
* Platform adapter development
* Documentation improvements
* Sanitized failure sample contributions

Please use:
* GitHub Issues
* GitHub Discussions
* Pull Requests

to participate.

---

## License

TestSynapse is distributed under the MIT License.

---

## Philosophy

Test planning should stay with the business.  
Test implementation should stay with engineers.  
Test execution should be deterministic, reproducible, and scalable.

TestSynapse connects them all.

*Built with ❤️ by QA Automation Engineers, for QA Automation Engineers.*
