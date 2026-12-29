🌐 **Documentation**
- [简体中文](README.zh-CN.md) | [English](README.md)
- [User Guide](docs/user-guide.md)
- [Architecture](docs/architecture.md)
- [Framework Extension Guide](docs/framework-extension-guide.md)
- [CHANGELOG](docs/CHANGELOG.md)
- [FAQ](docs/faq.md)


# TestSynapse Architecture

**Test Plan-Driven Automated Test Execution Orchestration Platform**

TestSynapse 是一个测试计划驱动型自动化测试执行编排平台。

它通过整合 Squash TM、GitLab、Python Agent、Docker 与多种自动化测试框架，建立从业务测试资产管理、自动化代码同步、测试任务调度，到容器化并行执行和结果反馈的完整链路。

TestSynapse 采用可扩展的多框架适配架构，目前支持 Pytest 和 Robot Framework。通过框架检测、测试资产解析、执行器及结果解析器等组件，将不同自动化测试框架接入统一的测试执行编排流程。

TestSynapse 不替代现有测试管理平台或自动化测试框架，而是在两者之间构建独立的自动化执行编排基础设施。

本文档介绍 TestSynapse 的架构目标、系统定位、核心组件、业务流程、执行机制、Docker 动态资源调度、数据管理策略及当前架构边界。

---

## 1. Architecture Overview

### 1.1 Design Background
在传统自动化测试体系中，测试管理平台、自动化代码仓库和实际执行环境通常相对独立。

各组件分别承担不同职责：
* **测试管理平台**：负责业务测试用例、测试计划、测试任务和执行结果管理。
* **Git 仓库**：负责自动化测试代码的存储、版本管理与维护。
* **自动化测试框架**：负责具体测试逻辑、测试断言和用例执行。
* **执行环境**：负责提供测试运行所需的依赖、浏览器和计算资源。

这些组件虽然能够独立完成各自的工作，但当它们之间缺少统一的执行组织机制时，测试人员往往需要手动完成：
1. 从测试管理平台选择业务测试用例。
2. 查找和关联对应的自动化测试代码。
3. 准备自动化代码及运行环境。
4. 组织测试任务并触发执行。
5. 收集执行结果并更新测试管理平台。

随着自动化测试规模增长，这种依赖人工操作的执行模式会逐渐暴露出以下问题：
* 业务测试用例与自动化执行资产分散管理。
* 测试计划无法直接驱动自动化测试执行。
* 自动化执行依赖人工准备代码和执行环境。
* 多场景测试任务缺乏统一的执行编排机制。
* 执行资源利用率和整体回归效率受到限制。
* 执行结果缺少统一的管理与反馈链路。

TestSynapse 的设计目标，是在现有测试管理平台和自动化测试框架之间增加一层独立的执行编排基础设施。

由测试管理平台提供测试任务入口，Agent 负责自动化资产同步与任务调度，Docker 提供隔离的执行环境，最终将执行结果反馈至测试管理平台。

### 1.2 Architecture Goals
TestSynapse 围绕以下目标进行设计：

| Design Goal | Description |
| :--- | :--- |
| Test Plan Driven | 以测试管理平台中的测试任务作为统一执行入口 |
| Asset Decoupling | 分离业务测试资产与自动化执行资产 |
| Execution Orchestration | 通过 Agent 统一管理任务获取、解析与执行调度 |
| Containerized Execution | 使用 Docker 提供相对独立的执行环境 |
| Parallel Execution | 根据任务规模分配执行资源，提高整体执行效率 |
| Result Integration | 将自动化执行结果反馈至测试管理平台 |
| Extensibility | 为多项目调度、异常恢复和 AI 失败分析预留演进空间 |

### 1.3 Core Design Principles
TestSynapse 遵循四个核心设计原则。

#### 1. Management and Execution Decoupling
测试管理与自动化执行解耦。

Squash TM 负责业务测试资产及测试任务管理，GitLab 负责自动化代码管理，TestSynapse 负责连接两者并组织实际执行。

