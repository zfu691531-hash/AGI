# Sophie 桌面助手 MVP 实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在现有 AGI 工作台基础上交付 Sophie 第一版：自动区分桌面动作、天气、新闻和普通聊天，并最终通过“嘿，苏菲”唤醒后执行语音命令。

**Architecture:** 保留现有 `AGI` 入口作为迁移兼容层，新功能写入 `Sophie` 包。`SophieRequestRouter` 只负责分类和结构化，`DesktopPermissionPolicy` 只负责授权，`MacOSDesktopExecutor` 只接收类型化动作；天气和新闻是受限联网能力，普通聊天固定走本地 Ollama `qwen3:8b`。现有 `/agi/chat` 和流式接口保持兼容，由 `AGIChatService` 接入 Sophie 编排层。

**Tech Stack:** Python 3.11、FastAPI、Pydantic、unittest、Ollama/OpenAI-compatible、Open-Meteo、React 19、TypeScript、Vite、macOS `open`/`osascript`、后续 `ffmpeg` + `whisper.cpp`。

## Global Constraints

- 产品名统一为 `Sophie`，中文名统一为“苏菲”，唤醒词固定为“嘿，苏菲”。
- 用户界面不显示模型选择器或联网开关。
- 普通聊天固定使用本地 `qwen3:8b`；本轮不调用云端 LLM。
- 只有天气和新闻能力可以自动访问公网。
- 不实现长期记忆、密码、视觉控制、任意鼠标键盘操作或任意 Shell。
- 桌面执行器只接受类型化动作，用户输入不得拼接为 Shell 命令。
- 路径操作限定在当前用户 Home、Desktop、Documents、Downloads 下。
- 保留现有未提交代码，不做无关重构；`AGI` 到 `Sophie` 采用兼容迁移，不一次性批量重命名所有模块。

---

## 文件结构

- `Sophie/desktop/contracts.py`：动作、路由和执行结果数据结构。
- `Sophie/desktop/router.py`：中文桌面命令和顶层请求分类。
- `Sophie/desktop/policy.py`：应用白名单和路径权限判断。
- `Sophie/desktop/executor.py`：macOS 应用、浏览器、文件和目录执行。
- `Sophie/providers/weather_provider.py`：Open-Meteo 地理编码和天气数据。
- `Sophie/services/request_orchestrator.py`：桌面动作和天气的直接回答编排。
- `Sophie/runtime/wake_listener.py`：本地唤醒词、命令录音、ASR 和 API 调用循环。
- `Sophie/api/router.py`：Sophie 状态、文本命令、唤醒事件接口。
- `AGI/services/chat_service.py`：接入 Sophie 编排，普通聊天固定本地模型，新闻自动联网。
- `AGI/api/router.py`、`AGI/main.py`：挂载 Sophie 路由并更新产品标识。
- `AGI/frontend/react/src/*`：更新 Sophie 品牌、移除模型/联网选择、展示自动路由状态。

### Task 1: 类型化动作、请求分类和权限策略

**Files:**
- Create: `Sophie/__init__.py`
- Create: `Sophie/desktop/__init__.py`
- Create: `Sophie/desktop/contracts.py`
- Create: `Sophie/desktop/router.py`
- Create: `Sophie/desktop/policy.py`
- Test: `AGI/tests/test_sophie_request_router.py`
- Test: `AGI/tests/test_sophie_desktop_policy.py`

**Interfaces:**
- Produces: `RequestKind`, `DesktopActionType`, `DesktopAction`, `RouteDecision`, `ExecutionResult`。
- Produces: `SophieRequestRouter.route(text: str) -> RouteDecision`。
- Produces: `DesktopPermissionPolicy.validate(action: DesktopAction) -> DesktopAction`，拒绝时抛出 `PermissionError` 或 `ValueError`。

- [ ] **Step 1: 写路由和权限失败测试**

