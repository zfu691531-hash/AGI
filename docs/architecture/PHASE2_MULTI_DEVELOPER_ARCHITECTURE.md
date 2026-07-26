# Sophie 二阶段多人开发架构

状态：`Accepted`

适用范围：二阶段完成后的持续开发

目标：在不重构现有前端和后端功能的前提下，让多个团队能独立交付、独立测试、独立回滚。

## 1. 架构决策

现阶段采用**模块化单体**，不拆微服务、不引入微前端。先把代码所有权、依赖方向和稳定契约
建立起来；只有当某个模块出现独立扩容、独立故障域或独立发布的真实需求时，才沿既有 Port
提取服务。

```text
React feature / HTTP / SSE / Desktop / Mobile adapters
                         │
                 application use cases
                         │
     bounded contexts ── contracts ── ports
                         ▲
   AGI compatibility / Base / DB / MCP / A2A adapters
                         │
                  one composition root
```

依赖只能向内：外部 Adapter 可以依赖应用层和契约；应用层可以依赖领域契约与 Port；
基础设施实现 Port。契约和领域层不能知道 FastAPI、React、MySQL、Redis、Milvus、模型
Provider、MCP 或 A2A SDK。

## 2. 不可破坏的兼容面

架构类 PR 默认必须保持：

- 现有前端页面、路由、布局、交互、状态生命周期和小白操作路径；
- `/agi/*`、`/sophie/*`、`/api/auth/*` 的已发布方法、路径、响应外壳和主要状态码；
- SSE 事件名、顺序约束、终止语义和错误语义；
- 数据表名、UUID、Redis key、Registry 快照、运行记录和知识/记忆授权语义；
- 当前云端优先、本地安全门兜底、云端前脱敏的模型与隐私策略；
- `scripts/start_sophie.py`、Docker Compose 和本机 loopback 使用方式。

新增路由允许向前扩展；删除、重命名或改变旧契约必须另立产品变更，并提供兼容期。

## 3. 有界上下文与代码所有权

“所有权”指最终评审和数据语义责任，不代表其他人不能贡献。每个 PR 只能选择一个主模块。

| 模块 | 当前主要路径 | 拥有的数据/规则 | 对外协作面 |
| --- | --- | --- | --- |
| Identity & Trust | `Base/Auth`、后续 `Sophie/identity` | 用户、Agent、设备身份，配对、授权、撤销 | Identity contract / authorization port |
| Agent Control Plane | `AGI/agents`、`AGI/registry`、`frontend/src/agent` | Agent 草稿、组件、版本、发布和回滚 | immutable version refs |
| Conversations | `AGI/api`、`AGI/services/chat_service.py`、`frontend/src/chat` | 会话、消息、回执、流式输出兼容 | message/runtime contracts |
| Agent Runtime | `Sophie/agent`、`Sophie/runtime`、`AGI/services/agent_runtime.py` | turn 计划、执行、取消、运行事件 | `Sophie/contracts/runtime.py` |
| Capabilities | `AGI/services/tool_gateway.py`、`skill_pipeline.py`、`Sophie/mcp` | Skill/Tool/MCP 调用、风险、确认 | capability gateway port |
| Context | `Sophie/context` | 单次请求上下文选择与隐私边界 | context provider port |
| Knowledge | `Sophie/knowledge`、`AGI/api/knowledge_router.py` | 知识库、文档、切片、召回 | knowledge application API |
| Memory | `AGI/memory`、`AGI/api/memory_router.py` | 记忆、提议、评审、授权、召回 | memory application API |
| Tasks & Automation | `AGI/tasks`、任务 API/UI | 任务状态机、触发、审批、幂等执行 | task commands/events |
| Runs & Observability | `AGI/services/run_record_service.py`、`frontend/src/runs` | Trace、运行记录、审计和可解释状态 | canonical run events |
| Datasets | `AGI/services/dataset_service.py`、`frontend/src/datasets` | 数据集和作业生命周期 | dataset API |
| Settings & Providers | `Sophie/settings`、`frontend/src/settings` | Provider 配置、测试和模型策略 | settings/provider ports |
| Voice & Devices | `Sophie/voice`、voice services/components | ASR/TTS/实时语音、设备能力 | voice/device ports |

GitHub 用户名确定后，再把表中的责任人映射到 `.github/CODEOWNERS`。在此之前不写虚假
owner；PR 模板中的“主模块”是强制所有权声明。