测试管理平台不需要承担自动化代码的运行职责，自动化代码仓库也不需要承担业务测试任务的管理职责。

#### 2. Business Assets and Automation Implementation Decoupling
业务测试资产与自动化实现解耦。

TestSynapse 通过 Squash TM 的 **Automated Reference** 字段建立业务测试用例与自动化执行入口之间的映射关系。

同时，Agent 提取自动化代码中 `allure.step()` 定义的业务步骤，并同步到 Squash TM。

业务测试用例关注测试场景和业务步骤，自动化代码关注具体执行实现。

在业务步骤及映射关系保持一致的前提下，底层元素定位、执行逻辑等实现细节可以独立演进。

#### 3. Orchestration and Execution Decoupling
任务编排与实际执行解耦。

Agent 负责任务获取、解析、资源分配和执行生命周期管理。

Docker Runner 负责提供执行环境并运行自动化测试。

Agent 不直接承担浏览器测试的实际执行工作，而是通过 Docker 组织和管理执行过程。

#### 4. Persistent Workspace and Ephemeral Execution
持久化代码工作区与瞬态执行环境分离。

Agent 复用本地 Workspace，并在执行前进行代码同步。

Docker Runner 使用瞬态容器执行测试，任务结束后自动清理容器。

这种设计既减少了重复代码准备开销，也降低了不同执行任务之间的环境残留影响。

---

## 2. System Positioning

### 2.1 Position in the Automated Testing Architecture
TestSynapse 定位于自动化测试执行基础设施领域，重点解决测试管理、自动化实现和执行资源之间的连接与编排问题。

从整体职责来看，自动化测试体系可以划分为六个层次：

| Architecture Layer | Core Responsibility | Typical Components |
| :--- | :--- |:------------------|
| Quality Operations | 质量度量与持续改进 | 质量分析、统计与运营        |
| Result Feedback | 执行状态、日志、报告与结果管理 | Squash TM         |
| Execution Infrastructure | 执行环境、资源隔离与并发能力 | Docker            |
| Execution Orchestration | 任务监听、计划解析、执行调度 | TestSynapse Agent |
| Automation Capability | 自动化框架、测试逻辑及断言 |Pytest、Robot Framework                   |
| Test Management | 业务用例、测试计划与测试任务 | Squash TM         |

TestSynapse 重点连接测试管理层、自动化能力层、执行编排层、执行基础设施层与结果反馈层。

其中：
* 测试管理层由 Squash TM 提供。
* 自动化能力由现有测试框架提供。
* 执行编排由 TestSynapse Agent 负责。
* 执行基础设施由 Docker Runner 提供。
* 结果反馈通过 Agent 与 Squash TM 之间的集成完成。

TestSynapse 不替代现有自动化测试框架，也不要求团队重新建设已有的自动化测试资产。不同框架通过独立的适配组件接入统一的执行编排流程。

### 2.2 Technology Stack

| Component | Technology | Responsibility |
| :--- | :--- | :--- |
| Test Management | Squash TM | 业务用例、测试计划、测试任务及结果管理 |
| Automation Repository | GitLab | 自动化测试代码存储与版本维护 |
| Orchestration | Python Agent | 资产同步、任务轮询、解析、调度及结果汇总 |
| Code Workspace | Local Git Workspace | 本地代码复用与增量同步 |
| Execution Runtime | Docker | 容器化执行环境与资源隔离 |
| Automation Framework | Pytest / Robot Framework | 自动化测试用例组织与执行 |
| Framework Adapter | Detector / Source Parser / Executor / Result Parser | 框架识别、测试资产解析、用例执行及结果解析 |
| Test Step Description | Allure Steps | 自动化测试业务步骤描述 |
| Result Reporting | TXT / HTML | 执行输出与结构化测试报告 |

---

## 3. Overall Architecture

### 3.1 Architecture Overview Diagram

![TestSynapse 总体架构图](./screenshots/TestSynapse%20总体架构图.png)


