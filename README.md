# Sophie（苏菲）本地桌面助手

项目方向、阶段划分和当前进度统一记录在 [Sophie 项目总纲](docs/SOPHIE_PROJECT_MASTER_PLAN.md)。

### 现在可以做什么

Sophie 是本地优先的 macOS 个人电脑助手。当前 MVP 支持：

- 文字指令可以直接进入统一路由；“嘿，苏菲”语音唤醒目前是已停止的实验能力，默认不采集麦克风。
- 打开微信、默认浏览器、用户目录中的文件或文件夹。
- 在 Home、Desktop、Documents、Downloads 下创建文件夹。
- 使用本地 Ollama `qwen3:8b` 进行普通聊天。
- 自动联网查询实时天气和新闻；新闻回答保留来源链接。
- 使用本地 `whisper.cpp` 识别语音，使用 macOS `say` 播放回答。

长期记忆、密码管理、视觉/手势、任意界面点击、云端复杂模型升级和 PostgreSQL 迁移暂时不在本轮启用。

### 核心逻辑

用户不需要选择模型或联网模式。Sophie 先在本地判断请求类型：桌面动作进入权限策略和 macOS 执行器；天气和新闻只开放对应的受限联网 Skill；其他对话固定进入本地 `qwen3:8b`。任何桌面动作都必须先变成类型化指令，用户文本不会拼接成 Shell 命令。

### 数据流

```text
文字输入（当前正式入口）
  -> Sophie 请求路由
      -> 桌面动作 -> 权限校验 -> macOS 执行器
      -> 天气 -> Open-Meteo
      -> 新闻 -> RSS 公开来源 -> 本地模型总结
      -> 普通聊天 -> 本地 qwen3:8b
  -> 页面显示 + macOS 本地语音播报

手动开启的语音实验
  -> 本地 whisper.cpp 转写
  -> Sophie 请求路由
```

### 启动方式

阶段 2 最小文字闭环需要：

- macOS 上已经启动 Docker Desktop 和 Ollama；
- 项目根目录已有 `.venv`；
- 已安装 Node.js 和 `pnpm`，并已在 `AGI/frontend/react` 安装前端依赖；
- Ollama 中已有本地模型 `qwen3:8b`。

首次准备模型和前端依赖时运行：

```bash
ollama pull qwen3:8b
cd AGI/frontend/react
pnpm install
cd ../../..
```

以后从项目根目录使用一个命令启动 Sophie：

```bash
.venv/bin/python scripts/start_sophie.py
```

启动器会按顺序检查 Docker、启动并等待 MySQL、检查 Ollama 和 `qwen3:8b`，然后启动或复用 Sophie 后端与前端。只有全部就绪后才会显示：

```text
Sophie 页面：http://127.0.0.1:3020
```

如果任何依赖不可用，启动器会明确显示失败位置，不会把“进程已经启动”当作“Sophie 可以使用”。只检查当前状态、不启动新的前后端进程时运行：

```bash
.venv/bin/python scripts/start_sophie.py --check
```

首次使用时：

1. 打开 `http://127.0.0.1:3020`。
2. 在页面选择“注册”，输入用户名和至少 6 位密码，然后进入 Sophie。
3. 在消息框输入“你好”并点击“发送”。
4. 页面应显示一条非空的 Sophie 回复；如果失败，页面应明确显示错误，而不是一直停留在“正在生成”。

按 `Ctrl-C` 会停止本次启动器创建的前后端进程，不会停止启动前已经存在的进程。MySQL 容器会保留以保存本地会话；需要手工停止时运行 `docker compose stop mysql`。

排查问题时可以先确认本机模型：

```bash
ollama list
```

再手工启动依赖，并在两个终端分别运行后端和前端。

终端一：

```bash
docker compose up -d mysql
.venv/bin/python -m uvicorn AGI.main:app --host 127.0.0.1 --port 8020
```

终端二：

```bash
cd AGI/frontend/react
pnpm dev --host 127.0.0.1 --port 3020
```

语音监听默认关闭。只有需要测试唤醒时才手动启动：

```bash
.venv/bin/python -m Sophie.runtime.wake_listener
```

本机语音配置写在 `.env`，关键变量包括 `AGI_VOICE_ASR_BINARY_PATH`、`AGI_VOICE_ASR_MODEL_PATH`、`AGI_VOICE_FFMPEG_PATH` 和 `AGI_VOICE_AUDIO_DEVICE`。whisper 模型属于本地运行资产，不提交 Git。

### 运行监控

页面顶部的“运行监控”按钮会显示后端、结构化日志和麦克风状态，并每 5 秒刷新最近事件。诊断接口为 `/sophie/diagnostics`，本地结构化日志写入 `logs/sophie-runtime.jsonl`。

日志只记录组件、事件类型、状态、耗时和脱敏错误类型，不记录密码、令牌、完整聊天内容或麦克风音频。麦克风只有在手动运行语音监听命令后才会启用，退出进程后立即标记为关闭。

### 代码迁移说明

产品和新功能使用 Sophie/苏菲命名。历史 `/agi` API 和 `AGI` Python 包暂时作为兼容入口保留；新桌面助手代码位于 `Sophie/`，后续按模块逐步迁移，避免一次性重命名破坏现有功能。

## 常用命令备忘录
这是实际开发中打包镜像 部署docker容器时会用的命令  [wolin-ai:0.1.5] 镜像名和版本可自行修改 

``` bash 
docker build -t wolin-ai:0.1.10 .


docker save -o wolin-ai-0.1.10.tar wolin-ai:0.1.10


docker load -i wolin-ai-0.1.10.tar


docker run -p 8000:8000 --env-file .env -d -v ai_upload_volume:/app/uploads --name wolin-ai-0110 wolin-ai:0.1.10
docker run --name wolin-ai -p 8000:8000 --env-file .env --restart unless-stopped wolin-ai:0.1.10
```


  docker run -d \
  --name minio \
  --restart=unless-stopped \
  -p 9000:9000 \
  -p 9001:9001 \
  -e MINIO_ROOT_USER="xxx" \
  -e MINIO_ROOT_PASSWORD="xxxAr!" \
  -v minio_data:/data \
  minio/minio \
    server /data --address "0.0.0.0:9000" --console-address "0.0.0.0:9001"
  

uvicorn Wolin.main:app --host 0.0.0.0 --port 8001

pip freeze > requirements.txt
