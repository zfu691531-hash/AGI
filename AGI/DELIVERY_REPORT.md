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
  - 结果：退出码 0；63 passed in 0.76s；0 failed；无 collection error。
- 前端命令：`cd AGI/frontend/react && pnpm test --run && pnpm build`
  - 测试结果：退出码 0；24 个 test files、122 tests 全部通过。
  - 构建结果：`tsc -b && vite build` 退出码 0；Vite 转换 1606 modules，并成功生成 `dist/` 生产构建。

### 本地用户路径 smoke 边界

按交付说明执行了 `OPENAI_API_KEY=test .venv/bin/python scripts/start_sophie.py`，未使用真实 API key 或外部 provider。启动脚本在创建本任务的 MySQL 容器时失败：Docker 无法绑定 `0.0.0.0:3306`，因为该端口已被其他 Docker 进程占用。前端 `cd AGI/frontend/react && pnpm dev` 成功在 `http://127.0.0.1:3020/` 启动；浏览器打开 `/agent` 后页面显示“本地运行不可用”，Agent 列表显示 `加载失败：Internal Server Error`。因此以下结果严格区分人工观察与自动化覆盖：

1. `/agent` 外壳：**部分人工验证**。桌面浏览器确认既有 Sophie Topbar/主导航、组件分类侧栏、Agent 区域和组件卡片正常渲染；颜色精确对比与真实移动端交互未人工完成。桌面宽度及 `max-width: 760px` 移动侧栏行为由通过的前端 CSS 测试覆盖。
2. 创建“写作助手”、编辑 personality、选择已发布 Prompt/Skill 并保存：**未人工验证**，因为 Agent API 500；创建/编辑/固定组件引用由通过的 Agent API、service 与前端 Agent recipe 测试覆盖。
3. 未通过测试前阻止发布：**未人工验证**；`agent_test_required` 的 service/API 自动化测试通过。
4. 测试、发布 v1、卡片显示已发布：**未人工验证**；create/edit/test/publish API 流程及前端 published-card 状态由自动化测试覆盖。
5. 在 `/` 选择“写作助手”并收到流式回复：**未人工验证**；没有调用真实 provider。Agent 选择、`agent_id` 传递、流式 trace 与 provider-selection 路径由通过的前后端测试覆盖。
6. 运行详情显示 Agent ID、Agent version 与 component versions：**未人工验证**；后端持久化 trace 与前端运行记录/详情展示由自动化测试覆盖。
7. 修改草稿后，已发布聊天仍固定 v1：**未人工验证**；不可变版本、精确组件版本固定和 published runtime pinning 由 schema/service/chat-runtime 测试覆盖。
8. 切回默认 Sophie 且不显示 Agent metadata：**未人工验证**；无 `agent_id` 默认聊天和默认 Sophie 隐藏 Agent metadata 由前后端测试覆盖。

上述自动化结果不能替代本次被本地 MySQL 端口冲突阻塞的端到端人工 smoke。解决 3306 端口冲突并提供可用的本地 provider 后，仍需重新执行全部八步浏览器路径。

### 本期明确不交付

Memory、Knowledge 上传、Tool/MCP 编辑、自动建议、文档检索和可编辑语音不属于 Sophie Agent Recipe Phase 1 本次交付范围。