整体架构由以下部分组成：
* **GitLab**：自动化测试资产管理。
* **Squash TM**：业务测试用例、测试计划及测试任务管理。
* **TestSynapse Agent**：自动化资产同步与执行编排中心。
* **Workspace**：本地自动化代码工作区。
* **Docker Runner**：容器化测试执行单元。
* **Framework Adapters**：负责不同自动化测试框架的识别、测试资产解析、执行及结果解析。
* **Pytest / Robot Framework**：当前支持的自动化测试框架。

### 3.2 Architecture Layers

#### Test Management Layer
由 Squash TM 承担，负责：
* 业务测试用例管理。
* 测试计划和测试任务管理。
* 业务测试步骤展示。
* 自动化执行结果查看。

#### Automation Asset Layer
由 GitLab 承担，负责：
* 自动化测试代码存储。
* 测试文件与测试函数维护。
* 代码版本管理。
* 为 Agent 提供自动化资产同步来源。

#### Orchestration Layer
由 TestSynapse Agent 承担，负责：
* 项目与自动化资产同步。
* 业务测试步骤提取与同步。
* 自动化执行引用解析。
* 测试任务轮询与解析。
* Workspace 管理。
* 执行资源分配。
* Docker Runner 生命周期管理。
* 执行结果收集与反馈。

#### Execution Layer
由 Docker Runner 与 Framework Adapter 共同承担，负责：

* 创建隔离的执行容器。
* 准备对应自动化测试框架的运行环境。
* 根据框架类型调用对应的 Executor。
* 执行选定的自动化测试用例。
* 生成框架原生测试报告及执行输出。
* 结束后清理瞬态容器。

目前支持 Pytest 和 Robot Framework 两种执行方式。

#### Result Feedback Layer
由 Agent 与 Squash TM 共同完成，负责：
* 汇总执行结果。
* 生成 TXT 执行输出。
* 生成 HTML 测试报告。
* 将执行反馈提交至 Squash TM。

### 3.3 Main Data Flows
系统主要包含两条相互关联的业务链路。

#### A. Automation Asset Synchronization

```text
GitLab
   |
   v
TestSynapse Agent
   |
   |-- Retrieve project structure
   |-- Synchronize automation code
   |-- Parse automation test assets
   |-- Extract allure.step() descriptions
   |-- Resolve automation references
   |
   v
Squash TM
   |
   v
Business Test Cases
```

该链路的目标是建立业务测试资产与自动化执行资产之间的关联。

#### B. Test Execution Orchestration

```text
Test Engineer
     |
     v
Squash TM
     |
     | Create / Schedule Test Task
     v
TestSynapse Agent
     |
     |-- Poll Test Task
     |-- Parse Test Cases
     |-- Resolve Automated References
     |-- Synchronize Workspace
     |-- Allocate Execution Resources
     |
     v
Docker Runner
    |
    v
Framework Detector
    |
    v
Framework Adapter
    |
    +-------------------+
    |                   |
    v                   v
Pytest Executor    Robot Executor
    |                   |
    +-------------------+
            |
            v
     Execution Results
            |
            v
      Result Parser
            |
            v
     Unified Result
     |
     v
Execution Results
     |
     v
TestSynapse Agent
     |
     |-- Aggregate Results
     |-- Generate TXT Output
     |-- Generate HTML Report
     |
     v
Squash TM
```

两条链路分别解决自动化资产准备和测试任务执行问题，共同构成 TestSynapse 的核心运行机制。

TestSynapse 通过 Framework Adapter 屏蔽不同自动化测试框架之间的实现差异。

不同框架拥有独立的 Source Parser、Executor 和 Result Parser，并通过统一的接口与 Agent 主流程交互。

这种设计使新增自动化测试框架时，无需修改核心任务调度和执行编排逻辑。

---

## 4. Core Components

### 4.1 GitLab — Automation Asset Repository
GitLab 是自动化测试代码的统一存储与维护入口。

主要职责：
* 管理项目自动化测试代码。
* 管理自动化测试文件及测试函数。
* 提供代码版本管理能力。
* 为 Agent 提供自动化资产同步来源。

