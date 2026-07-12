# Sophie 个性化 Agent 前后端与 Runtime 设计

> 日期：2026-07-12
>
> 状态：已确认，等待实施计划
>
> 适用范围：个人用户、本机优先的 Sophie 产品
>
> 上游产品设计：`2026-07-12-sophie-data-flow-prompt-system-design.md`

## 1. 目标与边界

本设计说明如何复用现有前端、Registry、聊天、会话、Skill、文档上传和运行记录能力，让个人用户创建并使用个性化 Agent。

产品同时提供：

- 默认 Sophie；
- 多个用户创建的专项 Agent；
- Prompt、Skill、Tool、MCP 的独立编辑与版本管理；
- 每个 Agent 独立的记忆空间和知识库；
- 统一的文字与可编辑语音请求入口。

首期不建设工作流画布、多租户、团队权限、Agent 市场、任意代码 Tool、复杂评测平台、知识图谱和实时双向语音。

## 2. 核心方案

采用“Agent 配方 + 组件 Registry + 统一 Runtime”。

Agent 是轻量配置清单，引用已经发布的 Prompt、Skill、Tool 和 MCP Tool 版本。组件内容不复制进 Agent。所有请求进入同一个 Runtime，由 Runtime 加载 Agent 发布快照、准备上下文、组装提示词、执行能力并记录 Trace。

默认 Sophie 和专项 Agent 使用相同的运行协议。用户可以在聊天页手动选择 Agent；默认 Sophie 可以建议切换到更合适的 Agent，但未经用户确认不得切换。

Agent 发布时固定所有组件的具体版本。组件出现新版后，前端提示用户检查、测试并发布新的 Agent 版本，不自动改变已发布 Agent 的行为。

## 3. 前端信息架构

### 3.1 Agent 中心

路径：`/agent`

展示默认 Sophie、用户的专项 Agent、最近编辑、最近使用和发布状态。主要入口包括“创建 Agent”和 Prompt、Skill、Tool、MCP 组件库。

创建流程保持线性：

```text
基本信息
→ 人格与回答方式
→ 能力
→ 记忆与知识库
→ 测试
→ 发布
```

### 3.2 Agent 配方编辑器

路径：`/agent/agents/:agentId`

| 页面 | 用户可编辑内容 |
|---|---|
| 概览 | 名称、头像、简介、适用场景、开场白 |
| 人格 | 核心指令、语气、回答长度、语言、行为边界 |
| 能力 | 已发布的 Prompt、Skill、Tool、MCP Tool 版本 |
| 记忆 | 当前对话、Agent 独立记忆和 Sophie 通用记忆权限 |
| 知识库 | Agent 文档上传、状态、启停和删除 |
| 测试 | 测试问题、上下文摘要、路线、组件执行和回答 |
| 发布 | 版本差异、检查结果、发布和回滚 |

普通用户不需要编辑完整 JSON。高级结构化配置仍可在组件详情页提供，但不能绕过字段校验和系统安全边界。

### 3.3 组件编辑页面

继续使用 `/agent/components/...`，按组件类型提供结构化表单。

Prompt 编辑用途、处理阶段、适用范围、正文、输入变量、输出格式和测试样例。Skill 编辑触发条件、输入、顺序步骤、引用组件、失败策略、输出结构和测试样例。Tool 编辑用途、输入输出 Schema、只读属性、用户确认策略、超时和实现引用。MCP 编辑连接方式、连接状态、发现的 Tool、获准 Tool 和连通性测试。

凭据不写入组件正文，只允许引用本地安全配置中的凭据名称。

### 3.4 聊天页

输入区上方显示当前 Agent 选择器。会话固定使用当前 Agent，切换时由用户选择继续当前会话或创建新会话。

默认 Sophie 可以通过 `agent_suggestion` 流式事件展示建议卡。建议包含 Agent、适用原因和确认按钮；忽略建议不会改变当前会话。

### 3.5 测试与运行详情

复用现有运行记录页，增加 Agent 及版本、请求识别结果、上下文类型、组件及版本、模型路线、失败步骤和修复建议。默认展示摘要，技术细节按需展开。

### 3.6 现有前端复用与视觉一致性

前端采用增量改造，不新建第二套应用壳、导航、路由机制、编辑器风格或设计系统。现有页面与新增能力的对应关系如下：

