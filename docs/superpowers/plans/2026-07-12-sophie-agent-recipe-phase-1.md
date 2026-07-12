# Sophie Agent Recipe Phase 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver the first usable loop in which a personal user creates, tests, publishes, selects, and chats through a versioned specialist Agent while preserving the existing Sophie frontend and Runtime behavior.

**Architecture:** Add an Agent recipe domain beside the existing component Registry. Mutable Agent drafts reference published Prompt and Skill versions; publishing creates an immutable Agent version that `AgentRuntime` pins per request. Existing chat, SSE, Registry pages, top bar, Studio panel, run records, CSS variables, and responsive patterns are extended rather than replaced.

**Tech Stack:** Python 3, FastAPI, Pydantic, MySQL through `AGIBaseDBModel`, pytest, React 19, TypeScript 5.7, Vite 6, Vitest, Testing Library, existing `index.css` design tokens.

## Global Constraints

- Phase 1 includes Agent list/create/edit/test/publish, fixed Prompt and Skill versions, manual chat selection, Runtime loading, and Trace.
- Tool, MCP, Agent memory, Agent knowledge documents, automatic Agent suggestions, document processing, and editable voice input are separate later plans.
- Runtime executes only published Agent versions; editing a draft never changes active behavior.
- The default Sophie remains available when `agent_id` is absent.
- Reuse `App`, `SophieTopbar`, `AgentWorkspace`, `AgentCenterPage`, `RegistryComponentPage`, `SophieStudio`, run-record pages, and existing navigation helpers.
- Reuse `--canvas`, `--surface`, `--ink`, `--muted`, `--line`, `--status`, `--reading`, existing card/form/button styles, and responsive breakpoints.
- Do not add a UI framework, design system, arbitrary-code Tool, workflow canvas, or parallel Runtime.
- Follow TDD: observe every focused test fail before implementation, then pass before committing.

---

## File Structure

### Backend

- `AGI/agents/schemas.py`: Agent draft, immutable version, test result, publish result, and request-scope contracts.
- `AGI/models/db/agent.py`: MySQL rows for Agent drafts, versions, and test runs.
- `AGI/agents/service.py`: draft lifecycle, component-version validation, safe test, publish, list, and rollback rules.
- `AGI/agents/runtime.py`: thread-safe immutable Agent version lookup and request pinning.
- `AGI/api/agent_router.py`: `/agi/agents` HTTP endpoints.
- `AGI/services/agent_runtime.py`: resolve the selected Agent and apply its fixed Prompt/Skill recipe to a request.
- `AGI/services/chat_service.py`: delegate Agent resolution and record Agent trace without replacing chat orchestration.
- `AGI/models/schemas.py`: add `agent_id` to chat requests.
- `AGI/db/connection.py`, `AGI/api/router.py`: register the table and router.
- `AGI/services/run_record_service.py`: expose persisted Agent trace already stored in message runtime JSON.

### Frontend

- `AGI/frontend/react/src/agent/agentTypes.ts`: Agent API types.
- `AGI/frontend/react/src/agent/agentApi.ts`: Agent CRUD/test/publish API client.
- `AGI/frontend/react/src/agent/AgentRecipeList.tsx`: Agent cards embedded in the existing Agent center.
- `AGI/frontend/react/src/agent/AgentRecipePage.tsx`: overview/personality/capability/test/publish editor using existing page patterns.
- `AGI/frontend/react/src/components/AgentSelector.tsx`: current Agent selector above the composer.
- Existing `App.tsx`, `AgentCenterPage.tsx`, `AgentWorkspace.tsx`, navigation, runtime types, run details, and `index.css`: small extensions only.

---

### Task 1: Define Agent Recipe Contracts

**Files:**
- Create: `AGI/agents/__init__.py`
- Create: `AGI/agents/schemas.py`
- Test: `AGI/tests/test_agent_schemas.py`

**Interfaces:**
- Consumes: Registry version identifiers as opaque strings.
- Produces: `AgentDraft`, `AgentVersion`, `AgentTestResult`, `AgentPublishResult`, `AgentSummary`.

- [ ] **Step 1: Write the failing schema tests**