```python
def test_routes_open_wechat_as_desktop_action():
    decision = SophieRequestRouter().route("打开微信")
    self.assertEqual(decision.kind, RequestKind.DESKTOP_ACTION)
    self.assertEqual(decision.action.action_type, DesktopActionType.OPEN_APP)
    self.assertEqual(decision.action.target, "com.tencent.xinWeChat")

def test_routes_weather_news_and_general_chat():
    router = SophieRequestRouter()
    self.assertEqual(router.route("今天上海天气怎么样").kind, RequestKind.WEATHER)
    self.assertEqual(router.route("今天有什么新闻").kind, RequestKind.NEWS)
    self.assertEqual(router.route("陪我聊几句").kind, RequestKind.CHAT)

def test_rejects_create_directory_outside_home():
    action = DesktopAction(DesktopActionType.CREATE_DIRECTORY, "/etc/sophie")
    with self.assertRaises(PermissionError):
        DesktopPermissionPolicy(home=Path("/Users/test")).validate(action)
```

- [ ] **Step 2: 运行测试并确认失败**

Run: `.venv/bin/python -m unittest AGI.tests.test_sophie_request_router AGI.tests.test_sophie_desktop_policy -v`

Expected: `ModuleNotFoundError: No module named 'Sophie'`。

- [ ] **Step 3: 实现最小类型、路由和权限策略**

```python
class RequestKind(str, Enum):
    DESKTOP_ACTION = "desktop_action"
    WEATHER = "weather"
    NEWS = "news"
    CHAT = "chat"

@dataclass(frozen=True)
class DesktopAction:
    action_type: DesktopActionType
    target: str = ""

@dataclass(frozen=True)
class RouteDecision:
    kind: RequestKind
    action: DesktopAction | None = None
    location: str | None = None
```

路由必须显式处理微信、浏览器、Finder 常用目录、`打开文件/目录`、`创建文件夹`、天气、新闻；未命中时返回 `CHAT`。路径通过 `Path.expanduser().resolve(strict=False)` 规范化，创建目录只允许四个批准根目录。

- [ ] **Step 4: 运行测试确认通过**

Run: `.venv/bin/python -m unittest AGI.tests.test_sophie_request_router AGI.tests.test_sophie_desktop_policy -v`

Expected: 全部 `OK`。

### Task 2: macOS 桌面执行器

**Files:**
- Create: `Sophie/desktop/executor.py`
- Test: `AGI/tests/test_sophie_desktop_executor.py`

**Interfaces:**
- Consumes: `DesktopAction`、`DesktopPermissionPolicy.validate()`。
- Produces: `MacOSDesktopExecutor.execute(action: DesktopAction) -> ExecutionResult`。

- [ ] **Step 1: 用注入式 runner 和 filesystem 写失败测试**

```python
def test_open_app_uses_fixed_bundle_identifier():
    calls = []
    executor = MacOSDesktopExecutor(runner=lambda argv: calls.append(argv))
    result = executor.execute(DesktopAction(DesktopActionType.OPEN_APP, "com.tencent.xinWeChat"))
    self.assertTrue(result.success)
    self.assertEqual(calls, [["open", "-b", "com.tencent.xinWeChat"]])

def test_create_directory_uses_path_api(tmp_path):
    target = tmp_path / "Sophie 测试"
    result = MacOSDesktopExecutor(policy=allow_tmp(tmp_path)).execute(
        DesktopAction(DesktopActionType.CREATE_DIRECTORY, str(target))
    )
    self.assertTrue(target.is_dir())
```

- [ ] **Step 2: 运行测试并确认失败**

Run: `.venv/bin/python -m unittest AGI.tests.test_sophie_desktop_executor -v`

Expected: `ModuleNotFoundError` 或 `ImportError`。

- [ ] **Step 3: 实现固定参数执行器**

```python
def execute(self, action: DesktopAction) -> ExecutionResult:
    action = self.policy.validate(action)
    if action.action_type is DesktopActionType.OPEN_APP:
        self.runner(["open", "-b", action.target])
    elif action.action_type is DesktopActionType.OPEN_BROWSER:
        self.runner(["open", "https://www.google.com"])
    elif action.action_type is DesktopActionType.OPEN_PATH:
        self.runner(["open", action.target])
    elif action.action_type is DesktopActionType.CREATE_DIRECTORY:
        Path(action.target).mkdir(parents=False, exist_ok=True)
    return ExecutionResult(success=True, action=action, message="操作已完成")
```