| 现有实现 | 复用方式 |
|---|---|
| `App` | 保留单应用壳、聊天状态和 SSE 消费方式，仅加入 Agent 选择与新增事件处理 |
| `SophieTopbar` | 保留主导航、品牌和 Runtime 状态，不增加平行导航栏 |
| `AgentWorkspace` | 继续作为 Agent 区域的路由分发入口，增加 Agent 列表与配方详情路由 |
| `AgentCenterPage` | 从组件说明总览扩展为 Agent 与组件的统一首页，复用侧栏、卡片和搜索模式 |
| `ComponentCollectionPage` | 继续承担 Prompt、Skill、Tool、MCP 的目录、创建入口和状态列表 |
| `RegistryComponentPage` | 复用草稿、测试、发布和历史操作；把通用 JSON 文本区逐步替换为同页结构化字段，不另建编辑站点 |
| `RegistryHistoryPage` | 复用组件版本、差异和回滚交互，并为 Agent 版本提供相同操作语义 |
| `SophieStudio` | 保留右侧共创面板，让 Sophie 根据当前 Agent 或组件页面协助修改草稿 |
| `RunRecordsPage` / `RunRecordDetailPage` | 原位增加 Agent、上下文和组件版本信息，不建立独立 Trace 产品 |
| `SettingsWorkbench` | 继续管理全局 Sophie 偏好；Agent 特有偏好留在 Agent 配方中，避免重复设置 |
| `VoiceControls` | 复用语音回复设置；后续新增录音和转写确认时保持同一输入区布局 |

新增组件应优先复用现有 CSS 类和布局模式，包括 `agent-page`、`agent-workspace`、`agent-sidebar`、`agent-main`、`agent-card-grid`、`agent-card`、`registry-actions`、`registry-editor`、`workbench-page` 和现有响应式断点。只有现有语义无法表达时才增加新类。

视觉必须继续使用 `index.css` 的现有设计变量：`--canvas`、`--surface`、`--ink`、`--muted`、`--line`、`--status` 和 `--reading`。新增页面不得引入独立颜色体系、阴影体系、字体、圆角规范或第三方组件库。

交互文案沿用当前规则：系统组件只读且可复制，用户组件按“草稿 → 测试 → 发布 → 历史/回滚”操作；危险动作由 Runtime 确认门控制；未实现能力明确显示状态，不用可点击的空壳控件冒充完成。

视觉一致性验收至少覆盖：桌面和窄屏布局、Topbar 连续性、Agent/组件卡片一致性、表单控件和按钮状态、共创面板在新增页面中的表现，以及加载、空白、失败、草稿、测试通过和已发布状态。

## 4. 后端数据模型

### 4.1 Agent 与发布版本

`AgentProfile` 保存可编辑草稿：

```text
agent_id
name / avatar / description
status: draft | published | archived
personality_config
response_preferences
model_policy
memory_policy
current_version_id
```

`AgentVersion` 保存不可变发布快照：

```text
version_id
agent_id
profile_snapshot
prompt_version_refs
skill_version_refs
tool_version_refs
mcp_tool_version_refs
memory_policy_snapshot
test_result
published_at
```

Runtime 只执行已发布版本。编辑 Agent 草稿不影响现有会话。

### 4.2 Agent 记忆

记忆是可演进的用户信息或会话经验，与知识库文档分开存储。

```text
AgentMemory
├── memory_id
├── agent_id
├── memory_type
├── content
├── source_message_id
├── confidence
├── status
├── created_at
└── expires_at
```

用户可以查看、添加、修改和删除记忆。从对话中提取的内容先成为建议记忆，经用户确认后才保存。默认仅使用当前对话；用户可以启用 Agent 独立记忆，并单独授权读取 Sophie 通用记忆。

### 4.3 Agent 知识库

知识库保存用户主动上传并绑定到 Agent 的文档。

```text
AgentDocument
├── document_id
├── agent_id
├── filename
├── storage_ref
├── mime_type
├── size
├── processing_status
├── processing_error
├── uploaded_at
└── enabled
```

处理状态固定为：

```text
uploaded | pending_processing | processing | ready | failed
```

首期完成上传、归属、列表、启停、删除和状态展示。文档可以停在 `uploaded` 或 `pending_processing`，不得宣称可用于问答。后续通过 `DocumentProcessor.process(document_id)` 接入解析、切片、Embedding、向量写入与检索，不改变上传协议和 Agent 归属模型。

## 5. 统一请求与 Runtime

### 5.1 请求契约

文字和经用户确认的语音转写统一发送：

```json
{
  "message": "用户请求",
  "session_id": "当前会话",
  "agent_id": "当前选择的 Agent",
  "input_type": "text | voice_transcript",
  "project_id": null,
  "attachments": []
}
```

后端根据 `agent_id` 加载当前发布的 `agent_version_id`。客户端不能提交可执行 Prompt、Skill 或 Tool 配置。

### 5.2 处理流水线

```text
接收统一请求
→ 加载 Agent 发布版本
→ 关联用户、会话、时间和项目
→ 识别请求与上下文需求
→ 定向读取获准上下文
→ 过滤、去重和范围检查
→ 必要时向用户澄清
→ 组成结构化上下文包
→ 选择 Prompt、Skill、Tool、MCP Tool
→ 选择本地或云端模型
→ 验证模型输出和动作计划
→ 执行获准动作
→ 保存回答与 Trace
```

获准上下文可以来自当前对话、Agent 独立记忆、Sophie 通用记忆、Agent 知识库、显式绑定的项目与文件、任务历史和相关运行记录。未达到 `ready` 的文档不进入模型上下文。

现有 `AGIChatService` 保留为 HTTP 与 SSE 入口，新增精简的 `AgentRuntime` 承担上述阶段，避免路由、召回、Skill、Prompt、模型调用和存储继续堆积在单个服务类中。

