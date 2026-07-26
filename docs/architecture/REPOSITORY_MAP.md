# Sophie 仓库与目标架构

> 本文是 `SOPHIE_PROJECT_MASTER_PLAN.md` 的架构实施地图，不另立产品方向。
> 当前原则是渐进迁移，不重写已工作的前端、后端、API 或数据。

## 一、当前真实结构

当前运行中的依赖不是理想的单向关系，而是迁移态：

```text
React UI -> /agi compatibility API -> AGIChatService
                                      <-> Sophie policy/context/desktop
                                      -> Base infrastructure

/sophie API -> AGIChatService
AGI.main     -> application composition root
```

`Base` 没有反向导入产品包，这是必须保持的健康边界。主要技术债是
`AGI <-> Sophie` 双向依赖、`AGIChatService` 同时承担过多职责、以及
前端 `App.tsx`、`api/client.ts`、`types/index.ts` 成为跨领域变更热点。

| 位置 | 当前职责 | 演进定位 |
| --- | --- | --- |
| `Sophie/` | 产品策略、桌面边界、上下文、安全、设置、诊断 | 唯一的新产品核心 |
| `Sophie/contracts/` | 版本化、传输无关的稳定领域契约 | 禁止依赖 AGI、Base、Web 框架和存储 SDK |
| `Sophie/ports/` | 产品核心需要的可替换端口 | 由本地、云端或协议 Adapter 实现 |
| `AGI/` | 当前运行内核、数据模型、Skill、Provider 和 `/agi` API | Legacy Runtime / Compatibility Adapter |
| `Base/` | 通用 Provider、存储、数据库和历史基础资产 | 只能被 Adapter 包装，不得依赖产品层 |
| `AGI/frontend/react/` | 当前 Sophie Web UI | 保持行为，按 feature 渐进内聚 |
| `scripts/` | 本机启动和诊断 | `start_sophie.py` 仍为标准入口 |
| `docker-compose.yml` | 本机依赖服务 | 所有宿主机端口必须绑定 loopback |

## 二、不可破坏的兼容契约

任何架构整理都必须先用测试冻结、再逐项替换：

- 保留 `/agi/*`、`/sophie/*`、`/api/auth/*` 的路径、方法、主要状态码和
  `{ "data": ... }` 响应外壳。
- 保留 SSE 的 `location_required`、`message_start`、`route`、`reasoning`、
  `content`、`message_end`、`error` 事件和终止语义。
- 保留当前页面路径、无登录本机体验、连续会话、跨页面聊天草稿、任务、
  运行记录、设置、Registry 和数据集行为。
- 保留当前 MySQL 表名、UUID 语义、Redis key、Registry 快照和运行元数据。
- 保留私密上下文本地处理、云端前脱敏、桌面类型化指令、语音默认关闭。
- 新实现先 shadow compare 或由 feature flag 切换；出现异常立即回旧 Adapter。

`AGI/tests/test_public_api_contract.py` 冻结公开方法与路径；
`AGI/tests/test_repository_boundaries.py` 允许已有兼容债务减少，但禁止扩大。

## 三、目标形态：模块化单体优先

现阶段不拆微服务。先在一个进程内形成清晰边界，等消息量、独立扩容或故障
隔离出现真实需求后，再把同一端口的 Adapter 提取成服务。

目标依赖方向：

```text
interfaces/adapters -> application -> domain/contracts
infrastructure -----implements-----> ports
compatibility/agi ---implements-----> ports
bootstrap ----------wires----------> every implementation

domain/contracts/application -X-> AGI, Base, FastAPI, MySQL, Redis, MCP/A2A SDK
```

目标模块按业务能力而不是技术层名堆叠：

| 有界上下文 | 高内聚职责 | 不负责 |
| --- | --- | --- |
| Identity & Trust | 用户、Agent、设备身份，配对、授权、撤销 | 消息内容和工具执行 |
| Agent Control Plane | Agent Profile、个性化、组件草稿、测试、版本、发布 | 单次运行和消息投递 |
| Conversations & Messaging | 联系人、会话、消息、回执、收件箱/发件箱 | MCP 工具实现 |
| Agent Runtime | 单次 turn、取消、恢复、运行事件 | UI、数据库细节 |
| Capabilities | Skill/Tool/Workflow 描述、调用、风险与确认 | 身份认证和消息存储 |
| Context & Memory | 上下文选择、记忆、知识、隐私标签 | Provider 选择 UI |
| Tasks & Automation | 任务状态、触发、审批、幂等执行 | 聊天传输 |
| Devices | Desktop Node、Mobile Node、设备能力声明 | 公网用户身份 |
| Observability | Trace、审计、指标、用户可解释状态 | 业务决策 |

每个上下文拥有自己的模型、Use Case、端口和 Adapter。跨上下文只通过公开契约
和应用服务协作，禁止直接访问对方数据库表或具体实现类。

## 四、“Agent 界微信”的五个平面

### 4.1 身份与信任平面