`runner` 默认使用 `subprocess.run(argv, check=True, capture_output=True, text=True)`，只接收参数数组；错误结果必须脱敏。

- [ ] **Step 4: 运行执行器测试确认通过**

Run: `.venv/bin/python -m unittest AGI.tests.test_sophie_desktop_executor -v`

Expected: 全部 `OK`。

### Task 3: 天气 Provider 与天气 Skill

**Files:**
- Create: `Sophie/providers/__init__.py`
- Create: `Sophie/providers/weather_provider.py`
- Create: `AGI/skills/builtin/weather_skill.py`
- Modify: `AGI/skills/builtin/__init__.py`
- Modify: `AGI/skills/defaults.py`
- Modify: `AGI/config.py`
- Modify: `.env.template`
- Test: `AGI/tests/test_weather_provider.py`
- Test: `AGI/tests/test_weather_skill.py`

**Interfaces:**
- Produces: `OpenMeteoWeatherProvider.get_weather(location: str) -> WeatherReport`。
- Produces: `WeatherSkill.run(context: SkillContext) -> SkillResult`。

- [ ] **Step 1: 写地理编码、天气格式和缺少城市失败测试**

```python
def test_weather_provider_resolves_city_and_returns_report():
    provider = OpenMeteoWeatherProvider(http_get=fake_http_get)
    report = provider.get_weather("上海")
    self.assertEqual(report.location, "上海")
    self.assertEqual(report.temperature_c, 26.0)

def test_weather_skill_uses_default_city():
    skill = WeatherSkill(provider=FakeWeatherProvider(), default_city="上海")
    result = skill.run(SkillContext(user_id="u", session_uuid=None, user_input="今天天气怎么样"))
    self.assertIn("上海", result.content)
```

- [ ] **Step 2: 运行测试并确认失败**

Run: `.venv/bin/python -m unittest AGI.tests.test_weather_provider AGI.tests.test_weather_skill -v`

Expected: 天气模块导入失败。

- [ ] **Step 3: 实现 Open-Meteo Provider 和 Skill**

Provider 使用 `requests.get(..., timeout=agi_settings.weather_timeout_seconds)` 注入式封装，先调用 geocoding，再调用 forecast；天气码映射为简短中文。Skill 的 `requires_online=True`，关键词包含“天气、气温、下雨、降温、weather”。无城市且无默认城市时返回 `success=False` 和“请告诉我想查询哪个城市”。

- [ ] **Step 4: 运行天气测试确认通过**

Run: `.venv/bin/python -m unittest AGI.tests.test_weather_provider AGI.tests.test_weather_skill -v`

Expected: 全部 `OK`。

### Task 4: Sophie 编排接入现有聊天链路

**Files:**
- Create: `Sophie/services/__init__.py`
- Create: `Sophie/services/request_orchestrator.py`
- Modify: `AGI/services/chat_service.py`
- Modify: `AGI/models/schemas.py`
- Modify: `AGI/tests/test_chat_provider_selection.py`
- Create: `AGI/tests/test_sophie_chat_orchestration.py`

**Interfaces:**
- Produces: `SophieRequestOrchestrator.handle(text: str, user_id: str, session_uuid: str | None) -> DirectResponse | None`。
- `DirectResponse` 包含 `answer`、`sources`、`skill_runs`、`desktop_action`。
- `AGIChatService._select_chat_provider()` 无需请求参数，固定创建 `local/qwen3:8b`。

- [ ] **Step 1: 写桌面直达、天气直达、新闻自动联网和本地聊天测试**

```python
def test_desktop_action_returns_direct_response_without_llm():
    response = orchestrator.handle("打开微信", "u", None)
    self.assertEqual(response.desktop_action["target"], "com.tencent.xinWeChat")

def test_news_intent_enables_online_skill_automatically():
    self.assertTrue(orchestrator.route("今天有什么新闻").requires_online)

def test_chat_provider_is_always_local_qwen3_8b():
    provider = service._select_chat_provider()
    self.assertEqual(provider.model_name, "qwen3:8b")
```

- [ ] **Step 2: 运行测试并确认失败**

