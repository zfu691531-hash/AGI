# Phase 1 Final Fixes Report

Date: 2026-07-12

## Scope and design choices

- Startup recovery reads only profiles marked `published` with a valid `current_version_id`, validates the immutable `AgentVersion`, and loads the process-global `agent_runtime`. Invalid entries are warned and skipped; published drafts without a runnable version are omitted from the published catalog.
- Agent publication records the auditable mapping `component_id -> version_id`, while retaining prompt/skill version reference tuples. Each Agent request resolves immutable `RegistryComponentVersion` rows by version id and constructs a request-local Registry snapshot, so the current Registry snapshot cannot alter a published Agent.
- Publish locks are held in a module-level per-Agent lock table shared by all `AgentService` instances in the process. This is deliberately a single-process guarantee; multi-process or multi-host deployment still requires a database/distributed serialization mechanism.
- Agent prompt assembly is centralized as locked system safety, Agent personality, then historical Registry/stage prompts. Cloud-search safety is merged into the leading locked safety message.
- Phase 1 has no Agent Tool binding. Weather and desktop direct routes therefore stop with `agent_capability_not_allowed`; default Sophie and read-only system status retain existing behavior.
- Provider failures persist route/provider/model, Agent trace, Registry trace, and stable `cloud_provider_unavailable`. SSE emits the same code and trace and does not clear the in-progress draft on failure.
- The chat route refreshes published Agents whenever it is entered and clears a selection that is no longer published.

## RED / GREEN evidence

RED cases were added first for cross-service publishing, historical component pinning, name normalization, direct capability bypass, provider failure trace, startup recovery, malicious personality ordering, and route refresh. Initial failures demonstrated instance-local locking/current-snapshot coupling, missing name normalization, bypassed direct execution, absent failure metadata, missing restart restore, and stale frontend catalog state.

GREEN focused results:

- Agent schemas/models/service/API/chat Runtime: `44 passed` before the later safety/direct/startup additions.
- Final Agent startup/chat/service focused set: `39 passed`.
- Safety-only chat Runtime after centralized safety composition: `20 passed`.
- Frontend App route refresh: `15 passed`.

## Verification commands

Backend specified suite:

```text
OPENAI_API_KEY=test DEEPSEEK_API_KEY=test DASHSCOPE_API_KEY=test PYTHONPATH=. .venv/bin/pytest -q \
  AGI/tests/test_repository_hygiene.py AGI/tests/test_agent_schemas.py AGI/tests/test_agent_models.py \
  AGI/tests/test_agent_service.py AGI/tests/test_agent_api.py AGI/tests/test_agent_startup.py \
  AGI/tests/test_agent_chat_runtime.py AGI/tests/test_registry_service.py AGI/tests/test_registry_runtime.py \
  AGI/tests/test_chat_provider_selection.py AGI/tests/test_chat_skill_integration.py
```

Final fresh result: `73 passed in 0.77s`.

Frontend:

```text
cd AGI/frontend/react && npm test -- --run && npm run build
```

Result: `24 test files passed`, `125 tests passed`; TypeScript and Vite production build succeeded (`1606 modules transformed`). Vitest emitted only the existing experimental localStorage warning.

## Files changed

- `AGI/agents/schemas.py`, `AGI/agents/service.py`
- `AGI/registry/service.py`
- `AGI/services/agent_runtime.py`, `AGI/services/chat_service.py`
- `AGI/main.py`
- `AGI/frontend/react/src/App.tsx`, `AGI/frontend/react/src/App.test.tsx`
- `AGI/tests/test_agent_service.py`, `AGI/tests/test_agent_chat_runtime.py`, `AGI/tests/test_agent_startup.py`

No memory, knowledge, Tool binding, MCP, distributed locking, or other later-phase contract was introduced.
