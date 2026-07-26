# Sophie 开发伙伴手册（人话版）

> 这份文档写给第一次接触项目的开发伙伴。先看这里，再决定认领哪个模块。

## 先用一句话说明项目

Sophie（苏菲）是一套面向普通人的个人 Agent 平台：现在先做好电脑助手，之后扩展手机助手和
Agent 之间的通信协作，长期目标可以理解成“Agent 界的微信”。

它不希望用户学习模型、Prompt、MCP、JSON 或命令行。用户只需要在界面里说人话，Sophie
负责选择 Agent、知识、记忆、模型和工具，并把重要操作、来源、进度和风险解释清楚。

## 它现在是什么，不是什么

现在它是一个已经能在本机运行的**模块化单体应用**：

- React 前端提供对话和各类工作台；
- Python/FastAPI 后端负责会话、Agent、知识、记忆、工具和运行记录；
- MySQL、Redis、Milvus、MinIO、Neo4j 等作为本地数据与索引基础设施；
- 普通对话、知识问答和复杂推理默认使用云模型，并提供云端模型降级；
- 密码、Token、验证码、Cookie、私钥等内容先在本机识别和脱敏，再决定是否可以发往云端；
- 确定性的本机操作直接走受控工具，不为了“看起来更 Agent”而额外启动模型；
- 所有本机服务只绑定 `127.0.0.1`，不能直接暴露到局域网或公网。

它现在还**不是**成熟的公网多用户产品，也没有完成手机 Relay、联系人网络、离线消息、
端到端设备配对和完整的 Agent 社交体系。“Agent 界微信”是明确的演进目标，不是假装已经
完成的宣传语。

## 现在已经具备哪些能力

### 1. 连续对话

- 流式回答、停止请求、会话恢复和来源展示；
- 普通问答、复杂推理、实时搜索和知识库问答；
- 云端默认、本地安全门兜底；
- 正文结束后输入框立即恢复，记忆评审等后台工作不阻塞下一轮对话；
- 页面能看到实际路线、模型、耗时、来源、步骤和错误。

### 2. 自定义 Agent

- 创建和编辑 Agent 配方；
- 配置 Agent 使用的模型策略、Prompt、Skill、Tool、MCP 和知识库；
- 测试、发布、查看版本、回滚；
- 在对话中显式选择 Agent；
- Sophie 推荐切换 Agent 时必须由用户确认，不能静默改变身份和记忆作用域。

### 3. 组件库

- 管理 Prompt、Skill、Tool、MCP 等组件；
- 支持草稿、测试、发布、版本和回滚；
- 运行请求开始时固定组件版本，避免执行过程中“换版本”；
- 系统 Prompt 有受保护顺序，普通配置不能覆盖核心安全规则。

### 4. 知识库

- 创建独立知识库；
- 导入 PDF、DOCX、TXT、Markdown 等资料；
- 处理、切片、Embedding、索引和检索测试；
- 将知识库绑定到指定 Agent；
- 只有知识型请求才检索，普通聊天和记忆请求不会被知识库强行接管；
- 回答可以展示文档与页码引用。

扫描型 PDF 的 OCR、超大文件分片和更完整的处理队列仍是后续工作。

### 5. 认知记忆

- 短期会话上下文；
- 长期记忆提案、编辑、确认、拒绝、停用、删除和遗忘；
- 记忆不会静默写入，用户确认后才成为正式记忆；
- 多模型评审、记忆授权、召回、反馈和运行追踪；
- Agent 私有记忆与 Sophie 全局记忆有明确作用域。

### 6. 工具、Skill 与 MCP

- 受限 Skill 和工具调用；
- MCP 发现与调用；
- 写操作必须生成确认卡；
- 用户拒绝后不会执行，也不会在运行记录里伪装成成功；
- 确认时会重新校验版本和配置，避免“确认的是 A，执行的却是 B”。

MCP 在这里是能力接入协议，不是联系人、聊天、离线消息和用户身份系统。