GitLab 主要关注自动化测试的技术实现，不负责测试任务调度和执行结果管理。

### 4.2 Squash TM — Test Management
Squash TM 是 TestSynapse 的测试管理入口。

主要职责：
* 管理业务测试用例。
* 管理测试计划与测试任务。
* 支持不同业务场景下的用例组合。
* 通过 Automated Reference 关联自动化执行入口。
* 展示测试步骤和执行反馈。

Squash TM 中的业务测试步骤可以由自动化代码中的 `allure.step()` 描述提取并同步。

因此，测试人员可以围绕业务测试场景组织测试任务，而不需要了解底层自动化脚本的具体实现。

#### Automated Reference Mapping
Automated Reference 是连接 Squash TM 业务测试用例与 GitLab 自动化执行资产的关键字段。

示例：
```text
test-demo/tests/Home/test_adduser.py#test_adduser
```

该引用由以下部分组成：

| Part | Example | Meaning |
| :--- | :--- | :--- |
| Repository | `test-demo` | 自动化代码仓库标识 |
| Test File | `tests/Home/test_adduser.py` | 自动化测试文件路径 |
| Test Function | `test_adduser` | 具体测试函数入口 |

Agent 根据该字段解析对应的自动化执行入口，并在本地 Workspace 中定位实际测试代码。

该设计将业务测试用例与自动化代码实现建立明确关联，避免通过业务用例名称或测试代码文件名进行不稳定的隐式匹配。

### 4.3 TestSynapse Agent — Execution Orchestrator
Agent 是整个系统的核心编排组件。

负责协调测试管理平台、自动化代码仓库和 Docker 执行环境之间的交互。

核心职责包括：

| Module | Responsibility |
| :--- | :--- |
| Project Synchronization | 同步项目及自动化资产信息 |
| Test Case Synchronization | 提取业务步骤并同步至 Squash TM |
| Asset Mapping | 解析业务用例与自动化执行入口的关联 |
| Task Polling | 主动轮询并获取待执行测试任务 |
| Task Parsing | 解析测试任务与关联用例 |
| Workspace Management | 管理本地代码工作区及增量同步 |
| Resource Scheduling | 根据任务规模和配置分配 Docker 执行资源 |
| Execution Management | 创建和管理容器执行任务 |
| Result Collection | 收集并汇总执行结果 |
| Result Feedback | 将执行结果异步反馈至 Squash TM |

Agent 采用主动轮询方式获取测试任务，使测试管理平台与实际执行环境保持相对独立。

### 4.4 Workspace — Automation Code Workspace
Workspace 是 Agent 管理的本地自动化代码工作区。

主要用于：
* 保存项目自动化代码。
* 复用已有代码工作区。
* 执行前同步 GitLab 最新代码。
* 为 Docker Runner 提供代码挂载来源。

与每次执行任务都重新 Clone 仓库的方式相比，Workspace 复用与增量更新能够减少重复代码准备开销。

在当前实验环境中，代码同步与计划解析整体耗时小于 3 秒。

Workspace 主要解决代码准备效率问题，不等同于测试数据隔离机制。

### 4.5 Docker Runner — Execution Runtime
Docker Runner 是实际的自动化测试执行单元。

主要职责：
* 提供相对独立的执行环境。
* 加载自动化代码与运行依赖。
* 执行 Playwright 测试用例。
* 生成执行结果及相关日志。
* 在任务结束后清理临时容器。

当前采用 `docker run --rm` 的方式启动瞬态容器。

```bash
docker run --rm
```

Agent 负责容器的组织与调度，Runner 负责具体执行。

容器结束后自动清理，减少执行任务在宿主机上留下的临时容器资源。

### 4.6 Playwright — Automation Framework
Playwright 负责实际的 Web UI 自动化测试。

TestSynapse 不重新实现测试框架，也不负责替代测试用例中的业务断言和交互逻辑。

它通过约定自动化资产组织方式及执行入口，将已有的自动化测试能力纳入统一调度链路。

