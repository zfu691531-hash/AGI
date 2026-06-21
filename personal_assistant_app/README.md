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
- 上游不可用时，网关会返回产品可用的降级数据，避免前端白屏。
