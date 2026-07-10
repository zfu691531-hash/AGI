# Sophie Desktop Assistant MVP Design

## Goal

Build the first usable loop for Sophie, a macOS personal computer assistant. After the user launches Sophie, saying "嘿，苏菲" brings the main window to the foreground. The user can then ask Sophie to open WeChat, open the default browser, open an existing file or folder, create a new folder, answer a general chat question, report current weather, or summarize current news. Sophie routes the request, executes supported computer actions locally, fetches current information when required, and reports the result in text and optionally local speech.

This MVP proves the wake, understand, route, authorize, execute or answer, and respond loop before adding general UI automation, credentials, visual control, memory, or autonomous multi-step tasks.

## Product Identity

- Product name: Sophie
- Chinese name: 苏菲
- Default wake phrase: 嘿，苏菲
- Runtime mode: local-first macOS desktop assistant
- Existing `AGI` package: renamed to `Sophie` during implementation, with temporary compatibility imports only where required to keep tests and existing entry points working during the migration

## User Experience

1. The user launches Sophie from the desktop or terminal.
2. Sophie runs in the foreground with its main window available and starts a local microphone listener.
3. While the window is hidden or behind other applications, the user says "嘿，苏菲".
4. Sophie recognizes the wake phrase locally and brings its main window to the foreground.
5. Sophie enters a short command-listening state and shows a clear listening indicator.
6. The user says one of the supported commands, for example:
   - "打开微信"
   - "打开浏览器"
   - "打开下载目录"
   - "打开文件 `/Users/zf/Documents/example.txt`"
   - "在桌面创建一个叫工作资料的文件夹"
   - "今天上海天气怎么样"
   - "今天有什么重要新闻"
   - "陪我聊几句"
7. Sophie classifies the request locally. Desktop actions are validated and executed through the macOS tool layer. Weather and news requests automatically fetch current information. General chat uses the local Qwen model.
8. Sophie displays the result and speaks it when local TTS is available.
9. Sophie returns to wake-word listening after completion or timeout.

## Scope

### Included

- Local wake phrase detection for "嘿，苏菲".
- Local speech-to-text through the existing voice provider contract.
- Bringing the Sophie desktop window to the foreground after wake.
- Opening allowlisted applications by friendly Chinese or English aliases.
- Opening the default browser.
- Opening an existing local file or directory.
- Creating one local directory at an explicit or safely resolved location.
- General chatbot responses through the locally installed Qwen3 8B model.
- Automatic online routing for weather and news without a user-facing online toggle.
- Current weather lookup by an explicit city or a configured default city.
- Current news retrieval through the existing RSS/public-source news provider, including source links.
- Local command classification using deterministic parsing first, with a local model fallback only for phrasing that deterministic parsing cannot resolve.
- A backend action API, execution audit record, capability status, and user-visible result.
- Text-command fallback in the Sophie interface so every desktop action can be tested without a microphone.

### Excluded

- Password storage and account login.
- Cloud-model routing or automatic escalation to a stronger remote model.
- Long-term memory extraction, recall, graph memory, and personal-profile learning.
- Arbitrary shell commands.
- General mouse movement, visual clicking, keyboard automation, or screen understanding.
- Camera and hand-gesture control.
- Sending messages, deleting files, moving files, purchases, security-setting changes, or other high-risk actions.
- Autonomous multi-step plans.
- OpenClaw or Hermes as the primary runtime. Their adapters are deferred until the local execution boundary is proven.
- PostgreSQL, pgvector, and Apache AGE migration. The storage migration is a separate implementation slice so it cannot block the wake-and-action MVP.

## Architecture

```text
Sophie React Window
        |
        v
Sophie FastAPI Application
        |
        +--> Wake Runtime ----> local wake model ----> foreground window event
        |
        +--> Voice Service ---> local ASR provider
        |
        +--> Command Router ---> deterministic intent parser
        |                         local LLM fallback
        |
        +--> Chat Service ------> local Qwen3 8B
        |
        +--> Realtime Skills ---> weather provider / news provider
        |
        +--> Permission Policy -> allow/deny/confirm decision
        |
        +--> macOS Executor ----> NSWorkspace/open/osascript/file API
        |
        +--> Action Audit ------> structured local records
```

The command router decides what the user asked for. It never performs the action. The permission policy decides whether the normalized action is allowed. The macOS executor accepts only typed action objects and does not accept free-form shell text. The same router distinguishes desktop actions, weather, news, and general conversation. Network access is selected by the router and skill requirements, not by a user-facing model or online-search selector.

## Components

### Wake Runtime

