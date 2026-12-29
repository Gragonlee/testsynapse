🌐 **Documentation**
- [简体中文](README.zh-CN.md) | [English](README.md)
- [User Guide](docs/user-guide.md)
- [Architecture](docs/architecture.md)
- [Framework Extension Guide](docs/framework-extension-guide.md)
- [CHANGELOG](docs/CHANGELOG.md)
- [FAQ](docs/faq.md)


# TestSynapse 用户操作指南

本文档介绍如何部署并配置 TestSynapse，以及如何通过 Squash TM 创建自动化测试任务、触发测试执行和查看测试结果。

TestSynapse 以 Squash TM 的测试计划为执行入口，通过 Python Agent 完成测试资产同步、任务发现、执行资源调度和结果回传，并使用 Docker 容器运行 Playwright 自动化测试。

## 目录

- [1. 使用前准备](#1-使用前准备)
- [2. 获取 Squash TM API Token](#2-获取-squash-tm-api-token)
- [3. 配置 GitLab SSH Key](#3-配置-gitlab-ssh-key)
- [4. 配置 TestSynapse](#4-配置-testsynapse)
- [5. 启动 Agent 并同步测试资产](#5-启动-agent-并同步测试资产)
- [6. 在 Squash TM 中创建测试计划](#6-在-squash-tm-中创建测试计划)
- [7. 关联自动化测试用例](#7-关联自动化测试用例)
- [8. 创建实时或定时执行任务](#8-创建实时或定时执行任务)
- [9. 查看自动化测试结果](#9-查看自动化测试结果)
- [10. 安全与配置建议](#10-安全与配置建议)
- [11. 常见问题](#11-常见问题)

---

## 1. 使用前准备

在开始使用 TestSynapse 之前，请确认以下环境和资源已经准备完成。

### 1.1 环境要求

| 项目 | 要求 |
|---|---|
| 操作系统 | Linux |
| Docker | 已安装并能够正常运行 |
| Squash TM | 已部署，Agent 所在机器可以访问其 API |
| GitLab | 已部署，Agent 所在机器可以访问自动化测试仓库 |
| Python 自动化项目 | 已具备可执行的 Playwright 自动化测试用例 |
| TestSynapse | 已完成部署，能够正常访问配置文件和日志目录 |

具体运行环境和依赖版本请以项目 README 为准。

### 1.2 自动化测试项目准备

TestSynapse 通过 GitLab 获取自动化测试项目，并根据 Squash TM 中的自动化测试用例映射信息定位具体的测试脚本和测试函数。

自动化测试项目需要满足以下要求：

1. 自动化测试代码已经提交至 GitLab。
2. 测试项目使用 Playwright 执行浏览器自动化测试。
3. 测试用例具有明确的测试文件和测试函数。
4. 使用 `allure.step()` 描述测试步骤，以便 Agent 提取并同步业务测试步骤。

例如：

```python
import allure

def test_login():
    with allure.step("打开登录页面"):
        pass

    with allure.step("输入用户名和密码"):
        pass

    with allure.step("点击登录按钮"):
        pass

    with allure.step("验证登录成功"):
        pass
```

TestSynapse 会提取自动化代码中的 `allure.step()` 描述，并将其同步为 Squash TM 中对应的业务测试步骤。

> 注意：`allure.step()` 用于描述测试执行步骤，不负责定位测试用例。自动化测试用例与 Squash TM 测试用例之间的关联由 Automated Reference 完成。

---

## 2. 获取 Squash TM API Token

TestSynapse 通过 Squash TM API 获取项目、测试用例和测试计划等信息，并向 Squash TM 回传自动化执行结果。

因此，需要提前创建具有相应权限的 API Token。

### 操作步骤

1. 登录 Squash TM。
2. 进入用户个人设置页面。
3. 找到 Personal API tokens。
4. 创建新的 API Token。
5. 根据 TestSynapse 的接口调用需求配置权限。
6. 设置 Token 有效期并完成创建。
7. 复制并妥善保存生成的 Token。

![获取squash-token](./screenshots/01-get-squash-token.png)
![获取squash-token](./screenshots/02-get-squash-token.png)
![获取squash-token](./screenshots/03-get-squash-token.png)
![获取squash-token](./screenshots/04-get-squash-token.png)

> 注意：API Token 通常只在创建时完整展示，请及时保存。Token 属于敏感凭据，不要提交到 Git 仓库或公开分享。

---

## 3. 配置 GitLab SSH Key

TestSynapse Agent 需要从 GitLab 获取自动化测试项目代码，因此需要配置 SSH 身份认证。

这里使用的是 **SSH Key，而不是 GitLab Access Token**。

SSH Key 包含公钥和私钥：
- 公钥：配置在 GitLab 中，用于身份验证。
- 私钥：保存在 TestSynapse 部署机器上，用于访问 GitLab。

建议在支持的情况下使用项目级 Deploy Key，并仅授予读取权限，以遵循最小权限原则。

### 3.1 生成 SSH Key

在 TestSynapse 部署机器上执行：

```bash
ssh-keygen -t ed25519 -C "testsynapse"
```

根据提示选择密钥保存路径，并按需设置密钥密码。

默认情况下会生成：

```text
~/.ssh/id_ed25519
~/.ssh/id_ed25519.pub
```

其中：

- `id_ed25519`：私钥，保留在 TestSynapse 部署机器上。
- `id_ed25519.pub`：公钥，需要配置到 GitLab。

### 3.2 配置公钥到 GitLab

1. 查看公钥内容：

   ```bash
   cat ~/.ssh/id_ed25519.pub
   ```

2. 登录 GitLab。
3. 根据项目权限和 GitLab 版本，在项目的 Deploy Keys 或其他适用的 SSH Key 配置入口添加公钥。
4. 如果使用 Deploy Key，建议只开启读取权限。


![配置Gitlab key](./screenshots/05-gitlab-ssh-key.png)


### 3.3 验证 SSH 连接

执行以下命令验证 SSH 认证：

```bash
ssh -T git@<gitlab-host>
```

请将 `<gitlab-host>` 替换为实际 GitLab 主机地址。

如果 GitLab 使用非默认 SSH 端口，需要按照实际 SSH 配置进行连接测试。

首次连接时，请先核对 GitLab 主机指纹，再确认是否信任该主机。

> 注意：私钥不得上传至 GitLab、提交至代码仓库或发送给其他人员。请确保运行 Agent 的系统用户能够读取对应私钥。

---

## 4. 配置 TestSynapse

完成 Squash TM Token 和 GitLab SSH Key 配置后，需要修改 TestSynapse 的配置文件。

### 4.1 修改 config.yaml

进入 TestSynapse 安装目录，编辑 `config.yaml`。

根据实际部署环境填写 Squash TM 地址、API Token 和 GitLab 仓库地址等信息。

配置示例：

```yaml
squash:
  url: ""
  token: ""

git:
  test-demo:
    git_url: ""
    branch: "main"
```

配置说明：

| 配置项 | 说明 |
|---|---|
| `squash.url` | Squash TM 服务访问地址 |
| `squash.token` | 第 2 步创建的 Squash TM API Token |
| `git` | GitLab 自动化测试项目配置 |
| `test-demo` | 自动化测试项目标识，按实际项目配置 |
| `git_url` | GitLab 仓库 SSH 地址 |
| `branch` | 需要同步的 Git 分支 |

例如，GitLab 仓库地址可以是：

```text
git@gitlab.example.com:group/test-demo.git
```

> 注意：以上 YAML 展示的是配置结构示例。实际部署时，请以当前仓库提供的 `config.yaml` 模板和字段定义为准，不要直接覆盖项目已有的其他配置项。


![config配置](./screenshots/06-config-yaml.png)

### 4.2 检查配置

启动 Agent 前，建议检查：

- Squash TM 地址是否正确。
- API Token 是否有效。
- GitLab SSH 仓库地址是否正确。
- SSH 私钥是否能够被 Agent 运行用户读取。
- Git 分支是否存在。
- 配置文件格式是否正确。

---

## 5. 启动 Agent 并同步测试资产

完成配置后，启动 TestSynapse Agent。

### 5.1 启动 Agent

如果已经通过项目安装脚本完成部署，可以使用 systemd 管理 Agent 服务。

启动服务：

```bash
sudo systemctl start testsynapse
```

查看服务状态：

```bash
sudo systemctl status testsynapse
```

如果需要修改配置或重新加载服务，可以重启 Agent：

```bash
sudo systemctl restart testsynapse
```

> 注意：服务名称为 `testsynapse`，请确保命令中的服务名称与实际安装的 systemd 服务一致。

### 5.2 查看资产同步日志

Agent 启动后，会根据配置连接 Squash TM 和 GitLab，并同步自动化测试项目及测试资产。

可以通过以下命令查看日志：

```bash
tail -f log/agent.log
```

当日志中出现类似以下信息时，表示测试资产同步完成：

```text
同步完成！新增 xxx 个用例，更新 xx 个用例。
```

其中：
- 新增用例：本次同步新发现并创建的测试用例数量。
- 更新用例：本次同步更新的已有测试用例数量。

![Agent启动日志](./screenshots/07-sync-assets.png)
![Agent启动日志](./screenshots/08-sync-assets.png)
![Agent启动日志](./screenshots/08-sync-assets_01.png)

### 5.3 验证同步结果

登录 Squash TM，进入对应项目的测试用例管理页面，检查：

1. 自动化测试用例是否已经同步。
2. 测试用例名称是否正确。
3. 测试步骤是否已经生成。
4. 测试步骤描述是否与自动化代码中的 `allure.step()` 内容一致。

如果同步结果不符合预期，请优先检查 Agent 日志、GitLab 仓库权限以及自动化测试代码中的用例定义。

---

## 6. 在 Squash TM 中创建测试计划

测试资产同步完成后，可以在 Squash TM 中创建测试计划。

TestSynapse 以 Squash TM 的测试计划为执行入口，Agent 会根据测试计划中的任务信息发现并调度自动化测试。

### 6.1 创建 Folder

进入 Squash TM 的 `Executions` 菜单。

点击创建 Folder，为测试执行任务创建一个管理目录。

Folder 用于组织和管理测试活动，可以根据项目、业务模块或测试阶段进行划分。

![创建Folder](./screenshots/09-create-folder.png)

### 6.2 创建 Campaign

在创建的 Folder 下创建 Campaign。

Campaign 用于组织一次测试活动，可以根据测试版本、测试轮次或测试目标进行管理。

例如：

- V1.0 版本回归测试
- V2.0 版本验收测试
- 每日自动化回归测试

![创建Campaign](./screenshots/10-create-campaign.png)
![创建Campaign](./screenshots/11-create-campaign.png)

### 6.3 创建 Iteration

进入对应的 Campaign，创建 Iteration。

Iteration 用于组织一次具体的测试执行迭代。在 TestSynapse 中，Agent 会以 Iteration 对应的执行任务为基础，发现需要执行的自动化测试任务。

例如：

- 第一轮回归测试
- 第二轮回归测试
- 发布前最终验证

![创建 Iteration](./screenshots/12-create-iteration.png)
![创建 Iteration](./screenshots/13-create-iteration.png)

> 说明：Folder、Campaign 和 Iteration 是 Squash TM 的原生菜单及业务对象。TestSynapse 基于这些对象组织和识别测试执行任务。

---

## 7. 关联自动化测试用例

创建 Iteration 后，需要将已经同步到 Squash TM 的测试用例关联到执行计划中。

### 7.1 打开 Execution plan

进入对应的 Iteration，找到 `Execution plan`。

Execution plan 用于组织本次测试迭代中需要执行的测试用例。

### 7.2 关联测试用例

在 Execution plan 页面中：

1. 点击 `Associate test cases`。
2. 在测试用例列表中选择需要执行的自动化测试用例。
3. 确认关联。
4. 检查测试用例是否已经出现在 Execution plan 中。

可以根据实际测试需求，将多个自动化测试用例关联到同一个 Execution plan。

![关联测试用例](./screenshots/14-associate-testcases.png)
![关联测试用例](./screenshots/15-associate-testcases.png)
![关联测试用例](./screenshots/16-associate-testcases.png)
![关联测试用例](./screenshots/17-associate-testcases.png)

### 7.3 检查 Automated Reference

TestSynapse 通过测试用例中的 `Automated Reference` 定位 GitLab 中对应的自动化测试代码。

例如：

```text
test-demo/tests/Home/test_adduser.py#test_adduser
```

该字段包含：

| 内容 | 示例 |
|---|---|
| GitLab 项目标识 | `test-demo` |
| 测试文件路径 | `tests/Home/test_adduser.py` |
| 测试函数名称 | `test_adduser` |

请确认测试用例的 Automated Reference 与 GitLab 中实际存在的测试代码一致。

如果映射信息不正确，Agent 将无法准确定位对应的自动化测试用例。

---

## 8. 创建实时或定时执行任务

完成测试用例关联后，可以通过 Squash TM 创建实时执行任务或定时执行任务。

TestSynapse Agent 会持续发现符合执行条件的任务，并根据任务信息准备执行环境、分配 Docker 资源和启动自动化测试。

### 8.1 实时执行

按照 TestSynapse 当前的任务识别规则，将 Iteration 设置为可执行状态。

Agent 发现符合条件的任务后，会启动对应的自动化测试执行流程。

如果需要再次执行，则需要将已执行完成的测试任务中status状态置为非Finished即可触发立即执行

![Agent执行任务](./screenshots/18-execution-result.png)
![Agent执行任务](./screenshots/26-Set_up_real-time_or_scheduled_tasks.png)

### 8.2 定时执行

TestSynapse 支持通过任务描述中的 `EXEC_TIME` 配置定时执行时间。

例如：

```text
EXEC_TIME: 2026-12-02T10:30:00
```

其中：

- `EXEC_TIME`：TestSynapse 用于识别定时执行时间的约定字段。
- `2026-12-02`：执行日期。
- `10:30:00`：执行时间。

请按照 TestSynapse 当前实现所要求的日期时间格式填写。

![Agent定时任务](./screenshots/27-Set_up_real-time_or_scheduled_tasks.png.png)
![Agent定时任务](./screenshots/28-Set_up_real-time_or_scheduled_tasks.png.png)

> 注意：`EXEC_TIME` 是 TestSynapse 定义的任务调度约定，并非 Squash TM 的通用原生字段。请以当前版本的实现为准，特别留意部署环境的时区设置及任务状态要求。

---

## 9. 查看自动化测试结果

自动化测试执行完成后，TestSynapse Agent 会收集执行结果，并将执行状态及相关结果信息异步反馈至 Squash TM。

用户可以在 Squash TM 中查看自动化测试执行情况，并根据页面提供的结果入口查看执行详情和测试报告。

### 9.1 查看 Automated suites

进入 Squash TM 的 `Automated suites` 页面，查看自动化测试执行记录。

根据执行记录确认任务是否已经完成，以及执行状态是否符合预期。

![Agent执行结果](./screenshots/19-html-report.png)

### 9.2 查看 DETAILS

在对应的执行记录中点击 `DETAILS`，查看 TXT 格式的执行详情。

TXT 内容主要用于查看自动化测试执行过程及测试结果，便于快速定位失败用例。

![Details](./screenshots/20-html-report.png)
![Details](./screenshots/21-html-report.png)

### 9.3 查看 REPORT

在对应的执行记录中点击 `REPORT`，查看 HTML 格式的测试报告。

HTML 报告可以提供更直观的测试执行结果展示。

![Report](./screenshots/22-html-report.png)
![Report](./screenshots/23-html-report.png)

### 9.4 配置 HTML 文件预览

如果 Squash TM 页面无法直接预览 HTML 文件，可以检查系统是否开启了 HTML 文件预览功能。

在具备相应管理员权限的情况下，根据当前 Squash TM 版本进入：

`Administration` → `System` → `System parameters`

检查是否启用了：

`Enable preview of HTML, PDF, and SVG files`

如果当前版本提供该配置项，可以根据实际需要开启 HTML 文件预览。

![配置html文件打开](./screenshots/24-ennable_preview_of_HTML.png)
![配置html文件打开](./screenshots/25-ennable_preview_of_HTML.png.png)

> 注意：该配置项的名称和入口可能因 Squash TM 版本及部署方式不同而有所差异。请以实际部署版本的管理界面为准。

---

## 10. 安全与配置建议

为了保证 TestSynapse 的安全性和稳定性，建议遵循以下原则。

### 10.1 凭据安全

- Squash TM API Token 应妥善保管。
- GitLab SSH 私钥应保存在 Agent 所在机器。
- 不要将 Token、SSH 私钥或其他敏感凭据提交到 Git 仓库。
- 建议使用最小权限原则配置 GitLab Deploy Key。
- 定期检查 Token 的有效期和访问权限。

### 10.2 配置文件安全

`config.yaml` 可能包含服务地址、访问 Token 等敏感信息。

建议：
- 限制配置文件的读取权限。
- 不要将生产环境配置文件公开上传。
- 修改配置前做好备份。
- 在共享日志或问题截图时，注意脱敏。

### 10.3 测试数据安全

TestSynapse 的执行过程中可能产生测试日志、截图、执行报告等数据。

这些数据可能包含：
- 内部 IP 和域名。
- 账号、密码、Token、Cookie 等凭据。
- 业务系统名称及内部路径。
- 测试数据和业务信息。

请根据企业内部数据安全规范管理执行数据。未经脱敏和明确授权，不要将内部执行数据上传至公开渠道。

---

## 11. 常见问题

关于安装、配置、任务调度、测试执行、报告查看及常见异常的处理，请参考独立文档：

[FAQ - 常见问题与故障排查](./faq.md)

如果在使用过程中遇到 FAQ 未覆盖的问题，建议收集以下信息后再进行排查：

1. TestSynapse 版本及部署环境。
2. Agent 服务状态。
3. Agent 对应时间段的日志。
4. Squash TM 中对应的测试计划及执行记录。
5. GitLab 仓库及测试用例映射信息。

提交问题前，请务必对日志、截图和配置内容中的 Token、密码、Cookie、内部地址等敏感信息进行脱敏处理。

---

## 结束语

TestSynapse 将 Squash TM 的测试计划管理能力与 GitLab 自动化测试资产、Python Agent 任务编排能力以及 Docker 容器执行能力结合起来。

用户只需要在 Squash TM 中维护测试用例、创建测试计划并关联自动化测试用例，即可通过 TestSynapse 完成自动化测试任务的发现、调度、执行和结果反馈。

更多项目架构、设计原理及技术实现，请参考：

- [README](../README.md)
- [README_zh-CN](../README.zh-CN.md)
- [Architecture](./architecture.md)
- [FAQ](./faq.md)

项目地址：[TestSynapse](https://github.com/Gragonlee/testsynapse))
