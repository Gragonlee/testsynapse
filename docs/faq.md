🌐 **Documentation**
- [简体中文](README.zh-CN.md) | [English](README.md)
- [User Guide](docs/user-guide.md)
- [Architecture](docs/architecture.md)
- [Framework Extension Guide](docs/framework-extension-guide.md)
- [CHANGELOG](docs/CHANGELOG.md)
- [FAQ](docs/faq.md)


## 常见问题补充

### 1. 标准自动化测试用例应该采用什么格式？

TestSynapse 当前采用基于 Python、Allure Step 的自动化测试用例组织方式。

建议按照以下格式编写：

```python
def test_login():
    """登录功能测试：验证用户使用正确的账号和密码可以成功登录"""

    with allure.step("打开登录页面"):
        pass

    with allure.step("输入用户名和密码"):
        pass

    with allure.step("点击登录按钮"):
        pass

    with allure.step("验证登录成功"):
        assert True
```

业务测试用例相关信息通过以下方式提取：

| 信息 | 提取来源 | 说明 |
|---|---|---|
| 用例名称 | 测试函数的 Docstring | 使用简短语句描述该用例的测试目标 |
| 测试步骤 | `allure.step()` | 每个 Step 描述一个具体的业务操作或验证步骤 |
| 断言 | 测试代码中的断言逻辑 | 由自动化测试代码实际执行，用于判断测试结果 |

其中，Docstring 会被提取作为业务测试用例名称，`allure.step()` 中的内容会被提取并同步为 Squash TM 中的测试步骤。

**建议：**
- 每条测试用例使用独立的测试函数。
- 为测试函数编写清晰、简短的 Docstring。
- 使用 `allure.step()` 描述关键业务操作和验证过程。
- 将实际断言写在对应的测试逻辑中，确保测试结果能够真实反映业务状态。

这样可以将业务测试用例的描述与底层自动化实现适当解耦，便于测试人员在 Squash TM 中管理和查看用例。

### 2. 为什么所有测试用例执行后都失败了？

TestSynapse 当前通过 Docker 容器执行自动化测试。由于项目暂未实现 Docker 容器到宿主机的浏览器映射，如果测试项目依赖有界面模式启动浏览器，可能导致浏览器无法正常启动，从而出现用例批量失败的情况。

**解决方法：**

检查自动化项目中的 `conftest.py`，找到浏览器启动相关配置，将浏览器调整为无头模式：

```python
"headless": True
```

修改后重新执行测试。

**注意：** 如果设置无头模式后仍然全部失败，请进一步检查 Docker 容器内的浏览器及其依赖、网络连通性、测试环境配置和测试账号等，不能仅凭批量失败就认定是浏览器模式导致的。

### 3. 执行过程中提示缺少 Python 模块，应该怎么办？

TestSynapse Runner Docker 镜像中的 Python 依赖由项目的 `requirements.txt` 管理。

如果自动化测试项目使用了额外的第三方库，但该库没有在 `requirements.txt` 中声明，容器执行时就可能出现 `ModuleNotFoundError` 等模块缺失异常。

**解决方法：**

1. 在项目的 `requirements.txt` 中添加缺失的依赖及必要的版本约束。
2. 在本地重新构建 Runner 镜像：

```bash
docker build \
  -t "longgerlee/testsynapse-runner:latest" \
  -f "${PROJECT_DIR}/Dockerfile" \
  "${PROJECT_DIR}"
```

3. 确保 TestSynapse 后续执行时使用的是重新构建后的镜像。

**注意：** 如果使用了自定义镜像名称或 Tag，需要同步检查 TestSynapse 配置文件中的 `docker_image`，确保配置与实际构建的镜像一致。

### 4. 为什么项目配置了 AI 相关开关，却无法直接使用 AI 功能？

目前，TestSynapse 中的 AI 相关配置属于预留扩展配置，暂未集成开箱即用的 AI 服务。

项目保留了相关扩展入口，用户可以根据自身业务需求，选择合适的 AI 平台或模型服务进行二次开发接入。

例如，可以扩展以下能力：

- 测试执行失败原因分析；
- 自动化异常归类；
- 测试失败日志智能分析；
- 测试结果辅助诊断。

因此，当前配置中的 AI 开关并不代表相关 AI 能力已经实现。具体接入方式需要结合实际使用的 AI 服务和项目代码进行开发。

### 5. 能否自行实现 AI Bug 分类能力？

可以。TestSynapse 为后续 AI 失败分类预留了代码扩展入口，同时会在测试执行失败时生成相应的失败数据。

