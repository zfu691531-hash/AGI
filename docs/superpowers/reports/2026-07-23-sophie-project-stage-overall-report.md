# Sophie 项目阶段整体报告

日期：2026-07-23

验收分支：`codex/final-stage-integration`

集成工作区：`.worktrees/project-final-integration`

工程验收基线：`5e9bcca`

## 1. 阶段结论

本轮已完成现有会话结果收集、跨分支集成、前后端契约梳理、关键体验优化、全量自动化测试、真实进程与浏览器验收、失败根因分析和修复回归。

当前版本可作为下一阶段的合并候选和人工场景验收基线。自动化工程验收为通过；这不替代最终用户验收，也不等同于公网生产环境认证。

核心结果：

- Agent 配方、组件库、独立知识库、认知记忆、Tool/MCP、实时语音、运行记录已合并到同一前后端契约。
- 577 项 Python 测试和 16 项子测试通过；152 项前端测试通过。
- TypeScript、Python 编译、依赖一致性、前端生产构建通过。
- 标准启动链 8020/3020/7880/8081 全部实际启动并返回 HTTP 200。
- 浏览器真实验收覆盖 8 个主入口，无控制台警告或错误；真实流式对话完成云端回复。
- Base 数据库测试改为唯一隔离库，连续验证后残留测试库为 0。

## 2. 本轮集成范围

### 2.1 前端

- 统一对话壳接入 Agent 选择、记忆模式、录音转写和实时语音。
- 会话恢复时同步恢复服务端绑定的 Agent，避免刷新后 UI 显示 Sophie、后端却仍锁定子 Agent。
- Agent 切换显式开启新会话，不复用不同 Agent 的记忆作用域。
- 能力接口接入 UI：语音资产未就绪时禁用入口并显示原因。
- 离开对话路由时关闭实时房间和麦克风。
- 运行记录区分成功、失败、待确认、拒绝等真实状态。
- 空记忆页不再自动写入 6 条“示例记忆”。
- 实时语音及 LiveKit 依赖按需加载；首屏主 JS 从约 892 KB 降至 371.32 KB。
- 本地状态文案改为“本地优先 · 需要时会使用云端或实时联网”，不再错误承诺只在本机处理。

### 2.2 后端

- 合并 Recipe/RAG、Agent 自动/显式委派、ContextPack、认知记忆、Tool/MCP 和语音运行时。
- 云端路线对最终 system/user/assistant/history/knowledge/memory 消息统一执行本地安全清洗；私有 Agent 知识强制本地路线。
- 记忆由静默自动写入改为 proposal，用户确认后才进入正式记忆。
- 纠错意图保留 proposal，同时写入可审计的负反馈信号。
- Tool/MCP 确认绑定组件版本、深拷贝配置和配置摘要，阻断确认后换版/换配置执行。
- Tool 拒绝或执行失败写入 failed，不再伪装为 success。
- Registry 查询与 MCP discovery 去除目录、草稿和快照写副作用。
- Agent 发布前执行逐用例静态可执行门禁；未支持 Skill、未知 Tool/MCP 会阻断发布，结果明确标记 `executed: false`。
- 云模型、知识处理器改为延迟构造，本地/离线启动不再因缺少云密钥在 import 阶段失败。
- 默认记忆 Jury critic 与启动器必检模型统一为 `qwen3:8b`。

### 2.3 启动与基础设施

- Git worktree 复用主检出目录的 `.venv` 和 `.env`，不要求复制秘密文件。
- Compose 项目名固定复用主项目名，避免 worktree 创建重复 MySQL 项目和 3306 端口冲突。
- `--check` 保持只读，不执行 `docker compose up`。
- 启动器验证端口进程工作目录，拒绝静默复用其他项目实例。
- LiveKit 显式使用 `127.0.0.1:6379`，修复环境中的 `REDIS_HOST=127.0.0.1` 缺少端口导致退出。
- 将 `AGI_LIVEKIT_*` 映射到 LiveKit Worker CLI 所需的 `LIVEKIT_*`，修复 Worker 缺少 ws URL/凭据。
- BaseConnection 恢复旧执行包装，SQLite 补齐 URL，实现 BaseAgent 同步/异步 user memory 保存。
- Base MySQL 测试使用受正则保护的唯一临时数据库并在结束时清理。

## 3. 全量验证结果

| 验证层 | 命令/范围 | 结果 |
| --- | --- | --- |
| Python 全量 | `pytest AGI/tests Base` | 577 passed，16 subtests passed，21.68s |
| Base 专项稳定性 | `pytest Base` 连续两轮 | 74/74，74/74 |
| 前端全量 | Vitest 30 files | 152 passed |
| 类型检查 | `tsc -b` | 通过 |
| 生产构建 | Vite 1617 modules | 通过 |
| Python 编译 | `compileall AGI Base Sophie scripts` | 通过 |
| Python 依赖 | `pip check` | No broken requirements |
| API 读探针 | 健康、能力、会话、Agent、Registry、知识、记忆、任务、运行、设置、诊断、音色 | 正确端点全部 200 |
| 标准进程启动 | Backend/UI/LiveKit/Voice Agent | 8020/3020/7880/8081 全部 200 |
| 浏览器主路由 | 对话、任务、Agent、组件库、知识库、记忆、运行记录、设置 | 全部在线，无 inline error |
| 浏览器控制台 | warn/error | 0 |
| 真实对话 | 页面输入 → SSE → 云端模型 → 页面落地 | 返回“验收通过” |

