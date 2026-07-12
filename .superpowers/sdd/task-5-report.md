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
