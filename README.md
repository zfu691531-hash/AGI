# Sophie（苏菲）本地桌面助手

项目方向、阶段划分和当前进度统一记录在 [Sophie 项目总纲](docs/SOPHIE_PROJECT_MASTER_PLAN.md)。
模块边界、兼容约束和“Agent 界微信”的渐进演进路径见
[Sophie 仓库与目标架构](docs/architecture/REPOSITORY_MAP.md)。
多人并行开发、模块所有权和合并门禁见
[二阶段多人开发架构](docs/architecture/PHASE2_MULTI_DEVELOPER_ARCHITECTURE.md)。

### 现在可以做什么

Sophie 是本地优先的 macOS 个人助手。当前已通过用户验收的是连续对话界面、Agent 中心只读骨架、任务、运行记录和设置工作台；它们均只在本机 `127.0.0.1` 边界内使用。Registry 代码与系统验证已完成，仍等待用户验收。

本仓库还保留一些待重新验证的代码资产（如模型路由、天气、新闻和桌面动作）。代码存在不代表其已经成为正式能力；准确状态以项目总纲为准。语音唤醒实验默认关闭，不采集麦克风。

### 核心逻辑

用户不需要选择模型或联网模式。Sophie 先在本地判断请求类型：桌面动作进入权限策略和 macOS 执行器；天气和新闻只开放对应的受限联网 Skill；其他对话固定进入本地 `qwen3:8b`。任何桌面动作都必须先变成类型化指令，用户文本不会拼接成 Shell 命令。

### 启动方式

Sophie 本地开发环境需要：

- 已经启动 Docker（Docker Desktop 或 Docker Engine）和 Ollama；
- 项目根目录已有 `.venv`；
- 已安装 Node.js；前端使用项目固定版本的 pnpm，可由 Corepack 提供，也可全局安装；
- Ollama 中已有本地模型 `qwen3:8b`。

首次准备前端工具、模型和依赖时运行：

```bash
corepack enable
ollama pull qwen3:8b
cd AGI/frontend/react
corepack pnpm install
cd ../../..
```

如果当前 Node.js 发行版没有附带 Corepack，可以按 pnpm 官方说明全局安装 pnpm，随后把上述 `corepack pnpm` 替换为 `pnpm`。项目不依赖 Codex、特定 IDE 或用户私有工具目录。

以后从项目根目录使用一个命令启动 Sophie：

```bash
.venv/bin/python main.py
```

Windows PowerShell 使用：

```powershell
.venv\Scripts\python.exe main.py
```

启动器会按顺序检查 Docker，启动并等待 MySQL、Redis、MinIO、Milvus、Neo4j，初始化本地存储桶，检查 Ollama、`qwen3:8b` 和 `bge-m3`，然后启动或复用 LiveKit、实时语音 Agent、Sophie 后端与前端。前端缺失时，启动器优先使用全局 `pnpm`，否则使用 `corepack pnpm`；已经运行的前端不会因为当前环境找不到 pnpm 而被拒绝。只有全部就绪后才会显示：

```text
Sophie 页面：http://127.0.0.1:3020
```

如果任何依赖不可用，启动器会明确显示失败位置，不会把“进程已经启动”当作“Sophie 可以使用”。只检查当前状态、不启动新的前后端进程时运行：

```bash
.venv/bin/python main.py --check
```

启动完成后：

1. 打开 `http://127.0.0.1:3020`。
2. 页面会直接进入 Sophie，无需注册或登录。
3. 在消息框输入“你好”并发送。
4. 页面应显示一条非空的 Sophie 回复；如果失败，页面应明确显示错误，而不是一直停留在“正在生成”。

按 `Ctrl-C` 会停止本次启动器创建的前后端进程，不会停止启动前已经存在的进程。Docker 数据服务会保留以保存本地会话、知识库和记忆；需要手工停止时运行 `docker compose stop mysql redis minio milvus-standalone neo4j etcd`。

启动器只会复用工作目录属于当前 worktree 的 8020/3020 监听进程。如果端口由另一个 worktree 的旧实例占用，启动会明确报错；先停止报错中列出的旧实例后再重试。

### 测试

从项目根目录运行标准后端测试入口：

```bash
make test
```

该入口固定执行：

```bash
PYTHONPATH=. .venv/bin/python -m pytest AGI/tests -q
```

排查问题时可以先确认本机模型：

```bash
ollama list
```

再手工启动依赖，并在两个终端分别运行后端和前端。

终端一：

```bash
docker compose up -d mysql redis minio neo4j
docker compose run --rm minio-init
docker compose up -d milvus-standalone
.venv/bin/python -m uvicorn AGI.main:app --host 127.0.0.1 --port 8020
```

终端二：

```bash
cd AGI/frontend/react
corepack pnpm dev --host 127.0.0.1 --port 3020
```

语音监听默认关闭。只有需要测试唤醒时才手动启动：

```bash
.venv/bin/python -m Sophie.runtime.wake_listener
```

本机语音配置写在 `.env`，关键变量包括 `AGI_VOICE_ASR_BINARY_PATH`、`AGI_VOICE_ASR_MODEL_PATH`、`AGI_VOICE_FFMPEG_PATH` 和 `AGI_VOICE_AUDIO_DEVICE`。whisper 模型属于本地运行资产，不提交 Git。

### 代码迁移说明

产品和新功能使用 Sophie/苏菲命名。历史 `/agi` API 和 `AGI` Python 包暂时作为兼容入口保留；新桌面助手代码位于 `Sophie/`，后续按模块逐步迁移，避免一次性重命名破坏现有功能。
