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