## 4. 跨模块协作规则

### 4.1 同步调用

调用方依赖由所有者发布的 Protocol/Pydantic 契约。基础设施对象、ORM Model、HTTP Response
和第三方 SDK 类型不能穿过模块边界。查询只能通过所有者的 Query Port，写入只能通过
Command/Use Case。

### 4.2 异步协作

耗时或可重试流程使用 canonical event；产生外部副作用时使用 Inbox/Outbox 和
idempotency key。事件包含 version、correlation、causation、actor 和 trace，消费者自行
维护 read model，不跨模块改表。

### 4.3 Agent 间通信

Sophie 自有的 `AgentEnvelope` 是消息领域标准；MCP 是能力适配器，不承担用户身份、联系人、
离线消息和回执。A2A、MCP、HTTP 或 Relay 都在边界转换为 Sophie 契约。远程 Agent 不能
直接调用桌面 Executor，必须通过设备授权、Policy 和用户确认。

## 5. 多人并行工作模型

1. 从最新 `main` 创建 `codex/<module>-<slice>`，一个工作树只做一个可回滚切片。
2. 先在 PR 模板声明主模块、公共契约、共享热点、数据影响和回滚方式。
3. 跨模块需求拆成“兼容契约 PR + 各模块实现 PR”，契约先合并，实现可并行。
4. 每个实现提供 contract test；Adapter 还要通过既有实现与新实现的逐字段对比或 shadow test。
5. 合并队列每次只放行一个会改共享热点的 PR；纯模块 PR 可并行。
6. 合并后重新跑主分支全量门禁，再删除已合并分支和工作树。

共享热点如下，默认只允许做组合和转发：

- `AGI/main.py`
- `AGI/api/router.py`
- `AGI/services/chat_service.py`
- `AGI/frontend/react/src/App.tsx`
- `AGI/frontend/react/src/api/client.ts`
- `AGI/frontend/react/src/types/index.ts`
- `Sophie/contracts/*`
- `Sophie/ports/*`

如果一个功能必须同时大改两个以上热点，应先新增模块内 Facade，把调用收敛，再做功能。

## 6. 版本、数据与发布

- 契约使用显式版本；新增字段默认可选并有安全默认值，旧消费者必须继续工作。
- Registry/Agent 发布物保持不可变；运行请求 pin 到明确版本，不能读取“碰巧最新”。
- 数据变更采用 expand → backfill/shadow → switch → contract；contract 至少晚一个发布窗口。
- 新运行链路先 shadow compare 或 feature flag 小范围启用，旧 Adapter 始终是立即回滚路径。
- 所有远端入口默认拒绝；手机能力必须通过独立 Gateway/Relay、设备密钥、撤销和重放保护。

## 7. 自动门禁

当前仓库用以下测试冻结边界：

- `test_public_api_contract.py`：旧公开路由不得删除或改名；
- `test_repository_boundaries.py`：Base 反向依赖和 Sophie 过渡债务不得扩大；
- `test_runtime_repository_boundaries.py`：contracts/ports 不得依赖基础设施；
- `test_agent_messaging_contracts.py`：Agent 消息版本、幂等和校验语义；
- `test_repository_hygiene.py`：凭据示例、端口暴露和可再生文件。

全量合并门禁是后端测试、前端测试、TypeScript/Vite 构建和 Compose 配置检查。边界测试只是
最小防线，不能替代真实页面验收。

## 8. 二阶段后的落地顺序

1. **基线冻结（本次完成）**：阶段成果合入主分支，API/依赖/安全护栏和协作模板生效。
2. **热点瘦身**：只做无行为变化的 Facade/Controller 提取，让聊天、App 和 client 成为组合层。
3. **模块读写收口**：Knowledge、Memory、Runs、Tasks 不再互相访问具体 Model/Service。
4. **本机消息闭环**：实现持久 Inbox/Outbox、回执、去重和两个本机 Agent 协作。
5. **身份与设备配对**：区分 UserId/AgentId/DeviceId，再建设手机 Relay；不暴露本机 `/agi`。
6. **生态 Adapter**：在同一 Port 后接 MCP/A2A/HTTP，先只读发现，再逐项开放高风险能力。

每一步均独立验收、独立回滚。未达到门禁时，不以“架构升级”为理由改动现有前端设计或后端
功能语义。