```python
from pydantic import ValidationError
import pytest

from AGI.agents.schemas import AgentDraft, AgentVersion


def valid_draft() -> AgentDraft:
    return AgentDraft(
        agent_id="writing-agent",
        name="写作助手",
        description="帮助整理中文内容",
        avatar="sparkles",
        status="draft",
        personality={"instructions": "清晰、自然", "tone": "calm", "answer_density": "balanced"},
        model_policy={"route_preference": "auto"},
        prompt_version_ids=("prompt-version-1",),
        skill_version_ids=("skill-version-1",),
        test_cases=("把这段文字整理成摘要",),
    )


def test_agent_draft_requires_a_name_and_test_case():
    assert valid_draft().name == "写作助手"
    with pytest.raises(ValidationError):
        AgentDraft(**{**valid_draft().model_dump(), "test_cases": ()})


def test_agent_version_is_frozen():
    version = AgentVersion(
        **valid_draft().model_dump(), version_id="agent-version-1", version_number=1,
        component_versions={"prompt-version-1": "prompt-version-1", "skill-version-1": "skill-version-1"},
        published_at="2026-07-12T12:00:00+08:00",
    )
    with pytest.raises(ValidationError):
        version.name = "changed"
```

- [ ] **Step 2: Run the tests and verify import failure**

Run: `pytest -q AGI/tests/test_agent_schemas.py`

Expected: FAIL with `ModuleNotFoundError: No module named 'AGI.agents'`.

- [ ] **Step 3: Implement the contracts**

```python
# AGI/agents/schemas.py
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class AgentPersonality(BaseModel):
    instructions: str = Field(min_length=1, max_length=8000)
    tone: str = Field(default="balanced", max_length=50)
    answer_density: Literal["brief", "balanced", "detailed"] = "balanced"


class AgentModelPolicy(BaseModel):
    route_preference: Literal["auto", "local", "cloud"] = "auto"


class AgentDraft(BaseModel):
    agent_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{2,99}$")
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)
    avatar: str = Field(default="bot", max_length=50)
    status: Literal["draft", "published", "archived"] = "draft"
    personality: AgentPersonality
    model_policy: AgentModelPolicy = AgentModelPolicy()
    prompt_version_ids: tuple[str, ...] = ()
    skill_version_ids: tuple[str, ...] = ()
    test_cases: tuple[str, ...] = Field(min_length=1, max_length=20)


class AgentVersion(AgentDraft):
    model_config = ConfigDict(frozen=True)
    version_id: str
    version_number: int = Field(ge=1)
    component_versions: dict[str, str]
    published_at: str


class AgentTestResult(BaseModel):
    ok: bool
    errors: tuple[dict[str, str], ...] = ()
    checked_component_versions: tuple[str, ...] = ()


class AgentPublishResult(BaseModel):
    applied: bool
    version: AgentVersion | None = None
    error: str | None = None


class AgentSummary(BaseModel):
    agent_id: str
    name: str
    description: str
    avatar: str
    status: Literal["draft", "published", "archived"]
    current_version_id: str | None = None
```

Create an empty `AGI/agents/__init__.py`.

- [ ] **Step 4: Run focused tests**

Run: `pytest -q AGI/tests/test_agent_schemas.py`

Expected: `2 passed`.

- [ ] **Step 5: Commit**

```bash
git add AGI/agents AGI/tests/test_agent_schemas.py
git commit -m "feat: define versioned agent recipe contracts"
```

### Task 2: Persist Agent Drafts, Versions, and Tests

**Files:**
- Create: `AGI/models/db/agent.py`
- Modify: `AGI/db/connection.py`
- Test: `AGI/tests/test_agent_models.py`

**Interfaces:**
- Consumes: serialized `AgentDraft`, `AgentVersion`, and `AgentTestResult` JSON.
- Produces: `AGIAgentProfile`, `AGIAgentVersion`, `AGIAgentTestRun` tables registered at startup.

- [ ] **Step 1: Write failing table-contract tests**

```python
from AGI.models.db.agent import AGIAgentProfile, AGIAgentTestRun, AGIAgentVersion


def test_agent_tables_keep_mutable_drafts_and_immutable_versions_separate():
    assert "UNIQUE KEY `uk_agent_id`" in AGIAgentProfile.create_table_sql
    assert "`draft_json` MEDIUMTEXT NOT NULL" in AGIAgentProfile.create_table_sql
    assert "UNIQUE KEY `uk_agent_version`" in AGIAgentVersion.create_table_sql
    assert "`content_json` MEDIUMTEXT NOT NULL" in AGIAgentVersion.create_table_sql
    assert "`result_json` MEDIUMTEXT NOT NULL" in AGIAgentTestRun.create_table_sql
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest -q AGI/tests/test_agent_models.py`

Expected: FAIL importing `AGI.models.db.agent`.

- [ ] **Step 3: Add focused DB models and startup registration**

