# AGI Skill Kernel Delivery Report

## Summary

本次把 AGI Chat 升级为知识生产优先的个人电脑助手雏形。后端新增轻量 Skill Kernel，前端新增 Assistant Context 面板，用户可以在对话中触发日期、新闻检索、网页阅读、文档问答、研究简报、笔记和轻量待办能力。

## 新增能力

- Skill Kernel：统一 skill 注册、路由、执行、异常降级和 `agi_skill_runs` 审计记录。
- 日期时间 Skill：回答当前日期、时间、星期和时区。
- 新闻检索 Skill：通过 RSS/公开新闻源获取新闻条目，并向前端返回来源链接。
- 网页阅读 Skill：读取用户提供的 URL，抽取标题、正文摘录和引用来源。
- 文档能力：支持 JSON/base64 上传 txt、md、pdf、docx；txt/md 当前可直接解析，pdf/docx 在运行环境安装解析依赖后自动启用。
- 文档问答 Skill：基于已上传文档 chunk 召回材料，并在回答上下文中提供文档引用。
- 研究简报 Skill：把已经检索到的新闻、网页和文档材料组合成简报素材。
- 笔记与待办：新增 `agi_notes`、`agi_tasks`，支持 API 保存和查询。
- 前端 Assistant Context：展示 Skill 调用、引用来源、长期记忆、短期上下文、文档、笔记、待办和绘画记录。

## 使用方式

- 后端：`uvicorn AGI.main:app --host 0.0.0.0 --port 8020`
- 前端：`cd AGI/frontend/react && pnpm dev --host 0.0.0.0 --port 3020`
- Docker 依赖：`docker compose up -d mysql redis minio etcd milvus-standalone`
- 前端登录后可使用顶部快捷按钮：
  - 今日简报
  - 总结网页
  - 上传文档
  - 研究简报
  - 保存笔记
  - 记待办

## 主要接口

- `GET /agi/skills`
- `GET /agi/skills/runs?session_uuid=...`
- `POST /agi/documents/upload`
- `GET /agi/documents`
- `GET /agi/documents/{document_uuid}/chunks`
- `POST /agi/notes`
- `GET /agi/notes`
- `POST /agi/tasks`
- `GET /agi/tasks`
- `PATCH /agi/tasks/{task_uuid}`
- `/agi/chat` 和 `/agi/chat/stream` 返回 `skill_runs`、`sources`、`notes_created`、`document_refs`

## 验证结果

- AGI 后端单元测试：`python -m unittest discover -s AGI/tests -v`，46 个测试通过。
- 后端编译检查：`python -m compileall AGI/api AGI/config.py AGI/db AGI/models AGI/providers AGI/services AGI/skills AGI/stores AGI/tests` 通过。
- 前端类型检查：`tsc --noEmit` 通过。
- 前端构建：`vite build` 通过。
- Git diff 空白检查：`git diff --check` 通过。
- 本地 HTTP 联动通过：
  - 登录
  - `GET /agi/skills`
  - 文档上传
  - 笔记创建
  - 待办创建
  - 日期聊天触发 `datetime`
  - 文档问答触发 `document_qa`
  - 新闻检索触发 `news_research`，返回 6 个来源
- 浏览器检查通过：`http://localhost:3020/` 可见 Assistant Context、Skill 调用和引用来源。

## 已知限制

- V1 不直接控制本地电脑、不执行终端命令、不自动读写用户私人文件。
- 文档上传当前走 JSON/base64，避免 `python-multipart` 缺失导致后端启动失败。
- 当前临时后端 venv 未安装 PDF/DOCX 解析依赖；requirements 已列出相关包，正式环境安装后可启用解析。
- 文档检索 V1 使用 MySQL chunk 的轻量关键词召回，后续可把文档 chunk 同步到 Milvus 做语义检索。
- 新闻来源依赖配置的 RSS/公开新闻源，可用性取决于本机网络。

## 2026-07-12：Sophie Agent Recipe Phase 1 验证

### 自动化验证证据

