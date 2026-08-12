# Hermes Runtime 接入与回滚

## 当前边界

Hermes 作为可替换的 Agent Runtime 接入，不作为普通模型 Provider，也不直接拥有 Sophie 的页面、用户数据或公开 API。Sophie 通过 `AgentRuntimePort` 调用 Hermes Runs API，并把上游 SSE 转换为 Sophie 自有的 `RunEvent`。

当前阶段支持无工具的 `shadow` 和逐动作审批的 `supervised`：

- `disabled`：继续使用现有 Legacy Runtime；
- `shadow`：允许只读并行验证，但 `/v1/toolsets` 中只要有任一工具启用就拒绝执行；
- `supervised`：只允许 Hermes 的 `computer_use` 工具集，任何额外工具集都会拒绝执行；
- `primary`：为后续显式切流保留，本阶段不切换默认聊天路径。

## 本机运行要求

- Hermes Agent 固定版本 `v2026.8.3`；
- Hermes API Server 仅监听 `127.0.0.1:8642`；
- API Server 必须配置随机 Bearer Key；
- Ollama 使用 `qwen3.5:4b-hermes`，通过 Modelfile 固定 `num_ctx 65536`；
- `agent.reasoning_effort` 设为 `none`，避免本地小模型在简单请求上产生超长思考；
- shadow 时 `platform_toolsets.api_server` 设为空数组；supervised 时只能设为 `[computer_use]`。

Hermes 本机配置位于 `~/.hermes/config.yaml` 和 `~/.hermes/.env`。密钥不得提交到仓库。

## Sophie 配置

复制 `.env.template` 中的 `SOPHIE_HERMES_*` 项到本地 `.env`：

```dotenv
SOPHIE_HERMES_RUNTIME_MODE=shadow
SOPHIE_HERMES_BASE_URL=http://127.0.0.1:8642
SOPHIE_HERMES_API_KEY=<与 Hermes API_SERVER_KEY 相同的本机密钥>
SOPHIE_HERMES_MODEL=qwen3.5:4b-hermes
SOPHIE_HERMES_TIMEOUT_SECONDS=120
```

状态探测使用 `GET /sophie/runtime/hermes`。响应只包含模式和能力，不返回 URL 或密钥。

supervised 桌面运行使用：

- `POST /sophie/runtime/hermes/runs`：提交命令并返回 Sophie SSE；
- `POST /sophie/runtime/hermes/runs/{run_id}/approval`：批准或拒绝当前动作；
- `POST /sophie/runtime/hermes/runs/{run_id}/stop`：立即停止运行。

实时语音通话可以显式开启“语音控制电脑”。LiveKit Agent 把最终转写送到上述
supervised API，并通过 `sophie.runtime` 数据通道返回桌面状态。审批只接受精确口令
普通的打开应用、聚焦窗口、滚动、导航和非敏感点击会自动执行。只有涉及隐私、凭据、
对外发送、支付、永久删除、安装或系统权限等高风险动作时，才需要说“确认允许”或
“拒绝执行”（也可点击页面按钮）；“停止任务”会调用 stop API。关闭通话
时仍在运行的桌面任务会自动停止。语音通话默认不启用电脑控制。

## 验证

```bash
hermes gateway status
curl http://127.0.0.1:8642/health
PYTHONPATH=. .venv/bin/python -m pytest -p no:cacheprovider \
  AGI/tests/test_hermes_runtime_adapter.py \
  AGI/tests/test_linked_runtime_contracts.py \
  AGI/tests/test_sophie_api.py \
  AGI/tests/test_public_api_contract.py -q
```

真实 shadow 验证前必须先检查 Hermes `/v1/toolsets`，确认全部 `enabled=false`。

## 回滚

立即回滚只需把 `SOPHIE_HERMES_RUNTIME_MODE` 改为 `disabled` 并重启 Sophie。现有聊天、API、SSE、默认模型路由和数据语义不会变化。Hermes 后台服务可另外执行 `hermes gateway stop` 停止，不需要迁移或删除 Sophie 数据。