### 7. 其他工作台

- 任务：创建、分组、状态流转、确认或忽略 Sophie 的任务建议；
- 运行评估：成功率、平均/P95 耗时、路线分布、来源和步骤覆盖、运行详情；
- 数据集：JSONL/JSON/CSV 导入、来源审计、预览、质量摘要和评测任务准备；
- 设置：模型 Provider、API 密钥、本机服务与偏好设置；
- 录音与实时语音：已有运行链路，但仍需要不同麦克风、耳机和长时间通话的人工设备验收。

数据集评测/微调目前可以创建真实等待任务，但执行器还没有完成，不能宣传成已经训练完模型。

## 代码怎么分层

不用先背架构术语，只要记住这一条：

```text
页面/API/桌面/手机入口
        ↓
模块自己的业务流程
        ↓
稳定契约和 Port
        ↑
数据库、模型、MCP、第三方服务等 Adapter
```

- `Sophie/`：新的产品核心、稳定契约、上下文、安全、知识、设置和设备能力；
- `AGI/`：当前已工作的运行内核、数据模型、服务和 `/agi` 兼容 API；
- `Base/`：通用模型 Provider、数据库和基础能力；
- `AGI/frontend/react/`：当前前端；
- `Sophie/contracts/`、`Sophie/ports/`：模块之间的稳定边界。

现阶段不拆微服务、不上微前端、不一次性重命名 `AGI` 和 `Base`。先把模块边界做实，再根据
真实的独立扩容或故障隔离需求拆服务。

## 可以认领哪些模块

每个人选一个主模块最容易并行。表里的“风险”指与其他模块发生冲突的概率，不代表模块价值。

| 模块 | 适合谁 | 可以做什么 | 主要代码位置 | 风险 |
| --- | --- | --- | --- | --- |
| 前端体验 | React、交互、响应式开发者 | 优化已有工作台、小白引导、错误恢复、可访问性 | `AGI/frontend/react/src` | 中 |
| 对话与模型路由 | 熟悉 LLM、SSE、并发的人 | 延迟预算、取消、降级、消息状态、Provider Adapter | `AGI/services/chat_service.py`、`Base/Ai` | 高 |
| Agent 控制面 | 产品后端/全栈开发者 | Agent 配方、版本、测试、发布、回滚、委派 | `AGI/agents`、`AGI/registry`、`frontend/src/agent` | 中 |
| 知识库/RAG | 熟悉检索和文档处理的人 | OCR、分片上传、召回质量、引用忠实度、评测集 | `Sophie/knowledge`、`AGI/api/knowledge_router.py` | 中 |
| 认知记忆 | 熟悉数据模型和推荐/检索的人 | 记忆评审、授权、召回、遗忘、图索引、一致性 | `AGI/memory`、`AGI/api/memory_router.py` | 中 |
| Tool/Skill/MCP | 熟悉工具协议和安全确认的人 | 新能力 Adapter、确认网关、幂等、失败恢复 | `AGI/services/tool_gateway.py`、`skill_pipeline.py`、`Sophie/mcp` | 中 |
| Agent 通信 | 熟悉消息系统的人 | Inbox/Outbox、回执、去重、重试、Artifact | `Sophie/contracts/agent_messaging.py`，后续独立模块 | 低起步/高价值 |
| 身份与设备 | 熟悉认证、移动端或网络的人 | User/Agent/Device 身份、配对、撤销、手机 Relay | `Base/Auth`，后续 `Sophie/identity`、`Sophie/devices` | 高 |
| 任务与自动化 | 熟悉状态机和调度的人 | 定时任务、事件触发、审批、恢复和执行器 | 任务 API/Service、`frontend/src/tasks` | 中 |
| 数据集与评测 | 熟悉数据工程/模型评测的人 | 评测执行器、版本对比、指标、微调任务执行器 | `AGI/services/dataset_service.py`、`frontend/src/datasets` | 低 |
| 运行与可观测性 | 熟悉 Trace、指标和调试的人 | Trace V2、性能预算、失败归因、评估看板 | `AGI/services/run_record_service.py`、`frontend/src/runs` | 低 |
| 语音与设备能力 | 熟悉音频、LiveKit 或端侧推理的人 | ASR/TTS、打断、设备矩阵、延迟和资源占用 | `Sophie/voice`、voice services/components | 中 |
| 工程与安全 | 熟悉 CI、测试、供应链的人 | CI、契约门禁、Secret Scan、开发环境和发布流程 | `Makefile`、`scripts`、架构测试、`.github` | 低 |