- 后端命令：`OPENAI_API_KEY=test .venv/bin/python -m pytest -q AGI/tests/test_repository_hygiene.py AGI/tests/test_agent_schemas.py AGI/tests/test_agent_models.py AGI/tests/test_agent_service.py AGI/tests/test_agent_api.py AGI/tests/test_agent_chat_runtime.py AGI/tests/test_registry_service.py AGI/tests/test_registry_runtime.py AGI/tests/test_chat_provider_selection.py AGI/tests/test_chat_skill_integration.py`
  - 最新结果：退出码 0；63 passed in 1.03s；0 failed；无 collection error。
- 前端命令：`cd AGI/frontend/react && pnpm test --run && pnpm build`
  - 最新测试结果：退出码 0；24 个 test files、124 tests 全部通过。
  - 构建结果：`tsc -b && vite build` 退出码 0；Vite 转换 1606 modules，并成功生成 `dist/` 生产构建。

### 本地用户路径 smoke 边界

真实浏览器 smoke 使用 worktree 中直接启动的 Uvicorn，环境采用 Docker Compose 本地开发参数：`DB_HOST=127.0.0.1 DB_PORT=3306 DB_USER=root DB_PASSWORD=root DB_NAME=worlin BASE_DB_NAME=ric_ai_base AGI_DB_NAME=agi_memory OPENAI_API_KEY=test .venv/bin/python -m uvicorn AGI.main:app --host 127.0.0.1 --port 8020`。该方式复用已运行的本地 MySQL，绕过会重复创建 Docker 依赖的 preflight；前端以 `cd AGI/frontend/react && pnpm dev` 启动于 `http://127.0.0.1:3020/`。未使用真实 API key 或外部 provider；聊天回复来自 `local_fallback`。以下结果严格区分人工观察与自动化覆盖：

1. `/agent` 外壳：**人工验证通过**。Topbar、组件分类 sidebar、Agent 区域、组件 cards 与既有视觉一致；默认 Sophie 在真实空 Agent API 下仍显示（修复 `fdf192f`）。在 390 × 844 viewport 下，`clientWidth = scrollWidth = 390`，无横向溢出，workspace 为单列。响应式 CSS 规则亦由测试覆盖。
2. 创建与编辑：**人工验证通过**。创建“验收写作助手”，编辑描述与 personality，选择已发布 Prompt 版本 2 和 Skill 版本 1，并成功保存、测试。
3. 发布门禁：**人工验证通过**。测试前发布按钮为 disabled；测试通过后变为 enabled。`agent_test_required` 的 service/API 自动化回归同时通过。
4. 发布：**人工验证通过**。成功发布 Agent v1。
5. Agent 聊天：**人工验证通过**。在 `/` 选择“验收写作助手”，发送“请只回答：Agent 验收成功”，收到流式最终回复“Agent 验收成功”；消息显示“验收写作助手 · v1”和 `local_fallback`。
6. 运行追踪：**人工验证通过**。runs 列表显示该 Agent；run detail 显示 Agent ID、Agent version ID，以及固定的 Prompt/Skill component version IDs（修复 `8eb2325`）。
7. 发布后编辑草稿仍固定 v1：**人工验证通过**。发布 v1 后进入 Agent 编辑页，将描述改为“发布后草稿修改：不应影响 v1”并保存草稿，发布按钮仍为 disabled；回到聊天选择“验收写作助手”，发送“你现在如何联网”，收到完整回复，runtime 摘要为“验收写作助手 · v1 本地回退 · 10366ms”，证明未重新发布的草稿修改没有改变已发布 v1。不可变版本、精确组件版本固定和 published runtime pinning 亦由 schema/service/chat-runtime 自动化测试覆盖。
8. 默认 Sophie：**人工验证通过**。selector 切回默认 Sophie，发送同一条“你现在如何联网”，收到完整回复并显示执行步骤；runtime 摘要仅为“本地回退 · 8213ms”，没有任何 Agent name/version metadata。无 `agent_id` 默认聊天、真实空 API 下默认 Sophie 可选，以及默认 Sophie 隐藏 Agent metadata 亦由前后端自动化回归覆盖。

人工 smoke 完整覆盖了创建、配置、测试门禁、发布、Agent 流式聊天、运行详情、发布后草稿不影响 v1，以及切回默认 Sophie 后无 Agent metadata 的聊天路径；自动化回归为这些结果提供补充证据。

### 本期明确不交付