当前项目主要围绕 Playwright 自动化测试场景进行设计和验证。

---

## 5. Core Business Workflow

### 5.1 Business Workflow Diagram

![TestSynapse 业务流程图](./screenshots/TestSynapse业务流程图.png)


### 5.2 Phase 1 — Automation Asset Synchronization
`GitLab → Agent → Squash TM`

执行过程：
1. Agent 获取 GitLab 项目及自动化测试资产。
2. 同步项目自动化代码及相关结构信息。
3. 解析自动化测试用例结构。
4. 提取用例中 `allure.step()` 描述的业务测试步骤。
5. 将业务测试步骤及相关用例结构同步至 Squash TM。
6. 建立业务测试用例与自动化执行入口之间的映射关系。

这一阶段的核心目标是建立业务测试资产与自动化执行资产之间的关联。

业务步骤描述与具体代码实现分离，使自动化实现可以在不改变业务测试含义的前提下独立演进。

### 5.3 Phase 2 — Test Task Creation
`Test Engineer → Squash TM`

测试人员在 Squash TM 中：
1. 选择需要执行的业务测试用例。
2. 根据业务场景组合测试用例。
3. 创建相应的测试任务或执行计划。
4. 根据实际需要使用实时执行或计划执行场景。

Squash TM 负责测试任务的组织与管理，测试人员不需要直接操作 Docker 或执行命令。

### 5.4 Phase 3 — Task Polling and Parsing
`Squash TM → Agent`

Agent 主动轮询 Squash TM，获取符合执行条件的测试任务。

获取任务后：
1. 识别任务执行类型。
2. 获取任务关联的业务测试用例。
3. 读取 Automated Reference 字段。
4. 解析对应的 Git 仓库、测试文件和测试函数。
5. 准备本地代码工作区。
6. 统计本次需要执行的自动化用例规模。
7. 根据配置计算执行资源。

这一阶段将测试管理平台中的业务测试任务转换为可执行的自动化任务集合。

### 5.5 Phase 4 — Containerized Execution
`Agent → Docker Runner → Playwright`

执行过程：
1. Agent 根据调度配置确定容器数量。
2. 启动相应数量的 Docker Runner。
3. Runner 加载自动化代码和运行依赖。
4. 执行对应的 Playwright 测试用例。
5. 各执行单元完成测试并产生执行结果。
6. Agent 收集执行结果。
7. 执行结束后清理瞬态容器。

Docker Runner 负责实际执行，Agent 负责整体执行过程的组织和协调。

### 5.6 Phase 5 — Result Feedback
`Docker Runner → Agent → Squash TM`

执行过程：
1. Agent 收集各执行单元的执行结果。
2. 汇总测试任务执行信息。
3. 生成 TXT 格式的执行输出。
4. 生成 HTML 格式的测试报告。
5. 通过 Squash TM 支持的接口反馈执行结果。
6. 测试人员在 Squash TM 中查看执行反馈。

当前结果反馈采用两种形式：
* **TXT 执行输出**：类似 Pytest 终端输出的文本结果。
* **HTML 测试报告**：包含必要测试执行信息的 HTML 报告。

由于 Squash TM 开源版本的部分结果上传字段受到商业 License 限制，TestSynapse 采用上述报告形式提供结果反馈，避免将核心执行结果链路绑定到需要商业授权的字段上。

至此，形成从业务测试管理、自动化执行到结果反馈的完整闭环。

---

## 6. Execution Sequence

### 6.1 Execution Sequence Diagram

![TestSynapse 执行时序图](./screenshots/TestSynapse%20执行时序图.png)


### 6.2 Execution Sequence Description
一次完整执行过程可以分为以下阶段：