Implement three `AGIBaseDBModel` classes following `AGI/models/db/registry.py`. Use tables `agi_agent_profiles`, `agi_agent_versions`, `agi_agent_test_runs`; make `agent_id`, `version_id`, and `test_id` unique; add nullable `current_version_id VARCHAR(64)` to profiles; store `draft_json`, `content_json`, and `result_json` as non-null `MEDIUMTEXT`; use `VARCHAR(20)` for status; add `(agent_id, version_number)` unique index to versions and `agent_id` indexes to versions and test runs. Each class declares typed fields matching every SQL column, including optional timestamps. Import the three models in `init_agi_tables()` and append them after Registry tables.

- [ ] **Step 4: Run model and hygiene tests**

Run: `pytest -q AGI/tests/test_agent_models.py AGI/tests/test_repository_hygiene.py`

Expected: all tests PASS.

- [ ] **Step 5: Commit**

```bash
git add AGI/models/db/agent.py AGI/db/connection.py AGI/tests/test_agent_models.py
git commit -m "feat: persist agent recipe lifecycle"
```

### Task 3: Implement Agent Service and Fixed-Version Publishing

**Files:**
- Create: `AGI/agents/service.py`
- Create: `AGI/agents/runtime.py`
- Test: `AGI/tests/test_agent_service.py`

**Interfaces:**
- Consumes: `AgentDraft`, Registry `RegistryComponentVersion` rows, and `AgentStore` operations.
- Produces: `AgentService.create_draft`, `save_draft`, `test_draft`, `publish`, `rollback`, `list_agents`; `AgentRuntime.pin(agent_id)`.

- [ ] **Step 1: Write failing lifecycle tests with an in-memory store**

```python
from AGI.agents.runtime import AgentRuntime
from AGI.agents.schemas import AgentDraft
from AGI.agents.service import AgentService, InMemoryAgentStore


def draft():
    return AgentDraft(agent_id="writing-agent", name="写作助手", personality={"instructions": "清晰写作"},
                      prompt_version_ids=("prompt-v1",), skill_version_ids=("skill-v1",), test_cases=("写摘要",))


def test_publish_pins_exact_component_versions():
    store = InMemoryAgentStore(component_versions={"prompt-v1": "prompt", "skill-v1": "skill"})
    runtime = AgentRuntime()
    service = AgentService(store, runtime)
    service.save_draft(draft())
    assert service.test_draft("writing-agent").ok is True
    result = service.publish("writing-agent")
    assert result.applied is True
    assert runtime.pin("writing-agent").component_versions == {"prompt-v1": "prompt-v1", "skill-v1": "skill-v1"}


def test_publish_rejects_missing_or_untested_components():
    store = InMemoryAgentStore(component_versions={"prompt-v1": "prompt"})
    service = AgentService(store, AgentRuntime())
    service.save_draft(draft())
    assert service.publish("writing-agent").error == "agent_test_required"
    tested = service.test_draft("writing-agent")
    assert tested.errors[0]["code"] == "component_version_missing"
```

- [ ] **Step 2: Run and verify failure**

Run: `pytest -q AGI/tests/test_agent_service.py`

Expected: FAIL importing service/runtime modules.

- [ ] **Step 3: Implement lifecycle rules**

Define an `AgentStore` protocol with exact methods `save_draft`, `get_draft`, `list_drafts`, `get_version`, `versions_for`, `save_test_result`, `latest_test_result`, `apply_version`, and `component_version_types`. Implement `InMemoryAgentStore` for tests and `MySQLAgentStore` using Task 2 models.

`test_draft(agent_id)` must return `component_version_missing` for every unknown fixed version and save the result. `publish(agent_id)` must require the latest passing test for the unchanged draft, assign `version_number = len(versions)+1`, load the version into `AgentRuntime`, then persist it; on persistence failure restore the previous Runtime version and return `agent_commit_failed`.

```python
class AgentRuntime:
    def __init__(self):
        self._versions: dict[str, AgentVersion] = {}
        self._lock = RLock()

    def load(self, version: AgentVersion) -> None:
        with self._lock:
            self._versions[version.agent_id] = version.model_copy(deep=True)

    def remove(self, agent_id: str) -> None:
        with self._lock:
            self._versions.pop(agent_id, None)

    def pin(self, agent_id: str) -> AgentVersion:
        with self._lock:
            version = self._versions[agent_id]
            return version.model_copy(deep=True)
```

The MySQL test-result JSON must include a SHA-256 fingerprint of `draft.model_dump_json()`; publish accepts only a passing test with the same fingerprint.

