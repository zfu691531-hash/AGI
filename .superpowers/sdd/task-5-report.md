# Task 5 Report: Pin Agent Recipes in Chat Runtime

## Status

Implemented and verified.

## Changes

- Added `ChatRequest.agent_id` validation.
- Added `AgentRequestRuntime` and immutable `ResolvedAgent` request state.
- Pinned Registry snapshots and published Agent versions once per sync/stream request.
- Resolved fixed prompt/skill version IDs through the pinned Registry snapshot.
- Rejected unpublished Agents and component versions absent from the pinned snapshot.
- Applied system messages in the order safety rule, Agent personality, then fixed Registry prompt.
- Restricted routed Skills to the active Agent's fixed Skill components.
- Added identical Agent trace fields to saved runtime JSON and stream start/end payloads.
- Moved the shared `agent_runtime` singleton to `AGI.agents.runtime` so API publishing and chat consume the same runtime without an API/service import cycle.

## TDD Evidence

- RED: `AGI/tests/test_agent_chat_runtime.py` initially failed collection with `ModuleNotFoundError: No module named 'AGI.services.agent_runtime'`.
- GREEN: the focused Agent runtime suite passed after the minimal implementation.
- Regression: the required suite passed with 23 tests.
- Broader regression: all `AGI/tests` passed with 297 tests and 16 subtests.

All test commands used `OPENAI_API_KEY=test .venv/bin/python` and mocked/local test doubles; no real provider or external service was invoked.

## Concerns

- The shared singleton required two minimal files beyond the brief's original commit list: `AGI/agents/runtime.py` and `AGI/api/agent_router.py`. This avoids the circular import caused by importing an API module from `chat_service`.
- Existing direct Sophie actions remain handled by `SophieRequestOrchestrator`; the Agent Skill allow-list applies to the existing `SkillRouter`/`SkillExecutor` path.

## Review Follow-up

- Public synchronous chat now maps `agent_not_published` and `component_version_missing` to HTTP 422 with a stable detail value; unrelated failures retain the existing 502 mapping.
- Streaming Agent resolution failures now emit one structured SSE `error` event and end cleanly.
- Sync and stream integration tests call the real `AGIChatService` methods with provider/store boundaries replaced by local test doubles. They verify one Agent pin and one Registry pin per request, final provider system-message order, and identical Agent trace values across response events and persisted runtime JSON.
- Sync and stream share `_pin_request_runtime`; `apply_to_messages` no longer accepts an unused Registry snapshot.
- A second review found obsolete constructor-level Registry pinning that the initial integration fixture bypassed. The fixture now runs normal `AGIChatService()` construction with patched dependencies, and the unused `self.registry_snapshot`/`self.registry_trace` state is removed so the complete sync and stream lifecycle pins the Registry exactly once.