Run: `.venv/bin/python -m unittest AGI.tests.test_sophie_chat_orchestration AGI.tests.test_chat_provider_selection -v`

Expected: 编排接口不存在或旧 provider 选择断言失败。

- [ ] **Step 3: 最小接入同步和流式聊天**

同步和流式入口都先获取路由决策。桌面和天气返回确定性答案；新闻将 `is_online_search` 解析为 `True` 后复用 `news_research`；普通聊天使用本地 provider。保留现有消息保存和 SSE 事件形状。`provider_name` 和 `is_online_search` 暂时保留为兼容字段，但后端忽略用户选择。

- [ ] **Step 4: 运行编排与聊天相关测试**

Run: `.venv/bin/python -m unittest AGI.tests.test_sophie_chat_orchestration AGI.tests.test_chat_provider_selection AGI.tests.test_chat_skill_integration AGI.tests.test_news_research_skill -v`

Expected: 全部 `OK`。

### Task 5: Sophie API、能力状态和产品命名

**Files:**
- Create: `Sophie/api/__init__.py`
- Create: `Sophie/api/router.py`
- Modify: `AGI/api/router.py`
- Modify: `AGI/main.py`
- Modify: `AGI/services/capability_service.py`
- Test: `AGI/tests/test_sophie_api.py`
- Test: `AGI/tests/test_capability_service.py`

**Interfaces:**
- Produces: `GET /sophie/health`、`POST /sophie/commands`、`POST /sophie/wake`。
- `POST /sophie/commands` 输入 `{ "text": str }`，输出统一结果；`/agi/chat` 保持兼容。

- [ ] **Step 1: 写 API 和能力状态失败测试**

```python
def test_sophie_health_uses_product_name(client):
    response = client.get("/sophie/health")
    self.assertEqual(response.json()["module"], "Sophie")

def test_capabilities_include_desktop_and_weather():
    data = build_capabilities()
    self.assertIn("desktop", data)
    self.assertIn("weather", data)
```

- [ ] **Step 2: 运行测试确认失败**

Run: `.venv/bin/python -m unittest AGI.tests.test_sophie_api AGI.tests.test_capability_service -v`

Expected: 路由或能力键不存在。

- [ ] **Step 3: 挂载 Sophie 路由并更新 FastAPI 标题**

`AGI/main.py` 标题改为 `Sophie Desktop Assistant`；保留 `/agi` 兼容路由并新增 `/sophie`。命令 API 调用同一个 orchestrator，不复制执行逻辑。

- [ ] **Step 4: 运行 API 测试确认通过**

Run: `.venv/bin/python -m unittest AGI.tests.test_sophie_api AGI.tests.test_capability_service -v`

Expected: 全部 `OK`。

### Task 6: Sophie 前端工作台

**Files:**
- Modify: `AGI/frontend/react/package.json`
- Modify: `AGI/frontend/react/index.html`
- Modify: `AGI/frontend/react/src/App.tsx`
- Modify: `AGI/frontend/react/src/components/VoiceControls.tsx`
- Modify: `AGI/frontend/react/src/api/client.ts`
- Modify: `AGI/frontend/react/src/types/index.ts`
- Modify: `AGI/frontend/react/src/index.css`

**Interfaces:**
- Consumes: 现有 `/agi/chat/stream`、新增 Sophie 能力状态。
- Produces: 不含 provider/联网选择器的 Sophie UI；显示“自动调度”、语音状态、来源和停止控制。

- [ ] **Step 1: 修改前端类型，移除发送 provider 和联网选择**

```ts
export interface StreamChatRequest {
  message: string;
  session_uuid?: string;
  is_thinking?: boolean;
  enable_voice_reply?: boolean;
  voice?: string;
}
```

- [ ] **Step 2: 更新产品名和工具栏**

删除 `providerName`、`onlineSearch` 状态和对应控件；标题、登录页、空状态统一使用 Sophie/苏菲。工具栏保留聊天、绘画、思考、语音回复，并以非交互状态显示“自动调度”。

- [ ] **Step 3: 构建前端并修复类型错误**

Run: `pnpm build`（在 `AGI/frontend/react`）

Expected: `tsc -b && vite build` 成功。