| Stage | Initiator | Target | Main Operation |
| :--- | :--- | :--- | :--- |
| 1. Task Polling | Agent | Squash TM | 获取待执行任务 |
| 2. Task Parsing | Agent | Squash TM | 获取任务及关联用例信息 |
| 3. Asset Mapping | Agent | Automated Reference | 定位自动化执行入口 |
| 4. Code Synchronization | Agent | GitLab / Workspace | 增量同步自动化代码 |
| 5. Resource Allocation | Agent | Scheduler | 计算执行资源 |
| 6. Container Startup | Agent | Docker | 创建执行容器 |
| 7. Test Execution | Docker Runner | Playwright | 执行自动化测试 |
| 8. Result Collection | Agent | Docker Runner | 收集执行结果 |
| 9. Report Generation | Agent | Local Reports | 生成 TXT 与 HTML 报告 |
| 10. Result Feedback | Agent | Squash TM | 异步反馈执行结果 |

### 6.3 Execution and Result Feedback Decoupling
TestSynapse 将实际测试执行与结果回传进行职责分离。

Docker Runner 主要负责测试执行，不直接承担测试管理平台的结果管理职责。

Agent 统一收集执行结果，并通过接口异步反馈至 Squash TM。

这种设计能够减少执行过程中不必要的同步通信，并为后续结果回传重试、幂等处理及异常恢复提供扩展基础。

需要说明的是，执行与结果回传已经完成职责分离，但完整的失败重试和幂等机制仍属于后续可靠性建设内容。

---

## 7. Docker Dynamic Resource Scheduling

### 7.1 Scheduling Design

![TestSynapse Docker动态调度设计图](./screenshots/TestSynapse%20Docker动态调度设计图.png)


TestSynapse 通过 Agent 对测试任务进行资源分配，并根据测试用例规模选择 Docker 执行容器数量。

基本流程：
1. Agent 获取测试任务及关联用例。
2. 统计本次需要执行的自动化用例规模。
3. 根据配置的阶梯式资源分配策略确定容器数量。
4. 结合最大并发容器数限制确定最终分配数量。
5. 创建对应数量的 Docker Runner。
6. 将测试执行工作分配至相应执行单元。
7. 收集各执行单元的结果并进行汇总。

### 7.2 Current Scheduling Strategy
当前采用基于测试用例规模的阶梯式容器分配策略。

调度策略通过两个配置项控制：
* `concurrency_tiers`：定义测试用例数量与容器数量之间的阶梯关系。
* `max_concurrent_containers`：定义最大并发容器数量，是执行资源分配的硬上限。

#### Configuration Example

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

#### Scheduling Rules
以上配置对应以下分配策略：

| Test Case Count | Configured Containers |
| :--- | :--- |
| 1–30 | 1 |
| 31–60 | 2 |
| 61–90 | 3 |
| Above 90 | Up to 4, subject to the hard limit |

其中：
* 当测试用例数量不超过 30 时，分配 1 个容器。
* 当测试用例数量不超过 60 时，分配 2 个容器。
* 当测试用例数量不超过 90 时，分配 3 个容器。
* 当测试用例数量超过已配置的阶梯范围时，受 `max_concurrent_containers` 限制，最多分配 4 个容器。

以上为当前配置示例，实际容器数量可以根据执行环境和业务场景进行调整。

需要注意：阶梯配置表达的是容器数量分配策略，并不意味着容器数量与测试用例数量之间存在固定的最优比例。

### 7.3 Parallel Execution Benchmark
为了验证 Docker 并发执行的实际收益，使用 135 条真实 Playwright Web UI 自动化测试用例进行对比实验。

#### Test Environment
* **Operating System**：Ubuntu 22.04 LTS
* **CPU**：8 vCPU
* **Memory**：32 GB
* **Browser**：Chromium Headless
* **Test Cases**：135 Playwright Web UI test cases

#### Benchmark Results

| Docker Containers | Total Duration | Speedup | Avg. CPU | Avg. Memory |
| :--- | :--- | :--- | :--- | :--- |
| 1 | 136m 10s | 1.00× | 9.69% | 3.12% |
| 2 | 68m 50s | 1.98× | 17.08% | 3.95% |
| 3 | 50m 41s | 2.69× | 22.18% | 4.78% |
| 4 | 36m 01s | 3.78× | 24.72% | 5.63% |