The wake runtime owns microphone frames, wake-model lifecycle, confidence thresholds, cooldown, and wake events. Detection remains fully local. The initial adapter may use a custom openWakeWord-compatible model when a reliable Chinese wake model is available. The runtime contract remains engine-neutral so a Core ML or another macOS-native detector can replace it without changing the application layer.

The wake runtime must expose explicit states: unavailable, idle, listening for wake phrase, awake, listening for command, processing, and error.

### Window Bridge

The browser-based React development UI cannot bring itself forward reliably from a background daemon. The MVP therefore introduces a small macOS host or bridge responsible for activating the Sophie process and opening or focusing the main URL/window. Development mode may invoke the bridge through a local endpoint; the final desktop package will own the bridge directly.

### Voice Service

The existing local ASR abstraction remains the speech transcription boundary. The MVP adds microphone audio ingestion instead of requiring the caller to provide a filesystem path. Temporary audio files are private, short-lived, and removed after transcription.

TTS is optional for action execution but should be used when the local TTS provider is configured. A visible result is always returned even when TTS is unavailable.

### Command Router

The first parser recognizes a deliberately small grammar:

- `open_app(app_alias)`
- `open_browser()`
- `open_path(path_or_known_location)`
- `create_directory(parent, name)`

Known locations include Desktop, Documents, Downloads, and the user's home directory. Application aliases are configured locally and resolve to bundle identifiers where possible.

Deterministic patterns handle the common Chinese commands. If no pattern matches, the local Qwen model may convert the utterance into the same typed action schema. Invalid, unsupported, or ambiguous output is rejected rather than executed.

The top-level request categories are:

- `desktop_action`: send a typed action through policy and the macOS executor.
- `weather_query`: resolve a location and invoke the weather skill.
- `news_query`: invoke the news skill and preserve source links.
- `general_chat`: invoke the local chat provider without online search.

Explicit realtime intent such as weather, news, current events, or "today" may enable the required network skill automatically. It does not grant general network access to desktop tools.

### General Chat

General conversation uses the existing Base-backed local OpenAI-compatible provider and the installed `qwen3:8b` Ollama model. The provider choice is internal; the interface does not display a Local/Qwen selector. If the local model is unavailable, Sophie reports that chat is unavailable while keeping deterministic desktop actions usable.

Conversation history may remain available for the active session, but this MVP does not extract, persist, or recall long-term personal memories.

### Weather Skill

The weather skill uses Open-Meteo geocoding and forecast APIs. It accepts an explicit city in the utterance. When no city is present, it uses a default city stored as an ordinary Sophie setting; if no default exists, Sophie asks for a city instead of guessing the user's location.

The response includes location, current condition, temperature, apparent temperature, precipitation probability when available, and a concise near-term forecast. Provider failures produce an explicit unavailable response and never fall back to invented weather.

### News Skill

The MVP reuses the existing RSS/public-source news provider and `news_research` skill. News intent automatically enables this skill without requiring the current frontend toggle. Answers are grounded in retrieved entries and retain title, source, publication time when available, and URL. When retrieval fails or returns no current entries, Sophie says so and does not answer from stale model knowledge.

### Permission Policy

MVP actions are classified as follows:

- Allow automatically: open an allowlisted application, open the default browser, open an existing readable path.
- Allow with path validation: create one directory under Home, Desktop, Documents, or Downloads.
- Deny: paths outside the user's home, hidden system locations, path traversal, shell syntax, overwriting an existing non-directory item, or every action not in the typed schema.

The policy runs after routing and before execution. The executor also repeats critical path checks so bypassing the router cannot bypass safety.

### macOS Executor

The executor uses structured platform APIs and fixed command templates:

- Prefer bundle identifiers and macOS workspace APIs for applications.
- Use the system default browser rather than assuming a browser name.
- Resolve and canonicalize paths before access.
- Use filesystem APIs for directory creation.
- Never concatenate user text into a shell command.

Each result contains action type, target, success status, duration, and a user-facing message. Raw secrets, full environment data, and unrelated filesystem metadata are never logged.

### Sophie Interface

The first interface keeps the existing workbench functional while replacing AGI branding with Sophie. It adds:

- Current runtime state.
- Wake and microphone availability.
- Last recognized command.
- Last desktop action and result.
- Text input for testing the same command route.
- A compact permission/capability view.
- A prominent stop control that cancels listening and pending actions.
- A default-city setting used only for weather lookup.
- Source links for news and other realtime results.

There is no model-provider selector or online-search toggle. Routing is an internal responsibility.

## Data Flow

```text
microphone frames
  -> wake detector
  -> wake event
  -> foreground Sophie window
  -> command audio capture
  -> local ASR transcript
  -> request router
      -> desktop action -> permission decision -> macOS executor -> audit event
      -> weather -> location resolution -> online weather provider
      -> news -> online RSS/public-source provider
      -> general chat -> local Qwen3 8B
  -> UI result and optional local TTS
```

