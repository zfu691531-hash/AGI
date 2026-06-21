# Personal Assistant App

这是正式用户端落地目录，对齐 `前端参考文件/` 中的“知伴 · AI Personal OS”五大页面设计。

## 目录

```text
personal_assistant_app/
  frontend/   React + Vite 正式用户端
  gateway/    FastAPI 个人 Agent 网关
```

## 启动

先确保已有底座服务在线：

```powershell
# memory_platform
python -m uvicorn memory_platform.interface.api:app --host 127.0.0.1 --port 8000

# commerce_agent_cluster
python -m uvicorn commerce_agent_cluster.interface.api:app --host 127.0.0.1 --port 8010
```

启动个人网关：

```powershell
$env:PYTHONPATH="D:\E-commerce cluster agent\personal_assistant_app\gateway\src"
$env:MEMORY_PLATFORM_URL="http://127.0.0.1:8000"
$env:COMMERCE_AGENT_URL="http://127.0.0.1:8010"
$env:DEEPSEEK_API_KEY="你的 key"
# 可选：$env:PERSONAL_ASSISTANT_LLM_MODEL="deepseek-chat"
# 可选：$env:PERSONAL_ASSISTANT_LLM_BASE_URL="https://api.deepseek.com"
python -m uvicorn personal_assistant_gateway.interface.api:app --host 127.0.0.1 --port 8022
```

启动正式用户端：

```powershell
cd personal_assistant_app\frontend
npm.cmd install
$env:VITE_GATEWAY_API_BASE_URL="http://127.0.0.1:8022"
npm.cmd run dev
```

打开 `http://127.0.0.1:5178`。

## 已实现能力

- 五个一级页面：知己、工作、学习、智购、我的。
- 前端对齐参考稿：深色侧栏、顶部状态、工作区卡片、Agent 状态、记忆提示和个人中心。
- 个人网关接口：
  - `POST /v1/friend/chat`
  - `POST /v1/work/generate`
  - `POST /v1/learning/ask`
  - `GET /v1/commerce/home`
  - `POST /v1/commerce/recommend`
  - `POST /v1/commerce/orders/drafts`
  - `GET /v1/profile/dashboard`
  - `GET /v1/memories`
  - `POST /v1/memories/{memory_id}/update`
  - `DELETE /v1/memories/{memory_id}`
  - `GET/PUT /v1/preferences`

## 模型路由配置

网关现在按输入类型路由模型：

- 普通文本对话：DeepSeek OpenAI-compatible Chat Completions，默认 `https://api.deepseek.com` + `deepseek-v4-flash`。
- 图片/视频多模态：阿里云百炼 DashScope OpenAI-compatible Chat Completions，默认 `https://dashscope.aliyuncs.com/compatible-mode/v1` + `qwen3-vl-plus`。
- 音频输入：先用阿里云百炼 `qwen3-asr-flash` 做 ASR，再把转写后的文本进入对话链路。

建议把真实 key 放在本机环境变量或未提交的 `.env` 中，不要写入代码：

```powershell
$env:DEEPSEEK_API_KEY="..."
$env:DASHSCOPE_API_KEY="..."
$env:PERSONAL_ASSISTANT_LLM_BASE_URL="https://api.deepseek.com"
$env:PERSONAL_ASSISTANT_LLM_MODEL="deepseek-v4-flash"
$env:PERSONAL_ASSISTANT_ALIYUN_BASE_URL="https://dashscope.aliyuncs.com/compatible-mode/v1"
$env:PERSONAL_ASSISTANT_ALIYUN_MULTIMODAL_MODEL="qwen3-vl-plus"
$env:PERSONAL_ASSISTANT_ALIYUN_ASR_MODEL="qwen3-asr-flash"
```

可单独测试：

- `POST /v1/friend/chat`：无附件时走 DeepSeek；带 `attachments` 时自动路由 ASR 或多模态。
- `POST /v1/multimodal/chat`：要求带图片/视频/音频附件。
- `POST /v1/asr/transcribe`：只做音频转写。

前端对话页支持两档语音交互：

- 轻量语音：点击底部麦克风开始录音，再点击停止；网关用 ASR 转写后进入普通对话，AI 以文字回复。
- 连续语音：点击顶部“语音对话”；系统会按句录音、静音后自动提交、AI 回复后用浏览器 TTS 朗读，朗读结束后继续听，直到手动结束。
- 上游不可用时，网关会返回产品可用的降级数据，避免前端白屏。