生产构建产物：

- 首屏 `index`：371.32 KB，gzip 113.42 KB。
- 实时语音组件：7.75 KB，gzip 3.47 KB。
- LiveKit 延迟加载 vendor：514.46 KB，gzip 134.47 KB，仅打开实时语音时下载。
- CSS：62.83 KB，gzip 11.29 KB。

Vitest 输出的 Node `localStorage` experimental warning 与 Vite 对 500 KB 可选 LiveKit chunk 的提示均不影响测试结果；后者已通过延迟加载移出首屏关键路径。

## 4. 缺陷根因与修复闭环

| 编号 | 现象 | 根因 | 修复 | 验证 |
| --- | --- | --- | --- | --- |
| R01 | UI 声称仅本机，但实际可走云端 | 静态文案与路由策略脱节 | 改为本地优先并明确云端/联网 | App 测试、浏览器检查 |
| R02 | Recipe 云端路线可能带出历史/知识/记忆内容 | 只清洗当前消息，未清洗最终消息包 | 对最终消息数组逐条执行 LocalSafetyGate | 网络边界测试 |
| R03 | 离开对话后麦克风可能继续工作 | 组件被 hidden 而非卸载，房间生命周期未绑定路由 | 增加 active 契约，离开时关麦并断开房间 | 组件测试、路由测试 |
| R04 | Tool 确认后可被换版/换配置 | 确认只保存组件 ID 和参数 | 固定 version ID、配置副本和 SHA-256 摘要 | TOCTOU 单测 |
| R05 | 用户拒绝 Tool 后运行记录仍成功 | DirectResponse 默认 `success=True`，API 硬编码 success | 拒绝/异常显式失败，API 按结果持久化 | Tool 与 API 测试 |
| R06 | Agent “测试”会给出虚假通过感 | 仅做结构校验，未区分是否真实执行 | 逐用例可执行门禁，明确 `executed:false`，失败阻断发布 | Agent 门禁测试 |
| R07 | 未实现 Skill 可被标成成功 | simulated 结果混入成功契约 | planned/unknown capability 直接失败 | 发布探针 |
| R08 | 对话可能静默写正式记忆 | 自动存储路径绕过用户审阅 | 全部改为 memory proposal | 记忆/聊天测试 |
| R09 | 空记忆页首次打开即产生数据 | 前端主动调用 bootstrap defaults | 移除空页写入，显示空状态 | Memory 页面测试 |
| R10 | 刷新后 Agent UI 与后端作用域冲突 | session API 未返回 memory session scope | session 返回 agent_id，前端同步恢复 | API 与 App 测试 |
| R11 | Registry GET/MCP discovery 产生写入 | 依赖构造和 discovery 内执行 ensure/mkdir | bootstrap 移至 startup，discovery 纯读 | Registry/MCP 测试 |
| R12 | 能力 API 存在但 UI 仍展示不可用语音入口 | 前端未消费 readiness | 接入 voice/realtime_voice 状态与原因 | Capability/App 测试 |
| R13 | 运行记录把 pending 当完成 | UI 只识别 success/failed | 新增 pending_confirmation 筛选与视觉状态 | Run API/UI 测试 |
| R14 | 首屏包接近 892 KB | LiveKit 与实时语音静态进入主包 | React lazy + vendor chunk | 生产构建 |
| R15 | 本地/离线 import 要求云 API key | Base 默认 Qwen 和 KnowledgeProcessor eager init | 改为 lazy init | 全量测试、无密钥 import 场景 |
| R16 | worktree 启动提示缺少 `.venv` | 启动器只查当前 worktree 的 ignored assets | 解析 `.git/worktrees` 并复用主检出资产 | 启动器单测、真实启动 |
| R17 | worktree 创建重复 Compose 项目 | Compose 默认按目录名隔离 | 稳定解析主仓库项目名 | 启动器测试 |
| R18 | `--check` 可能改变 Docker 状态 | check 与 preflight 共用启动逻辑 | 独立只读 preflight_check | 启动器测试、实测 |
| R19 | LiveKit Server 启动即退出 | 通用 `REDIS_HOST` 缺少端口覆盖 dev 配置 | 显式 `--redis-host 127.0.0.1:6379` | 标准全栈启动 |
| R20 | LiveKit Agent 报 ws_url 缺失 | 应用使用 `AGI_LIVEKIT_*`，Worker CLI 读取 `LIVEKIT_*` | 启动器桥接环境变量 | 单测、Worker 注册日志 |
| R21 | 记忆 Jury critic 每轮 404 | 默认 `qwen2.5:7b` 不在启动器模型清单 | 统一为已安装且必检的 `qwen3:8b` | 配置检查、全量回归 |
| R22 | Base 旧调用与当前 DB 抽象漂移 | execute 包装、SQLite URL 被删除或缺失 | 恢复兼容层并统一委托 execute | Base 74/74 |
| R23 | Base 测试互相污染、同名测试未收集 | 共享持久库、函数重名和陈旧断言 | 唯一临时库、收集修复、断言更新 | 两轮 74/74、残留 0 |
| R24 | BaseAgent user memory 行为不一致 | 同步/异步路径漏存输入 | 两条路径统一保存 | 本地 fake LLM 测试 |
| R25 | 网络启动测试偶发进程状态误判 | 假进程生命周期与真实 launcher 不一致 | 修正生命周期断言和 bind/Redis 边界 | 网络边界测试 |
| R26 | 纠错记忆反馈遗漏 | proposal 重构时未保留 correction feedback | 仅对真实采用的召回 ID 写纠错反馈 | Answer feedback 测试 |