#### Key Observations
在当前实验条件下：
* 4 个 Docker 容器达到 3.78× 加速比。
* 总执行时间从 136 分 10 秒下降至 36 分 01 秒。
* 整体执行耗时下降约 73.6%。
* 随着容器数量增加，平均 CPU 和内存使用率也相应增加。

本次实验验证了当前 Docker 并发执行方案在该测试环境下的效率收益。

实验中观察到的测试失败主要为应用断言失败，而非编排或调度异常。该结论仅适用于本次实验，不代表系统在其他环境和场景下不存在调度问题。

#### Performance Considerations
容器数量增加并不必然带来线性收益。

实际执行效率还会受到以下因素影响：
* 测试用例执行时间差异。
* 被测系统的并发处理能力。
* 宿主机 CPU、内存及网络资源。
* 测试数据共享与状态依赖。
* 自动化用例之间的依赖关系。
* 执行任务分配策略。

因此，容器数量需要结合实际测试负载与基础设施资源进行配置。

### 7.4 Scheduling Evolution
当前调度策略主要依据测试用例规模进行资源分配。

后续可以进一步考虑：
* 基于历史执行耗时的任务分配。
* 更细粒度的负载均衡。
* 容器资源限制与动态调整。
* 多项目并发执行下的资源竞争管理。
* 执行节点资源池化。

这些属于后续演进方向，不代表当前版本已经全部实现。

---

## 8. Reliability and Isolation

### 8.1 Workspace Reuse
通过本地 Workspace 复用及增量代码同步，减少重复 Clone 与代码准备开销。

Workspace 主要用于自动化代码管理和执行准备，不负责业务测试数据隔离。

当前代码同步与计划解析整体耗时在实验环境中小于 3 秒。

### 8.2 Container Isolation
Docker 为自动化测试任务提供独立的容器执行环境。

通过 `docker run --rm` 瞬态容器管理，可以减少不同执行任务之间的进程和临时文件残留影响。

但容器隔离不等同于完整的业务隔离。

以下场景仍需要在测试用例或测试环境设计中单独处理：
* 多条用例使用相同测试账号。
* 多个任务修改同一业务数据。
* 测试用例依赖共享系统状态。
* 并发请求对被测系统产生额外压力。

Docker 解决的是执行环境层面的隔离问题，测试数据和业务状态的隔离仍需要结合实际测试设计处理。

### 8.3 Exception Handling and Recovery
在真实运行环境中，执行编排平台还需要考虑：
* Agent 异常退出。
* Docker 容器启动失败。
* 自动化测试执行超时。
* GitLab 或 Squash TM 接口异常。
* 结果回传失败。
* 任务中断与恢复。

当前版本已经打通核心执行链路，但完整的异常恢复、结果回传重试和幂等机制仍属于后续完善方向。

---

## 9. Execution Data Management and AI Evolution

### 9.1 Standardized Failure Data
TestSynapse 在设计中考虑了自动化失败执行数据的标准化存储。

当自动化测试执行失败时，相关数据可以按照统一的数据组织方式在本地留存，为后续查询、分析和分类能力建设提供基础。

这部分数据的价值主要体现在：
1. 保留历史失败执行记录。
2. 为失败问题分析提供数据依据。
3. 为后续失败分类引擎积累候选样本。
4. 为不同失败类型的统计与分析提供基础。

当前阶段重点是失败数据的规范化留存，而不是直接提供 AI 失败诊断能力。

### 9.2 Data Privacy
失败执行数据可能包含：
* 内部 IP 地址与域名。
* 账号、密码、Token 和 Cookie。
* 业务系统名称与内部路径。
* 测试数据及执行日志。
* 页面截图和其他运行信息。

因此，TestSynapse 当前采用本地留存的设计。

默认情况下，失败执行数据不会自动上传到 GitHub 或其他外部服务。

用户在分享失败样本之前，应自行完成敏感信息检查与脱敏处理。

社区样本共享必须由数据提供者主动发起。

### 9.3 AI Failure Classification
后续计划基于标准化失败数据，探索 **AI Failure Classification（AI 失败分类）** 能力。