### 推荐的第一批并行任务

如果团队刚开始协作，优先选择冲突较少、验收标准清楚的切片：

1. 数据集评测执行器；
2. 知识库 OCR 与固定题集评测；
3. 运行记录的性能预算和失败归因；
4. 本机 Agent Inbox/Outbox 消息闭环；
5. 实时语音设备矩阵和自动化探针；
6. CI 与 Secret Scan。

身份/手机 Relay 和聊天主链都是高风险模块，建议先由一名负责人做设计与契约，其他人再并行
实现 Adapter，不要多人同时修改聊天核心。

## 多人开发的几条硬规则

1. 一个 PR 只认领一个主模块。
2. 跨模块先定契约，再分别实现；不要直接读写别人的表和具体 Service。
3. 架构整理不能顺便重做前端，也不能静默改变后端行为。
4. 旧 API、SSE、页面路径和数据语义默认保持兼容。
5. 密钥、Token、Cookie、私钥和真实个人信息不能进入代码、测试、日志和 Git 历史。
6. 外部写操作必须确认；远端 Agent 不能直接调用桌面 Executor。
7. 代码存在不等于功能可用，交付必须有自动化证据和真实场景验收。

这些文件是多人协作的正式规则：

- `AGENTS.md`
- `docs/architecture/PHASE2_MULTI_DEVELOPER_ARCHITECTURE.md`
- `.github/pull_request_template.md`

以下文件是共享热点，修改越少越好：

- `AGI/main.py`
- `AGI/api/router.py`
- `AGI/services/chat_service.py`
- `AGI/frontend/react/src/App.tsx`
- `AGI/frontend/react/src/api/client.ts`
- `AGI/frontend/react/src/types/index.ts`
- `Sophie/contracts/*`
- `Sophie/ports/*`

## 新伙伴怎么开始

```bash
git clone https://github.com/zfu691531-hash/AGI.git
cd AGI
cp .env.template .env
```

准备 Python、Node/pnpm 和 Docker 依赖后，先执行只读检查：

```bash
.venv/bin/python main.py --check
```

标准验证命令：

```bash
make test
make test-architecture
cd AGI/frontend/react
pnpm test -- --run
pnpm build
```

开发时：

1. 从最新 `main` 创建自己的分支和 worktree；
2. 在 PR 模板中写明主模块、公共契约、共享热点和回滚方式；
3. 先跑相关模块测试，再跑全量门禁；
4. 合并后删除已合并分支和 worktree；
5. 不要把个人 `.env`、模型文件、数据库数据或测试凭据提交到仓库。

## 给 Codex 安装项目 Skill

仓库自带 `codex-skills/develop-sophie`。每位伙伴可以把整个目录复制或软链接到：

```text
~/.codex/skills/develop-sophie
```

开启新的 Codex 任务后，可以直接说：

```text
使用 $develop-sophie，帮我认领知识库模块的 OCR 队列；先梳理边界和验收标准，再实现。
```

即使没有显式调用 Skill，仓库根目录的 `AGENTS.md` 也会继续提供项目级守则；显式使用 Skill
可以得到更完整的模块选择、兼容检查和交付流程。

## 最后一句

我们不是让所有人一起改一个“大聊天服务”，而是让每个人拥有一个高内聚模块，通过稳定契约
协作。这样 Sophie 才能从个人电脑助手，稳步演进到手机助手和真正的 Agent 协作平台。