Memory、Knowledge 上传、Tool/MCP 编辑、自动建议、文档检索和可编辑语音不属于 Sophie Agent Recipe Phase 1 本次交付范围。

## 2026-07-21：Agent 独立记忆可用版

### 用户可体验能力

- 顶部“记忆”入口和每个专项 Agent 的独立记忆入口均已接通；页面以可点击人脑区域承载工作、情景、语义、偏好、程序经验和梦境整理。
- 用户可创建、查看、修改和删除记忆；修改产生修订号，删除同时从关系索引和向量索引清除。
- 聊天可选择自动、浅层或深度记忆；浅层执行作用域内语义召回，深度追加 Neo4j 两跳概念联想，召回结果写入聊天和运行记录 Trace。
- 聊天只生成待确认建议，不会擅自写入长期记忆；用户可编辑建议后确认或拒绝。
- 专项 Agent 默认只能使用自己的私有记忆；Sophie 通用记忆按类别显式授权，切换 Agent 时前端重建会话，后端也拒绝会话跨作用域复用。
- 梦境整理可聚合重复记忆并建议提升层级，正式写入前必须人工通过，也可明确拒绝；层级限制为 L0-L4。
- OKF 0.1 记忆包支持页面查看和 JSON 文件导出。

### 存储与一致性

- MySQL 保存正式记录、修订、建议、授权、会话作用域、索引 outbox 和梦境运行记录，作为事实源。
- Milvus 保存带用户、Agent、类型和层级过滤字段的 1024 维本地确定性向量；没有云端 embedding key 时仍可工作。
- Neo4j 保存 Memory、Owner 和 Concept 图关系，为深度召回提供两跳联想。
- MySQL 写入后通过 outbox 同步 Milvus 与 Neo4j；失败状态可追踪，并提供重试接口。

### 验证证据

- 记忆、Agent、聊天 Runtime 与运行记录定向后端回归：53 passed。
- 前端完整回归：26 个 test files、134 tests 全部通过；`tsc -b && vite build` 成功，1611 modules 完成生产构建。
- AGI 全量后端：330 passed、16 subtests passed；仅 2 个既有 RSS 新闻测试失败。失败原因是测试夹具中的“Fresh”固定日期相对当前 2026-07-21 已过期，与记忆功能无关。
- 编译检查与 `git diff --check` 通过。
- 真实 MySQL、Milvus、Neo4j 联动 smoke 通过：私有记忆三库同步、深度两跳召回、梦境聚合/审核写入、OKF 生成、删除传播均成功。
- 真实聊天 smoke 通过：快速召回将“北辰七号”注入提示词，本地模型准确回答，开始与结束事件均保留 Memory Trace。
- 浏览器 smoke 通过：桌面与 390 × 844 移动视口均可操作；在浏览器验收中发现并修复通用记忆 `NULL agent_id` 过滤问题，最终完成页面创建、修改显示、OKF 查看和删除闭环。

## 2026-07-22：自主能力调用与安全学习闭环

- 新增 Hermes 风格 Agent Loop：模型获得已发布、已绑定能力的 Function Schema，自主选择 Skill、Tool 或 MCP，观察结果后最多继续规划 4 轮；重复调用会被拦截。
- 默认 Sophie 可自主使用安全计算和日期时间 Tool；专项 Agent 只能看到自己版本中固定的 Skill、Tool 和 MCP，未绑定能力不会暴露给模型。
- MCP 写操作即使由模型发起也必须经过 Runtime 确认门；路径授权、工具白名单、超时和 Trace 保持生效。
- 一次任务成功使用两个以上不同能力后，Sophie 会把轨迹抽象为待审核 Skill 草稿；草稿只保存已发布组件引用和只读步骤，不含代码、命令或新增权限，也不会自动发布。
- 本机 `qwen3:8b` 真实验收通过：面对“计算 21 × 6 并告诉我当前时间”，模型自主调用 `Tool · calculator` 与 `Tool · datetime`，读取两个结果后生成完整回答。
- AGI 全量后端：362 passed、16 subtests passed；前端除并行语音开发导致的既有 `App.test.tsx` mock 缺项外，27 个文件、122 tests 通过，生产构建成功；`git diff --check` 通过。