Text commands enter at the command-router step and otherwise follow the identical path.

## Error Handling

- Missing microphone permission: show a direct capability error and keep text commands usable.
- Wake model unavailable: disable wake listening without disabling manual use.
- ASR timeout or empty transcript: return to wake listening and show a retry message.
- Unknown application alias: do not guess; show the unresolved app name.
- Missing weather location: ask the user for a city or direct them to set a default city.
- Weather provider unavailable: state that current weather could not be retrieved and do not fabricate values.
- News provider unavailable or empty: state that current sources could not be retrieved and do not summarize stale model knowledge as current news.
- Local chat provider unavailable: keep desktop actions usable and show a chat capability error.
- Ambiguous file path: do not scan the entire disk; ask for a more specific path.
- Existing directory: report that it already exists and treat the operation as non-destructive success.
- Executor failure: return the platform error in sanitized form and record the action as failed.
- Stop request: cancel audio capture and queued execution before accepting another command.

## Security Rules

- Wake detection, ASR, general chat, command routing, and action execution are local in this MVP.
- Only realtime weather and news skills receive automatic outbound network access.
- No microphone recording is retained after transcription.
- No free-form command reaches a shell.
- Only typed, validated actions reach the executor.
- File creation is restricted to approved directories under the current user's home.
- Unsupported requests fail closed.
- Every attempted action produces an audit event.
- Credentials and Keychain access are not part of this slice.

## Testing

### Unit Tests

- Chinese command patterns normalize to the expected typed actions.
- Unsupported and ambiguous commands are rejected.
- App aliases resolve to stable bundle identifiers or configured names.
- Paths are canonicalized and restricted to approved roots.
- Directory creation is idempotent.
- Shell metacharacters remain plain data and cannot become commands.
- Permission decisions cover allow and deny cases.
- Weather intent resolves explicit and configured-default cities correctly.
- News and weather intent automatically enable only the required online skill.
- General chat selects the local provider and does not enable network search.

### Integration Tests

- A fake wake adapter emits a wake event and requests window activation.
- A fake ASR transcript travels through routing, policy, and executor.
- Fake macOS executors verify open-app, open-browser, open-path, and create-directory calls without changing the developer machine.
- Fake weather and news providers verify grounded responses and unavailable states without live network calls.
- A fake local chat provider verifies that ordinary conversation bypasses the desktop executor.
- API and streaming events expose runtime and action state consistently.

### Manual macOS Acceptance

- With Sophie behind another window, saying "嘿，苏菲" foregrounds Sophie.
- Saying "打开微信" launches or foregrounds WeChat.
- Saying "打开浏览器" launches the configured default browser.
- Saying "打开下载目录" opens Downloads in Finder.
- Saying "在桌面创建一个叫 Sophie 测试的文件夹" creates exactly that directory.
- Saying "今天上海天气怎么样" returns current Shanghai weather from the configured provider.
- With a configured default city, saying "今天天气怎么样" uses that city.
- Saying "今天有什么重要新闻" returns current entries with visible source links.
- Saying "陪我聊几句" produces a response from the local Qwen3 8B model.
- Denied and ambiguous commands do not perform an action.
- The stop control immediately stops command listening.

## Rename Strategy

The product and UI become Sophie immediately. Python imports migrate from `AGI` to `Sophie` in controlled batches because the existing module contains substantial uncommitted work. During the transition, a thin compatibility package may preserve old imports. New desktop-assistant code is written under the Sophie namespace, and compatibility code is removed after all internal imports and tests have migrated.

## Delivery Sequence

1. Establish Sophie naming, top-level request categories, and typed desktop-action contracts.
2. Implement deterministic request routing and permission policy with tests.
3. Implement the macOS executor with fake integration tests and manual app/path checks.
4. Add weather and news skills with automatic network arbitration.
5. Connect general conversation to the local Qwen3 8B provider.
6. Add the unified text-command API and interface state.
7. Add microphone ingestion and local ASR command capture.
8. Add the wake runtime and window bridge for "嘿，苏菲".
9. Run backend, frontend, provider, and manual macOS acceptance checks.

## Success Criteria

- The main Sophie interface can be foregrounded by the local wake event.
- The four MVP action types work from both text and voice input.
- General chat works through the local Qwen3 8B model without a provider selector.
- Weather and news requests automatically retrieve current information and clearly report source failures.
- News answers expose source links.
- The local path policy blocks access outside approved roots.
- No cloud LLM API is required for the MVP loop; outbound requests are limited to realtime weather and news providers.
- No model receives credentials or unrestricted shell access.
- Existing AGI/Sophie backend tests and the frontend production build continue to pass during the rename.