- [ ] **Step 4: Run lifecycle tests**

Run: `pytest -q AGI/tests/test_agent_service.py AGI/tests/test_registry_service.py`

Expected: all tests PASS.

- [ ] **Step 5: Commit**

```bash
git add AGI/agents/service.py AGI/agents/runtime.py AGI/tests/test_agent_service.py
git commit -m "feat: publish fixed-version agent recipes"
```

### Task 4: Expose the Agent HTTP API

**Files:**
- Create: `AGI/api/agent_router.py`
- Modify: `AGI/api/router.py`
- Test: `AGI/tests/test_agent_api.py`

**Interfaces:**
- Consumes: `AgentService(MySQLAgentStore(), agent_runtime)` and local-user dependency.
- Produces: list/create/get/save/test/publish/version/rollback endpoints under `/agi/agents`.

- [ ] **Step 1: Write failing API tests**

Use `FastAPI`, `TestClient`, dependency override for the local user, and an `InMemoryAgentStore`. Assert:

```python
def test_agent_api_create_edit_test_publish(client):
    created = client.post("/agi/agents", json={"name": "写作助手"})
    assert created.status_code == 200
    agent = created.json()["data"]
    agent["personality"]["instructions"] = "清晰写作"
    agent["prompt_version_ids"] = ["prompt-v1"]
    agent["test_cases"] = ["写摘要"]
    assert client.put(f"/agi/agents/{agent['agent_id']}/draft", json=agent).status_code == 200
    assert client.post(f"/agi/agents/{agent['agent_id']}/test").json()["data"]["ok"] is True
    published = client.post(f"/agi/agents/{agent['agent_id']}/publish")
    assert published.json()["data"]["version"]["version_number"] == 1
```

- [ ] **Step 2: Run and verify 404/import failure**

Run: `pytest -q AGI/tests/test_agent_api.py`

Expected: FAIL because `/agi/agents` is not registered.

- [ ] **Step 3: Implement endpoints**

Add:

```text
GET    /agi/agents
POST   /agi/agents
GET    /agi/agents/{agent_id}
PUT    /agi/agents/{agent_id}/draft
POST   /agi/agents/{agent_id}/test
POST   /agi/agents/{agent_id}/publish
GET    /agi/agents/{agent_id}/versions
POST   /agi/agents/{agent_id}/rollback/{version_id}
```

Create requests accept only `name`; the service generates a slug plus random suffix and safe defaults. Return 404 for unknown agents, 422 for mismatched IDs or invalid component references, and 409 for publish failures. Include the router in `AGI/api/router.py` beside existing Registry routers.

- [ ] **Step 4: Run API regression tests**

Run: `pytest -q AGI/tests/test_agent_api.py AGI/tests/test_registry_service.py AGI/tests/test_sophie_request_router.py`

Expected: all tests PASS.

- [ ] **Step 5: Commit**

```bash
git add AGI/api/agent_router.py AGI/api/router.py AGI/tests/test_agent_api.py
git commit -m "feat: expose personal agent recipe API"
```

### Task 5: Pin Agent Recipes in the Existing Chat Runtime

**Files:**
- Create: `AGI/services/agent_runtime.py`
- Modify: `AGI/models/schemas.py`
- Modify: `AGI/services/chat_service.py`
- Modify: `AGI/registry/validation.py`
- Test: `AGI/tests/test_agent_chat_runtime.py`

**Interfaces:**
- Consumes: optional `ChatRequest.agent_id`, `AgentRuntime.pin`, Registry snapshot, and existing chat messages.
- Produces: `ResolvedAgent`, prompt scope with `agent`, and runtime metadata keys `agent_id`, `agent_name`, `agent_version_id`, `component_versions`.

- [ ] **Step 1: Write failing Runtime tests**

```python
from AGI.services.agent_runtime import AgentRequestRuntime


def test_no_agent_keeps_default_sophie_messages(runtime, registry_snapshot):
    resolved = runtime.resolve(None, registry_snapshot)
    assert resolved.agent_version is None


def test_selected_agent_adds_personality_and_only_fixed_prompts(runtime, registry_snapshot):
    resolved = runtime.resolve("writing-agent", registry_snapshot)
    messages = runtime.apply_to_messages([{"role": "user", "content": "写摘要"}], resolved, registry_snapshot)
    assert messages[0]["role"] == "system"
    assert "清晰写作" in messages[0]["content"]
    assert resolved.trace["agent_version_id"] == "agent-version-1"


def test_unknown_or_unpublished_agent_is_rejected(runtime, registry_snapshot):
    with pytest.raises(ValueError, match="agent_not_published"):
        runtime.resolve("missing", registry_snapshot)
```

