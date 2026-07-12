# 项目长期记忆

## 运行环境
- 项目根：`/Users/zf/Documents/Codex/2026-07-05/bin-bash-c-curl-fssl-https/ric-train`
- 系统自带 Python 仅 3.9.6（CommandLineTools），太旧，**不能**用于本项目。
- 项目需要 Python ≥3.10（`requirements.txt` 中 `Django==5.2.8`、`langchain==1.0.7` 均要求 ≥3.10）。
- 已用 `install_binary` 安装 Python 3.11.9：`/Users/zf/.workbuddy/binaries/python/versions/3.11.9/bin/python3`。
- 项目 `.venv` 已用 3.11.9 重建并装好全部依赖（2026-07-05）。

## 启动入口
- AGI Chat：`.venv/bin/python -m uvicorn AGI.main:app --host 0.0.0.0 --port 8020`
  - 启动时连 MySQL(3306, db=worlin/ric_ai_base/agi_memory)、Redis(6379)、Milvus(19530)；缺失只 warning 不阻塞。
- 根 `main.py`：`uvicorn main:app --port 8000`（/execute_sql 接口，与 AGI 无关）。

## AGI 模块架构（2026-07-07 重构后）
- Skill 路由：`AGIChatService` 用 `EmbeddingSkillRouter`（关键词快通道 0 延迟 + embedding 余弦兜底，阈值 `AGI_SKILL_ROUTE_THRESHOLD` 默认 0.55）。旧 `SkillRouter` 保留兼容。
- 长期记忆抽取：`AGIMemoryService.promote_with_extraction` 走 daemon thread 异步调 `MemoryExtractionService`（LLM 输出 JSON），`importance < AGI_MEMORY_EXTRACTION_MIN_IMPORTANCE(0.6)` 不入库。`should_promote_user_memory` 只认强信号词。
- 召回记忆拼 system prompt 时加 `[RECALLED_MEMORY_n]` 标签 + 指令行剥离。
- 联网仲裁：skill 命中 news_research/webpage_reader 时，Qwen `enable_search` 置 false 避免双跑。
- FastAPI lifespan 已替换 deprecated `on_event`。
- 测试：`python -m unittest discover -s AGI/tests` 78 case 全绿（无 DB 也能跑纯单元测试）。

## Git / 远端
- 原 remote：`https://github.com/ricruan/ric-train.git`（账号 `ricruan`，本机无写权限凭证）。
- 用户个人仓库：`https://github.com/zfu691531-hash/AGI.git`（账号 `zfu691531-hash`，本机 keychain 凭证可写）。
- 2026-07-12 已把本地 `education` 分支 force-push 到 `zfu691531-hash/AGI` 的 `education` 分支。
- `zfu691531-hash/AGI` 的 `main` 分支有保护规则（禁 force-push + 必须 PR），force-push 会被拒；`education` 分支无此限制。
- `.codebuddy/` 已加入 `.gitignore`（但当时 `git rm --cached` 被用户拒绝，所以**仍在 git 跟踪中**——下次提交前需确认是否真的要移除跟踪）。
- `.env` 在 `.gitignore` 中，从未被跟踪；`.venv/`、`node_modules/`、`__pycache__/`、`docs/` 也都已忽略。

## 网络
- github.com 的 443 端口直连超时（被阻断），ping 通但 HTTPS 连不上。
- 系统代理（scutil）：`127.0.0.1:7897`（HTTP/HTTPS/SOCKS 同端口）。
- git push 必须带 `-c http.proxy=http://127.0.0.1:7897 -c https.proxy=http://127.0.0.1:7897` 才能成功。