必须区分 `UserId`、`AgentId`、`DeviceId`。当前固定
`sophie-local-user` 继续服务单机兼容 API，但不能作为手机或公网身份。
远程 Agent 永远不能直接调用本机 Executor；调用必须经过设备能力声明、
Policy 和用户确认。

### 4.2 控制平面

Registry 演进为 Agent 控制平面，管理 Profile、Prompt、Skill、MCP、Policy、
RuntimeRef、版本和启停。设计态配置与运行时激活目录必须分开，不能把“已发布
到 Registry”误报成“运行时已经使用”。

### 4.3 消息数据平面

平台自己的消息领域模型至少包含：

- version、message/conversation ID；
- sender、recipients 和 device scope；
- correlation、causation、reply-to；
- idempotency key、expiry；
- text/event/task/capability request/result；
- Artifact 引用；
- accepted/delivered/rejected/expired 回执；
- Inbox/Outbox、离线投递、去重和重试。

第一版版本化模型位于 `Sophie/contracts/agent_messaging.py`。它当前只冻结协议
边界，不宣称已经完成网络传输、联系人或消息页面。

### 4.4 能力平面

MCP 是能力 Adapter，适合 Agent 连接 tools/resources/prompts；它不承担用户
身份、联系人、端到端会话、离线收件箱和消息回执。进程内能力优先走 Python
Port，跨进程或生态连接再走 MCP。外部 Agent 协作协议同样在边界转换成 Sophie
自己的 Message、Task 和 Artifact，不让第三方 SDK 类型进入领域层。

### 4.5 设备平面

```text
Mobile UI --paired channel--> Gateway/Relay --encrypted delivery--> Desktop Node
                                                              |
                                                              +-> Local Runtime
                                                              +-> Desktop Capability

Current Web UI ---------------------loopback--------------------+
```

现有 8020 API 永远保持 loopback。手机接入必须新建有配对、设备密钥、撤销、
限权和离线重放的 Gateway，不能简单暴露无认证 `/agi`。

## 五、数据所有权与可靠性

- 消息和外部副作用使用 Inbox/Outbox 与 idempotency key，保证重试不重复执行。
- 新数据采用 expand → migrate → dual read/shadow compare → contract；不直接
  改旧表语义，不把破坏性 down migration 当回滚。
- Runtime 只产生 canonical events；旧 SSE Adapter 负责翻译成现有事件。
- Registry 的不可变版本、请求快照 pin 和失败回滚可复用为控制面发布模型。
- 密钥只由 Keychain/Secret Adapter 提供，不进入 Prompt、消息、日志、数据集
  或仓库；公开仓库发布前必须执行历史 secret 扫描。

## 六、渐进改造顺序

每个切片必须能独立回归、独立回滚：

1. **安全与基线**：移除明文凭据、loopback 端口、API/SSE/页面行为测试、
   固定时钟测试。
2. **稳定契约**：Agent Message、Runtime Event、Capability、Identity 契约及
   Port；不接管现有运行。
3. **唯一组合根**：FastAPI dependency factory 组装现有实现；先改变“在哪里
   new”，不改变“new 什么”。
4. **Legacy Runtime Adapter**：用 `AgentRuntimePort` 原样包装
   `AGIChatService`，旧 API 输出逐字段比较。
5. **解除最小循环**：先抽 Weather/Desktop Capability Port，消除
   `Sophie -> AGI WeatherSkill -> Sophie`。
6. **Provider/Memory/Registry 端口化**：保持当前默认映射、表名和缓存 key。
7. **Canonical RunEvent**：内部事件经 Adapter 翻译为完全相同的旧 SSE。
8. **本机 Agent 消息闭环**：两个 Agent Profile、真实 Inbox/Outbox、消息、
   回执、幂等重试和页面展示，全程 loopback。
9. **MCP/A2A Adapter**：先只读发现，再接真实能力或外部 Agent；所有外部对象
   在边界转换。
10. **手机配对与 Relay**：独立 Gateway、一次性码、device key、撤销和离线投递。
11. **可替换 Runtime**：Hermes 等内核通过同一 Port 做单能力 feature flag
    验证，失败回 Legacy，不同时迁移所有模块。

前端对应采用兼容 facade：先统一 transport，再按
`features/chat|tasks|datasets|runs|settings|registry` 拆 API、类型、controller
和 UI；旧导出保留到调用方归零。`App.tsx` 最后只做组合，不在第一步改变状态
生命周期或路由方案。

## 七、禁止事项

- 不一次性重命名、搬迁或重写 `AGI`、`Base`、API、前端和数据库。
- 不在当前规模引入微前端、模块联邦或按技术名拆微服务。
- 不把 MCP 当成内部消息总线或用户通信协议。
- 不让新产品核心直接依赖 AGI、Base、FastAPI 或具体存储。
- 不把现有无认证本机 API 暴露到局域网或公网。
- 不宣称目录、契约或 Registry 条目等同于已经可用的用户能力。