- [ ] **Step 2: Run and verify import failure**

Run: `pytest -q AGI/tests/test_agent_chat_runtime.py`

Expected: FAIL importing `AgentRequestRuntime`.

- [ ] **Step 3: Implement minimal Runtime integration**

Add `agent_id: Optional[str] = Field(None, max_length=100)` to `ChatRequest`. Implement:

```python
@dataclass(frozen=True)
class ResolvedAgent:
    agent_version: AgentVersion | None
    prompt_component_ids: tuple[str, ...]
    skill_component_ids: tuple[str, ...]
    trace: dict[str, object]


class AgentRequestRuntime:
    def resolve(self, agent_id: str | None, snapshot: RegistrySnapshot) -> ResolvedAgent:
        if agent_id is None:
            return ResolvedAgent(None, (), (), {})
        try:
            version = self.agent_runtime.pin(agent_id)
        except KeyError as exc:
            raise ValueError("agent_not_published") from exc
        version_to_component = {version_id: component_id for component_id, version_id in snapshot.component_versions.items()}
        requested = version.prompt_version_ids + version.skill_version_ids
        if any(version_id not in version_to_component for version_id in requested):
            raise ValueError("component_version_missing")
        prompts = tuple(version_to_component[item] for item in version.prompt_version_ids)
        skills = tuple(version_to_component[item] for item in version.skill_version_ids)
        trace = {"agent_id": version.agent_id, "agent_name": version.name,
                 "agent_version_id": version.version_id, "component_versions": version.component_versions}
        return ResolvedAgent(version, prompts, skills, trace)

    def apply_to_messages(self, messages: list[dict], resolved: ResolvedAgent,
                          snapshot: RegistrySnapshot) -> list[dict]:
        if resolved.agent_version is None:
            return messages
        personality = resolved.agent_version.personality
        instruction = (f"Agent: {resolved.agent_version.name}\n{personality.instructions}\n"
                       f"Tone: {personality.tone}; answer density: {personality.answer_density}")
        return [{"role": "system", "content": instruction}, *messages]
```

Resolve component version IDs back to their component IDs through `snapshot.component_versions`; reject a version not present in the pinned Registry snapshot with `component_version_missing`. Insert one Agent-personality system message before Registry prompt composition. Extend `RequestScope.agent`; make `_matches` continue treating absent scope keys as wildcards.

In both `chat()` and `stream_chat()`, pin the Registry snapshot and Agent version once, apply Agent personality before provider invocation, restrict skill execution to the Agent's selected Skill components when an Agent is active, and merge `resolved.trace` into saved runtime JSON and `message_start`/`message_end` payloads. Leave the no-Agent path byte-for-byte equivalent in behavior.

- [ ] **Step 4: Run chat and Registry regressions**

Run: `pytest -q AGI/tests/test_agent_chat_runtime.py AGI/tests/test_chat_provider_selection.py AGI/tests/test_chat_skill_integration.py AGI/tests/test_registry_runtime.py`

Expected: all tests PASS.

- [ ] **Step 5: Commit**

```bash
git add AGI/services/agent_runtime.py AGI/models/schemas.py AGI/services/chat_service.py AGI/registry/validation.py AGI/tests/test_agent_chat_runtime.py
git commit -m "feat: run chat through published agent recipes"
```

### Task 6: Add Frontend Agent API, Types, and Routes

**Files:**
- Create: `AGI/frontend/react/src/agent/agentTypes.ts`
- Create: `AGI/frontend/react/src/agent/agentApi.ts`
- Create: `AGI/frontend/react/src/agent/agentApi.test.ts`
- Modify: `AGI/frontend/react/src/navigation/sophieRoute.ts`
- Modify: `AGI/frontend/react/src/navigation/sophieRoute.test.ts`

**Interfaces:**
- Consumes: Task 4 endpoints.
- Produces: typed frontend calls and routes `{ kind: 'agent-recipe'; agentId }`, `{ kind: 'agent-recipe-history'; agentId }`.

- [ ] **Step 1: Write failing route and API tests**

```typescript
it('parses agent recipe routes', () => {
  expect(parseSophieRoute('/agent/agents/writing-agent')).toEqual({ kind: 'agent-recipe', agentId: 'writing-agent' });
  expect(parseSophieRoute('/agent/agents/writing-agent/history')).toEqual({ kind: 'agent-recipe-history', agentId: 'writing-agent' });
});

it('creates an agent through the local API', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({ data: { agent_id: 'writing-agent', name: '写作助手' } }), { status: 200 })));
  expect((await createAgent('写作助手')).agent_id).toBe('writing-agent');
});
```