## 6. 组件协作规则

### 6.1 Prompt 组装

固定顺序为：

```text
系统安全规则
→ Agent 人格与行为边界
→ 当前处理阶段 Prompt
→ Skill 专用 Prompt
→ 用户偏好
→ 本轮结构化上下文
→ Tool 说明与输出格式
→ 用户当前请求
```

系统安全规则、身份归属、权限、凭据、上下文上限、云端隐私过滤、Tool 执行权限、用户确认门、输出校验和 Trace 不允许用户修改。用户可以修改 Agent 人格、用户 Prompt、Skill、获准 Tool、MCP Tool、记忆、知识库、模型偏好和测试样例。

### 6.2 Skill

首期 Skill 是顺序执行清单，只支持：

- `retrieve_context`；
- `prompt`；
- `tool`；
- `format_output`。

不支持循环、并行、条件图和任意代码。默认失败策略为停止并向用户解释；每一步引用已发布组件版本。

### 6.3 Tool

Tool 是由代码注册的真实能力。用户只能决定 Agent 是否允许使用、适用场景、确认方式、超时和展示偏好，不能上传 Python 或 Shell 作为 Tool。Prompt 不得降低 Tool 权限或绕过确认。

### 6.4 MCP

首期只支持本地 MCP Server：添加连接、启动或停止、测试、发现 Tool、查看 Schema、启停 Tool 和设置确认策略。网络 MCP、OAuth 和远程凭据管理后置。

MCP Tool 进入统一 Tool Gateway 后才能被 Agent 引用和执行。

### 6.5 Agent 建议

默认 Sophie 使用系统锁定的请求路由器判断当前 Agent 是否适合。专项 Agent 不参与选择自己。建议通过 SSE 返回：

```text
event: agent_suggestion
data: {"agent_id":"project-manager","agent_name":"项目管家","reason":"当前请求涉及项目进度整理"}
```

前端只有在用户确认后才切换 Agent。

## 7. 测试、发布与 Trace

发布 Agent 前必须确认：

1. 所有引用均指向已发布组件版本；
2. Tool 与 MCP Tool 当前可用；
3. 配置不包含凭据；
4. 记忆与知识库范围合法；
5. 至少一个用户测试样例已运行；
6. 测试结果和组件版本已保存。

通过后生成不可变 Agent 版本。Trace 至少记录用户、会话、Agent 版本、组件版本、上下文类型、模型路线、Tool 确认与执行状态、耗时和错误码，不保存凭据或无关敏感正文。

## 8. 错误与流式事件

后端使用稳定错误码，包括：

```text
agent_not_published
component_version_missing
mcp_connection_failed
tool_confirmation_required
document_not_ready
context_ambiguous
cloud_provider_unavailable
```

前端将错误转换为用户可以执行的修复动作。文档未处理时明确说明尚不可用于问答；流式回复中断时保留已生成内容并允许重试。

SSE 保留现有事件并逐步增加：

```text
message_start
agent_suggestion
context_status
route
tool_confirmation_required
content
message_end
error
```

## 9. 验证范围

后端重点验证 Agent 发布与回滚、固定组件版本、记忆隔离、通用记忆授权、文档归属、未处理文档隔离、Prompt 顺序、Tool 确认门、非自动 Agent 切换和 Trace 版本记录。

前端重点验证 Agent 创建与编辑、组件版本选择、记忆范围、文档上传与管理、测试失败阻止发布、聊天页 Agent 选择、切换建议、Tool 确认和错误修复入口。

## 10. 分阶段交付

### 阶段一：Agent 配方闭环

完成 Agent 列表、创建、编辑、测试、发布、固定 Prompt 与 Skill 版本、聊天页手动选择、Runtime 加载和 Trace。

### 阶段二：记忆与知识库入口

完成 Agent 独立记忆、Sophie 通用记忆授权、手动记忆管理、文档上传、列表、启停、删除、状态和 `DocumentProcessor` 接口。

### 阶段三：Tool 与 MCP

完成 Tool 授权、确认策略、本地 MCP 连接、Tool 发现、启停、Skill 引用和错误修复。

### 阶段四：智能上下文

完成 `request_context_router / local-v1`、结构化上下文需求、定向召回、歧义澄清、有限云端升级和 Agent 切换建议。

### 阶段五：文档处理

完成解析、切片、Embedding、向量检索、相关性排序、片段引用和失败重试。

### 阶段六：可编辑语音

完成录音、ASR、转写编辑、用户确认发送，并复用统一 Agent Runtime。实时双向语音继续后置。

## 11. 验收定义

本设计的首个可验收闭环是：用户创建专项 Agent，选择已发布 Prompt 和 Skill，设置人格与最小记忆权限，运行测试并发布；随后在聊天页手动选择该 Agent，发送请求，并在运行详情中看到实际 Agent 版本、组件版本和处理路线。

文档上传在第二阶段的验收边界是成功绑定 Agent 并展示处理状态，不包含文档问答能力。