### Task 7: 本地语音命令与“嘿，苏菲”唤醒运行时

**Files:**
- Create: `Sophie/runtime/__init__.py`
- Create: `Sophie/runtime/wake_listener.py`
- Modify: `AGI/api/voice_router.py`
- Modify: `AGI/config.py`
- Modify: `.env.template`
- Create: `AGI/tests/test_sophie_wake_listener.py`

**Interfaces:**
- Produces: `WakeListener.process_transcript(text: str) -> WakeEvent | CommandEvent | None`。
- Produces: `python -m Sophie.runtime.wake_listener` 本地守护进程。

- [ ] **Step 1: 写无音频依赖的状态机失败测试**

```python
def test_wake_phrase_enters_command_mode():
    listener = WakeListener(command_sender=fake_sender, window_activator=fake_activate)
    event = listener.process_transcript("嘿，苏菲")
    self.assertEqual(event.state, WakeState.AWAKE)

def test_command_after_wake_is_sent_to_sophie():
    listener.process_transcript("嘿，苏菲")
    listener.process_transcript("打开微信")
    self.assertEqual(sent, ["打开微信"])
```

- [ ] **Step 2: 运行状态机测试确认失败**

Run: `.venv/bin/python -m unittest AGI.tests.test_sophie_wake_listener -v`

Expected: 唤醒模块不存在。

- [ ] **Step 3: 实现可注入转写源的唤醒状态机**

状态为 `LISTENING_WAKE -> AWAKE -> LISTENING_COMMAND -> PROCESSING -> LISTENING_WAKE`。唤醒时通过固定 AppleScript 激活浏览器并打开 Sophie URL；命令通过认证后的本地 API 发送。状态机测试不调用麦克风、不启动应用。

- [ ] **Step 4: 安装并探测本地音频依赖**

Run: `brew install ffmpeg whisper-cpp`

Expected: `ffmpeg` 和 `whisper-cli` 可执行。

Run:

```bash
mkdir -p "$HOME/.cache/sophie/models"
curl -L --fail --output "$HOME/.cache/sophie/models/ggml-base.bin" \
  "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.bin"
```

Expected: `$HOME/.cache/sophie/models/ggml-base.bin` 存在。配置 `AGI_VOICE_ASR_MODEL_PATH` 指向该文件；模型文件不提交 Git。

- [ ] **Step 5: 接入 ffmpeg 录音和 whisper.cpp 转写适配器**

使用参数数组启动子进程，录音临时文件权限设为当前用户可读写，转写后立即删除。无麦克风权限或模型文件缺失时，守护进程输出明确状态并保持文本功能可用。

- [ ] **Step 6: 运行唤醒测试和手工验收**

Run: `.venv/bin/python -m unittest AGI.tests.test_sophie_wake_listener AGI.tests.test_voice_service -v`

Expected: 全部 `OK`。手工说“嘿，苏菲”后页面前置，再说“打开微信”触发类型化桌面动作。

### Task 8: 全量验证与运行交付

**Files:**
- Modify: `README.md`
- Modify: `.env.template`

**Interfaces:**
- Produces: Sophie 本地启动、配置和验收说明。

- [ ] **Step 1: 运行后端全量测试**

Run: `.venv/bin/python -m unittest discover -s AGI/tests -v`

Expected: 全部测试 `OK`。

- [ ] **Step 2: 运行前端生产构建**

Run: `pnpm build`（在 `AGI/frontend/react`）

Expected: 构建成功。

- [ ] **Step 3: 验证 Ollama 和本地模型**

Run: `ollama list`

Expected: 列表包含 `qwen3:8b`。

- [ ] **Step 4: 启动后端和前端**

Run: `.venv/bin/python -m uvicorn AGI.main:app --host 127.0.0.1 --port 8020`

Run: `pnpm dev --host 127.0.0.1 --port 3020`

Expected: 后端和前端都保持运行，Sophie 页面可访问。

- [ ] **Step 5: 手工检查五条核心路径**

验证文本和语音的“打开微信”“打开浏览器”“创建文件夹”“上海天气”“今日新闻”，再验证普通聊天来自本地模型；记录尚未配置的系统权限或模型依赖。