- [ ] **Step 2: Run and verify failure**

Run: `cd AGI/frontend/react && pnpm test --run src/navigation/sophieRoute.test.ts src/agent/agentApi.test.ts`

Expected: FAIL because routes and API module do not exist.

- [ ] **Step 3: Implement types, client, and routes**

Define `AgentDraft`, `AgentSummary`, `AgentVersion`, `AgentTestResult`, and `AgentPublishResult` mirroring backend field names. Follow `registryApi.ts` with private `agentRequest<T>()`, exporting `listAgents`, `createAgent`, `getAgent`, `saveAgentDraft`, `testAgentDraft`, `publishAgent`, `listAgentVersions`, and `rollbackAgentVersion`.

Parse `/agent/agents/:agentId` before generic component routes and encode `agentId` when building links.

- [ ] **Step 4: Run tests and TypeScript build**

Run: `cd AGI/frontend/react && pnpm test --run src/navigation/sophieRoute.test.ts src/agent/agentApi.test.ts && pnpm build`

Expected: tests PASS and Vite build exits 0.

- [ ] **Step 5: Commit**

```bash
git add AGI/frontend/react/src/agent/agentTypes.ts AGI/frontend/react/src/agent/agentApi.ts AGI/frontend/react/src/agent/agentApi.test.ts AGI/frontend/react/src/navigation
git commit -m "feat: add personal agent frontend contracts"
```

### Task 7: Extend the Existing Agent Center and Editor

**Files:**
- Create: `AGI/frontend/react/src/agent/AgentRecipeList.tsx`
- Create: `AGI/frontend/react/src/agent/AgentRecipeList.test.tsx`
- Create: `AGI/frontend/react/src/agent/AgentRecipePage.tsx`
- Create: `AGI/frontend/react/src/agent/AgentRecipePage.test.tsx`
- Create: `AGI/frontend/react/src/agent/AgentRecipeHistoryPage.tsx`
- Create: `AGI/frontend/react/src/agent/AgentRecipeHistoryPage.test.tsx`
- Modify: `AGI/frontend/react/src/agent/AgentCenterPage.tsx`
- Modify: `AGI/frontend/react/src/agent/AgentWorkspace.tsx`
- Modify: `AGI/frontend/react/src/agent/SophieStudio.tsx`
- Modify: `AGI/frontend/react/src/index.css`

**Interfaces:**
- Consumes: Task 6 API/types and existing Registry component/version API.
- Produces: Agent list/create flow and one editor for overview, personality, Prompt/Skill versions, test, publish, and history navigation.

- [ ] **Step 1: Write failing UI tests**

Cover these exact behaviors:

```typescript
it('shows default Sophie and user agents in the existing Agent center', async () => {
  render(<AgentRecipeList onNavigate={vi.fn()} />);
  expect(await screen.findByText('默认 Sophie')).toBeInTheDocument();
  expect(await screen.findByText('写作助手')).toBeInTheDocument();
});

it('does not publish until the draft has a passing test', async () => {
  render(<AgentRecipePage agentId="writing-agent" onNavigate={vi.fn()} />);
  expect(await screen.findByRole('button', { name: '发布 Agent' })).toBeDisabled();
  await userEvent.click(screen.getByRole('button', { name: '运行测试' }));
  expect(await screen.findByText('测试通过')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: '发布 Agent' })).toBeEnabled();
});

it('rolls back by publishing a selected historical version as a new version', async () => {
  render(<AgentRecipeHistoryPage agentId="writing-agent" onNavigate={vi.fn()} />);
  await userEvent.click(await screen.findByRole('button', { name: '回滚到版本 1' }));
  expect(rollbackAgentVersion).toHaveBeenCalledWith('writing-agent', 'agent-version-1');
  expect(await screen.findByText('已回滚并发布为新版本')).toBeInTheDocument();
});
```

Mock `agentApi` and `registryApi`; include a system Prompt, user Prompt version, and Skill version in capability selection.

- [ ] **Step 2: Run and verify failure**

Run: `cd AGI/frontend/react && pnpm test --run src/agent/AgentRecipeList.test.tsx src/agent/AgentRecipePage.test.tsx`

Expected: FAIL because components do not exist.

- [ ] **Step 3: Implement with existing visual primitives**