默认失败数据文件路径：

```text
testsynapse/model/data/failures.jsonl
```

用户可以基于这些失败数据，自行构建 AI 失败分类能力。

建议的实现流程：

1. **收集失败数据：** 从 `failures.jsonl` 中获取测试执行失败记录。
2. **人工标注：** 根据实际业务场景，对失败原因进行分类标注，例如业务缺陷、元素定位异常、环境异常、网络异常、测试数据异常等。
3. **数据处理：** 根据所选模型或算法，对失败记录进行清洗、特征提取和数据集整理。
4. **模型训练或接入：** 根据数据规模和业务需求，选择机器学习模型、分类模型或大语言模型实现失败原因识别。
5. **集成到 TestSynapse：** 将分类逻辑接入项目预留的 AI 扩展位置，实现自动化失败分析。

通过这种方式，用户可以结合自身项目积累的历史失败数据，构建更符合实际业务场景的失败分类体系。

**注意：** `failures.jsonl` 是失败数据的记录入口，不代表数据已经完成训练集整理或标注。实际训练前需要检查数据字段、样本质量及标签一致性。同时，请注意对内部 IP、账号、Token、Cookie、业务数据等敏感信息进行脱敏处理。

### 6. 如何优雅地组织不同场景下的测试计划？

TestSynapse 将 GitLab 中的自动化测试项目同步至 Squash TM 后，您可以在 Squash TM 的 **Executions** 菜单中看到对应的项目名称。

项目名称对应一个 Folder（文件夹）。建议以项目为单位创建 Folder，再通过 Campaign（测试活动）对不同测试场景进行分类，通过 Iteration（测试迭代）管理每次具体的测试执行任务。

**第一步：创建 Campaign，划分测试场景**

在 **Executions** 菜单中，选中对应项目的 Folder，点击 `+` 按钮，选择 **Add a Campaign**。

这里创建的 Campaign 可以理解为测试场景的大类。例如：

- 冒烟测试
- 功能模块测试
- 全量用例测试
- 回归测试
- 专项测试

您可以根据项目的实际测试策略，自由规划 Campaign 的分类。

**第二步：创建 Iteration，管理具体执行批次**

选中对应的 Campaign，点击 `+` 按钮，选择 **Add an iteration**，创建具体的测试任务。

例如，在“冒烟测试”Campaign 下，可以创建：

- 第一次冒烟测试
- 第二次冒烟测试
- 第三次冒烟测试

在“回归测试”Campaign 下，也可以创建：

- 第一次回归测试
- 第二次回归测试

**第三步：关联测试用例**

进入对应的 Iteration，将本次需要执行的测试用例拖拽至该测试计划中，即可完成测试任务的用例组织。

后续执行时，TestSynapse 会根据关联的自动化测试用例完成任务发现、自动化执行及结果反馈。

**推荐的组织结构**

例如，假设您负责一个业务项目，可以按照以下方式组织：

```text
这是我负责的项目（Folder）
│
├── 冒烟测试（Campaign）
│   ├── 第一次冒烟测试（Iteration）
│   ├── 第二次冒烟测试（Iteration）
│   └── 第三次冒烟测试（Iteration）
│
├── XXX 功能测试（Campaign）
│   ├── 第一次功能测试（Iteration）
│   └── 第二次功能测试（Iteration）
│
├── 全量用例测试（Campaign）
│   └── 第一次全量测试（Iteration）
│
└── 回归测试（Campaign）
    ├── 第一次回归测试（Iteration）
    └── 第二次回归测试（Iteration）
```

**设计建议：**

- **Folder：** 按项目划分，作为测试执行资产的顶层组织目录。
- **Campaign：** 按测试场景或测试类型划分，避免将不同类型的测试任务混在一起。
- **Iteration：** 按实际执行批次划分，记录每次测试任务，例如首次执行、第二轮验证或版本回归。
- **Test Cases：** 根据本次测试目标，将对应的测试用例关联到具体 Iteration 中。

通过这种组织方式，您可以清晰地管理不同测试场景下的执行任务，也能在后续版本迭代中持续创建新的 Iteration，而不必反复创建和维护相同的 Campaign。

**一句话总结：Folder 管项目，Campaign 管场景，Iteration 管批次，用例决定每次具体执行什么。**

### 7. 为什么设计测试用例时应尽量避免用例之间存在依赖？

**建议：每条测试用例都应具备独立执行的能力，尽量避免依赖其他用例的执行结果或执行顺序。**