## 5. 当前功能匹配状态

| 功能域 | 前端入口 | 后端能力 | 当前状态 |
| --- | --- | --- | --- |
| 连续对话 | 对话页、SSE、取消、来源 | 本地/云端/搜索/工具路由 | 已匹配 |
| 子 Agent | 选择器、配方编辑、测试、发布 | 版本固定、委派、作用域锁定 | 已匹配 |
| 组件库 | Prompt/Skill/Tool/MCP 页面 | 草稿、测试、发布、回滚、快照 | 已匹配 |
| 独立知识库 | 列表、上传、处理、检索测试 | 解析、切片、Embedding、索引、Agent 绑定 | 已匹配 |
| 认知记忆 | 图谱、proposal、授权、遗忘 | SQL 权威源、向量/图索引、反馈、梦境整理 | 已匹配 |
| 录音输入 | 录音、转写、编辑、取消 | Whisper 路线与临时文件 TTL | 已匹配 |
| 实时语音 | 连续通话、暂停、插话、12 音色 | LiveKit、Sherpa-ONNX、Qwen3 1.7B、Kokoro | 已匹配 |
| 运行记录 | 列表、筛选、详情 | route/source/steps/status/registry trace | 已匹配 |
| 任务/设置 | 工作台和能力说明 | 状态机与持久设置 | 已匹配 |

## 6. 尚存边界与下一阶段建议

以下为已知边界，不计入本轮自动化失败：

1. Agent 测试当前是“可执行契约门禁”，并非对每条样例调用真实模型做语义质量评分；界面已明确不伪装成真实执行。建议下一阶段增加可选、可计费、可复现的模型评测作业。
2. 取消为协作式取消；对不支持中断的第三方单次阻塞调用，只能在调用返回或下一个检查点终止后续工作。建议为 Provider 增加可取消 transport。
3. LiveKit vendor 仍为 514.46 KB，但已从首屏拆出，仅实时语音使用者承担。后续可评估更细粒度 SDK 或预加载策略。
4. 扫描型 PDF 仍需要 OCR，本阶段只对文本型 PDF/DOCX/TXT/Markdown 提供完整知识处理。
5. 浏览器验收没有自动接受麦克风系统权限，也没有替代真人完成长时通话听感验收；语音专项已完成运行时和延迟验证，仍建议人工做设备矩阵测试。
6. 本次真实对话验收在现有本地用户会话中新增了“阶段验收”一轮消息；为避免擅自删除用户数据，本轮没有清理该记录。

建议的下一阶段顺序：

1. 人工完成 Chrome/Safari、内置/外接麦克风、耳机/扬声器的 20 分钟实时语音矩阵。
2. 增加 Agent 语义评测作业和版本间回归对比。
3. 为知识库增加 OCR 队列、上传分片和更强的前端动作级错误恢复。
4. 增加取消感知的 Provider transport 与端到端超时预算。
5. 合并候选分支后，在主检出目录再执行一次 `main.py --check` 和冒烟对话。

## 7. 关键提交

- `9f528ae`：主模型基线修复。
- `e8a3463`：有界 Agent MCP 循环。
- `2cc8261`：Recipe/RAG 集成。
- `a4b48ff`：Agent 组装与委派。
- `3632c57`：Agent 与组件库信息架构拆分。
- `c54fd62`：认知记忆、语音、工具和运行时集成检查点。
- `662d30a`：Base 兼容与数据库测试隔离。
- `5e9bcca`：前后端契约、安全、能力状态、启动链与体验收口。

## 8. 验收判定

自动化工程验收：通过。

真实本机进程验收：通过。

浏览器主路径验收：通过。

最终用户验收：待用户按自身场景确认。

建议状态：进入合并候选与人工场景验收。