Embed `AgentRecipeList` above the component catalog in `AgentCenterPage`; retain its sidebar, search, guide link, component cards, and `agent-card-grid`. Add one small “新建 Agent” form matching `registry-create`.

Build `AgentRecipePage` inside `agent-page > agent-main agent-detail`. Use native labels, inputs, textareas, selects, `agent-card` selection cards, `registry-actions`, existing status text, and these sections in one scrollable page for Phase 1: 概览、人格、能力、测试与发布. Do not add a new tab framework. Prompt and Skill selectors show published version number and never offer drafts.

Build `AgentRecipeHistoryPage` with the same heading, version cards, status messages, and confirmation wording used by `RegistryHistoryPage`. It calls `listAgentVersions` and `rollbackAgentVersion`; rollback creates a new published version and then refreshes the list instead of mutating historical rows.

Route the two new route kinds in `AgentWorkspace`. Keep `SophieStudio` wrapping the page; pass `route.kind` and `agentId` to its assistant request so draft assistance remains page-aware.

Add only semantic CSS classes that cannot reuse existing layout: `.agent-recipe-list`, `.agent-capability-picker`, `.agent-test-result`. Their colors, borders, radius, and spacing must reference existing variables and match `.agent-card`/`.registry-ready`. Extend the existing `@media(max-width:900px)` block instead of adding a new breakpoint.

- [ ] **Step 4: Run UI suite and build**

Run: `cd AGI/frontend/react && pnpm test --run src/agent/AgentRecipeList.test.tsx src/agent/AgentRecipePage.test.tsx src/agent/AgentRecipeHistoryPage.test.tsx src/agent/AgentCenterPage.test.tsx src/agent/SophieStudio.test.tsx && pnpm build`

Expected: all tests PASS and build exits 0.

- [ ] **Step 5: Commit**

```bash
git add AGI/frontend/react/src/agent AGI/frontend/react/src/index.css
git commit -m "feat: edit agent recipes in the existing studio"
```

### Task 8: Select Agents in Chat and Show Agent Trace

**Files:**
- Create: `AGI/frontend/react/src/components/AgentSelector.tsx`
- Create: `AGI/frontend/react/src/components/AgentSelector.test.tsx`
- Modify: `AGI/frontend/react/src/App.tsx`
- Modify: `AGI/frontend/react/src/api/client.ts`
- Modify: `AGI/frontend/react/src/api/client.test.ts`
- Modify: `AGI/frontend/react/src/types/index.ts`
- Modify: `AGI/frontend/react/src/chat/runtime.ts`
- Modify: `AGI/frontend/react/src/chat/runtime.test.ts`
- Modify: `AGI/frontend/react/src/runs/RunRecordDetailPage.tsx`
- Modify: `AGI/frontend/react/src/runs/RunRecordsPage.tsx`
- Modify: `AGI/frontend/react/src/index.css`

**Interfaces:**
- Consumes: published Agent summaries, `StreamChatRequest.agent_id`, and Task 5 runtime metadata.
- Produces: manual selector, session-local selection, request propagation, visible Agent version in answer/run details.

- [ ] **Step 1: Write failing selector and stream-runtime tests**

```typescript
it('offers default Sophie and only published agents', async () => {
  render(<AgentSelector agents={[publishedAgent, draftAgent]} value="" onChange={vi.fn()} />);
  expect(screen.getByRole('option', { name: '默认 Sophie' })).toBeInTheDocument();
  expect(screen.getByRole('option', { name: '写作助手' })).toBeInTheDocument();
  expect(screen.queryByRole('option', { name: '草稿助手' })).not.toBeInTheDocument();
});

it('merges agent trace from message_start', () => {
  const next = applyStreamEvent(emptyAnswer, 'message_start', {
    agent_id: 'writing-agent', agent_name: '写作助手', agent_version_id: 'agent-v1', component_versions: { prompt: 'prompt-v1' },
  });
  expect(next.runtime?.agent_version_id).toBe('agent-v1');
});
```

Extend the API client test to assert the stream POST body includes `agent_id: 'writing-agent'`.

- [ ] **Step 2: Run and verify failure**

Run: `cd AGI/frontend/react && pnpm test --run src/components/AgentSelector.test.tsx src/chat/runtime.test.ts src/api/client.test.ts`

Expected: FAIL because selector and Agent trace fields are missing.

- [ ] **Step 3: Implement selection without replacing the composer**

Add optional `agent_id` to `StreamChatRequest`; add `agent_id`, `agent_name`, `agent_version_id`, and `component_versions` to `AnswerRuntime`. Merge them in `mergeRuntime`.