目标是结合自动化执行结果、异常堆栈、日志和其他可用证据，对失败原因进行分类辅助分析。

初步关注的分类方向包括：

| Category | Typical Scenarios |
| :--- | :--- |
| Environment | 环境不可用、服务异常 |
| Network | 网络中断、外部依赖异常 |
| Browser | 浏览器及运行时异常 |
| Locator | 元素定位失败 |
| Application | 被测系统业务缺陷 |
| Script | 自动化脚本逻辑问题 |
| Test Data | 测试数据及状态异常 |
| Other | 暂时无法归类的失败 |

AI 分类能力目前属于规划方向，尚不属于当前版本已经交付的核心能力。

未来的分类结果定位为辅助分析依据，不替代测试人员对实际问题的最终判断。

---

## 10. Current Capabilities and Roadmap

### 10.1 Current Implementation Status
为明确当前系统的能力边界，将主要功能划分为以下状态：

| Capability | Status |
| :--- | :--- |
| Squash TM Test Plan-Driven Execution | Implemented |
| GitLab Automation Asset Synchronization | Implemented |
| Automated Reference Mapping | Implemented |
| Allure Step Extraction and Synchronization | Implemented |
| Workspace Incremental Synchronization | Implemented |
| Docker Parallel Execution | Validated |
| Tier-Based Container Allocation | Implemented |
| TXT / HTML Result Reporting | Implemented |
| Asynchronous Result Feedback | Implemented |
| Multi-Project Parallel Scheduling | Pending Validation |
| Agent Exception Recovery | To Be Improved |
| Result Retry and Idempotency | To Be Improved |
| Advanced Load Balancing | Planned |
| AI Failure Classification | Planned |

状态说明：
* **Implemented**：功能已实现。
* **Validated**：已通过当前测试场景验证。
* **Pending Validation**：具备相关基础，但尚未完成充分验证。
* **To Be Improved**：核心链路已建立，可靠性或完整性仍需完善。
* **Planned**：属于后续规划能力。

### 10.2 Roadmap

#### Phase 1 — Execution Workflow
已完成的核心执行能力：
* 自动化资产同步。
* 测试计划驱动。
* Agent 任务调度。
* Docker 容器化执行。
* Docker 多容器并发执行。
* 执行结果反馈。

#### Phase 2 — Reliability and Resource Management
后续重点：
* Agent 异常恢复。
* 任务超时与中断处理。
* 结果回传重试与幂等。
* 多项目并发调度验证。
* 更精细的资源分配策略。

#### Phase 3 — Intelligent Analysis and Scalability
长期演进方向：
* 失败数据分析。
* AI 失败分类。
* 执行资源池化。
* 质量数据统计与分析。
* 更完善的多项目管理能力。

以上为项目演进方向，部分能力仍处于规划或待验证阶段。

---

## 11. Summary
TestSynapse 的核心价值并不是重新实现一套自动化测试框架，而是在已有自动化测试能力之上，建立统一的测试执行编排基础设施。

通过不同组件之间的职责分离：
* **Squash TM** 管理业务测试资产与测试任务。
* **GitLab** 管理自动化测试代码与执行资产。
* **TestSynapse Agent** 负责自动化资产同步与执行编排。
* **Workspace** 提供本地代码复用与增量同步能力。
* **Docker** 提供容器化执行环境。
* **Playwright** 承担实际自动化测试执行。

最终形成以测试计划为入口的自动化执行闭环。

> Test Plan is the Entry Point.  
> Agent is the Orchestrator.  
> Docker is the Execution Runtime.  
> Squash TM is the Test Management Center.

TestSynapse 希望让自动化测试从单纯的脚本执行，逐步走向可管理、可编排、可扩展的执行基础设施。

让测试计划驱动执行，让自动化能力真正运转起来。

---

## Related Documents
* [README](../../README.md)
* [README.zh-CN](../../README.zh-CN.md)
* [User Guide](./user-guide.md)
* [FAQ](./faq.md)