TestSynapse 支持基于 Docker 容器的并发执行机制。当一个测试计划包含多条用例时，Agent 会根据用例数量分配 Docker 容器，多个用例可能在不同容器中同时执行。

这意味着：

- **执行顺序不固定**：多个用例可能并发启动，不能保证按照用例在测试计划中的排列顺序执行。
- **执行环境相互独立**：不同 Docker 容器之间通常不会共享测试过程中的临时状态。
- **依赖关系可能失效**：如果用例 B 必须等待用例 A 创建数据或完成某项操作后才能执行，那么并发调度时，B 可能先于 A 执行，导致不必要的用例失败。

**不推荐的设计方式：**

- 用例 A：创建用户
- 用例 B：使用用例 A 创建的用户进行登录
- 用例 C：删除用例 A 创建的用户

上述用例存在明确的先后依赖关系。一旦被分配到不同容器并发执行，就可能因为执行顺序或数据状态不符合预期而失败。

**推荐的设计方式：**

- 每条用例自行准备所需的测试数据和前置条件。
- 用例执行结束后，尽可能清理自己创建的测试数据。
- 避免多个用例共同修改或依赖同一份可变数据。
- 对于确实存在业务先后关系的操作，可以将其组织在同一条测试用例中，确保业务流程在单次执行中完整完成。

**核心原则：**

测试用例应该关注业务验证本身，而不是依赖其他测试用例为自己准备执行条件。保持用例独立性，才能更好地发挥 Docker 并发执行的优势，提高执行稳定性，并减少由调度顺序和数据依赖引起的非业务性失败。

### 8. TestSynapse 是否支持多人协同和多项目管理？

**支持。TestSynapse 采用按项目配置、按项目部署 Agent 的方式，可以支持团队多人协同维护多个项目的自动化测试资产。**

TestSynapse 通过配置文件中的 `repositories` 字典维护项目名称与 Git 仓库之间的映射关系。例如：

```yaml
squash:
  url: ""
  token: ""
  poll_interval: 10
  iteration_id:

# 项目名称与 Git 仓库 URL 的映射字典
repositories:
  Demo:                  # 项目名称
    git_url: ""
    branch: "main"
```

在入口程序 `main.py` 中，TestSynapse 会通过：

```python
from testsynapse.utils.config import REPO_NAME
```

读取当前 Agent 配置的项目名称，并将其传递给 GitLab Agent 和 TestOrchestrator：

```python
target_repo = REPO_NAME
scm_agent = GitLabAgent(repo_name=target_repo)
tms_agent = SquashTMAgent()

orchestrator = TestOrchestrator(
    scm_agent=scm_agent,
    tms_agent=tms_agent,
    repo_name=target_repo
)
```

这意味着：**每个 TestSynapse Agent 只关注配置指定的一个项目及其对应的 Git 仓库。**

#### 团队协同方式

例如，一个测试团队同时负责三个项目：

| 项目 | 自动化代码仓库 | TestSynapse Agent |
|---|---|---|
| 项目 A | GitLab Repo A | Agent A |
| 项目 B | GitLab Repo B | Agent B |
| 项目 C | GitLab Repo C | Agent C |

团队成员可以通过 GitLab 的代码协作机制共同维护各项目的自动化测试代码；通过 Squash TM 统一维护业务测试用例、测试计划和执行记录。

每个项目部署一个对应的 TestSynapse Agent，分别负责该项目的自动化资产同步、任务发现、执行调度和结果反馈。

#### 这种方式有什么好处？

- **职责隔离**：每个 Agent 只负责一个项目，避免不同项目的自动化资产和执行任务相互干扰。
- **团队协作**：多人可以通过 GitLab 的分支、合并请求等机制共同维护自动化代码。
- **统一管理**：多个项目的业务测试资产仍然可以集中在 Squash TM 中管理。
- **独立扩展**：可以根据不同项目的执行需求，独立部署和调整对应的 Agent 及执行资源。

**核心设计原则：**

TestSynapse 不要求团队成员各自维护一套测试管理系统，也不要求每个人单独维护一套自动化执行平台。

GitLab 负责团队协同维护自动化代码，Squash TM 负责统一管理测试资产，TestSynapse Agent 则按项目连接两者，完成自动化测试的同步与执行。

> 注：以上描述的是按项目部署 Agent 的协同模式。具体部署时，需要为各 Agent 配置正确的项目名称、仓库映射及相应的 Squash TM 配置，并合理规划执行资源。