Render `AgentSelector` inside the existing chat view immediately above `continuous-composer`. Load Agents once using `listAgents()`, filter `status === 'published'`, keep selection in `App` state, and include it in every `streamChat` retry including location retries. Selection affects the current session only; changing it shows an inline notice: `已切换到 {name}，后续消息使用该 Agent。` Do not silently create a session or resend a message.

Show `agent_name · v{version_number}` in `ChatMessage` runtime summary when available. Add an Agent section to existing run detail and an Agent label to run-list rows; hide both when the default Sophie path has no Agent metadata.

Style the selector by extending `.conversation-header`/`.continuous-composer` spacing and reusing input borders, `var(--surface)`, `var(--line)`, and `var(--muted)`.

- [ ] **Step 4: Run frontend regression and production build**

Run: `cd AGI/frontend/react && pnpm test --run && pnpm build`

Expected: full Vitest suite PASS and build exits 0.

- [ ] **Step 5: Run backend Phase 1 regression**

Run: `pytest -q AGI/tests/test_agent_schemas.py AGI/tests/test_agent_models.py AGI/tests/test_agent_service.py AGI/tests/test_agent_api.py AGI/tests/test_agent_chat_runtime.py AGI/tests/test_registry_service.py AGI/tests/test_chat_provider_selection.py AGI/tests/test_chat_skill_integration.py`

Expected: all selected tests PASS.

- [ ] **Step 6: Commit**

```bash
git add AGI/frontend/react/src
git commit -m "feat: select published agents in Sophie chat"
```

### Task 9: Verify the Complete Phase 1 User Journey

**Files:**
- Modify: `AGI/DELIVERY_REPORT.md`
- Test: existing backend and frontend suites.

**Interfaces:**
- Consumes: all Phase 1 features.
- Produces: recorded verification evidence and an explicit boundary for later phases.

- [ ] **Step 1: Run repository hygiene and all focused backend tests**

Run: `pytest -q AGI/tests/test_repository_hygiene.py AGI/tests/test_agent_schemas.py AGI/tests/test_agent_models.py AGI/tests/test_agent_service.py AGI/tests/test_agent_api.py AGI/tests/test_agent_chat_runtime.py AGI/tests/test_registry_service.py AGI/tests/test_registry_runtime.py AGI/tests/test_chat_provider_selection.py AGI/tests/test_chat_skill_integration.py`

Expected: all tests PASS with no collection errors.

- [ ] **Step 2: Run the complete frontend verification**

Run: `cd AGI/frontend/react && pnpm test --run && pnpm build`

Expected: all tests PASS; TypeScript and Vite build exit 0.

- [ ] **Step 3: Perform the local user-journey smoke test**

Start existing backend and frontend commands in separate terminals:

```bash
python scripts/start_sophie.py
cd AGI/frontend/react && pnpm dev
```

Verify in the browser:

1. `/agent` retains the existing Topbar, sidebar, cards, colors, and mobile layout.
2. Create “写作助手”, edit personality, select one published Prompt and Skill version, and save.
3. Publishing is blocked before a passing test.
4. Run the test, publish version 1, and confirm the Agent card shows published status.
5. Select “写作助手” on `/`, send a message, and receive a streamed response.
6. Open the corresponding run detail and confirm Agent ID, Agent version, and component versions are visible.
7. Edit the Agent draft and confirm the already published chat behavior still pins version 1.
8. Switch to default Sophie and confirm ordinary chat still works without Agent metadata.

- [ ] **Step 4: Record exact evidence and deferred scope**

Append a dated Phase 1 section to `AGI/DELIVERY_REPORT.md` containing the exact commands, pass counts, build result, and the eight smoke-test outcomes. State explicitly that memory, knowledge uploads, Tool/MCP editing, automatic suggestion, document retrieval, and editable voice are not part of this delivery.

- [ ] **Step 5: Commit**

```bash
git add AGI/DELIVERY_REPORT.md
git commit -m "docs: record Sophie agent recipe phase one verification"
```

---

## Phase 1 Definition of Done

- A user can create, edit, test, publish, and roll back a specialist Agent.
- Published Agent versions pin exact published Prompt and Skill versions.
- The existing chat page manually selects a published Agent and sends `agent_id`.
- The no-Agent path remains the default Sophie and passes existing chat tests.
- Runtime and run details record the actual Agent and component versions.
- Existing application shell, Studio panel, visual tokens, components, and responsive behavior remain consistent.
- All focused backend tests, the full frontend suite, and the frontend production build pass.
