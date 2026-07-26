---
name: develop-sophie
description: Develop, fix, review, test, or modularize the Sophie personal Agent platform while preserving existing frontend and backend behavior. Use for work in this repository involving chat, Agent recipes, Registry components, knowledge/RAG, cognitive memory, Tool/Skill/MCP, tasks, datasets, runs, settings, voice, devices, Agent messaging, APIs, React UI, architecture boundaries, or multi-developer integration.
---

# Develop Sophie

Work as a module owner in the Sophie repository. Preserve the tested product while moving one
bounded context forward.

## Load project truth

Locate the repository root with `git rev-parse --show-toplevel`, then read these files completely
before changing code:

1. `AGENTS.md`
2. `docs/TEAM_ONBOARDING.md`
3. `docs/architecture/PHASE2_MULTI_DEVELOPER_ARCHITECTURE.md`

For public contracts, architecture changes, Agent messaging, MCP/A2A, mobile or device work, also
read `docs/architecture/REPOSITORY_MAP.md`.

Treat current code and tests as the source of truth for implemented behavior. Treat plans and old
reports as historical evidence when their status or model-routing descriptions conflict with the
current branch.

## Start safely

1. Inspect `git status -sb`, the active branch, worktrees and relevant recent commits.
2. Preserve unrelated or uncommitted user changes.
3. Classify the request as explanation, diagnosis, implementation, review, integration or publish.
4. Select exactly one primary module. State it before editing.
5. Record the existing user-visible behavior, public API/SSE surface, data semantics and rollback
   path that the change must preserve.
6. Run the smallest relevant baseline test before risky changes when practical.

Do not implement a fix for a diagnosis-only request. Do not publish, rewrite history, delete
branches/worktrees or change external systems unless the user explicitly asks.

## Route work to one module

Use these ownership boundaries:

| Concern | Primary paths |
| --- | --- |
| Frontend experience | `AGI/frontend/react/src` and the owning feature folder |
| Conversations/model routing | `AGI/services/chat_service.py`, `AGI/api`, `Base/Ai` adapters |
| Agent control plane | `AGI/agents`, `AGI/registry`, `frontend/src/agent` |
| Runtime composition | `Sophie/agent`, `Sophie/runtime`, `AGI/services/agent_runtime.py` |
| Knowledge/RAG | `Sophie/knowledge`, `AGI/api/knowledge_router.py` |
| Cognitive memory | `AGI/memory`, `AGI/api/memory_router.py` |
| Capabilities | `AGI/services/tool_gateway.py`, `skill_pipeline.py`, `Sophie/mcp` |
| Tasks/automation | task service/API and `frontend/src/tasks` |
| Datasets/evaluation | `AGI/services/dataset_service.py`, `frontend/src/datasets` |
| Runs/observability | `AGI/services/run_record_service.py`, `frontend/src/runs` |
| Settings/providers | `Sophie/settings`, `frontend/src/settings`, provider adapters |
| Voice/devices | `Sophie/voice`, voice services and components |
| Agent messaging | `Sophie/contracts/agent_messaging.py`, new messaging adapters |
| Identity/mobile relay | `Base/Auth`, future `Sophie/identity` and `Sophie/devices` |
| Engineering/security | `Makefile`, `scripts`, `.github`, boundary and hygiene tests |

If a request spans modules, split it into a contract slice and separate module implementations.
Do not make one PR own both sides unless an indivisible compatibility change requires it.

## Preserve compatibility

Do not change these surfaces during ordinary architecture or module work:

- existing page paths, layout behavior, interaction state and beginner flow;
- published `/agi/*`, `/sophie/*`, `/api/auth/*` methods and paths;
- SSE names, ordering constraints, termination and error semantics;
- table names, UUID meaning, Redis keys, Registry snapshots and trace fields;
- cloud-first model routing, cloud fallbacks and local pre-cloud redaction;
- confirmation requirements for write-capable Tool/MCP actions;
- loopback-only local services and the standard startup flow.

Allow additive, backward-compatible changes. Put deliberate product behavior changes in a separate
change with explicit user approval, migration steps and compatibility tests.

## Keep dependencies pointing inward

Follow this direction:

```text
interfaces/adapters -> application -> contracts/domain
infrastructure -----implements-----> ports
bootstrap ----------wires----------> implementations
```

Keep `Sophie/contracts` and `Sophie/ports` free of `AGI`, `Base`, FastAPI, ORM, database, model
Provider and protocol SDK imports. Keep `Base` free of product imports.

Cross a module boundary through a versioned Pydantic/Protocol contract, command, query or canonical
event. Do not pass ORM models, HTTP responses or third-party SDK objects across the boundary. Do
not write another module's tables or cache keys directly.

Use Inbox/Outbox and idempotency keys for retryable external side effects. Convert MCP, A2A, HTTP
and Relay types into Sophie-owned contracts at the adapter boundary.

## Protect shared hotspots

Minimize changes to:

- `AGI/main.py`
- `AGI/api/router.py`
- `AGI/services/chat_service.py`
- `AGI/frontend/react/src/App.tsx`
- `AGI/frontend/react/src/api/client.ts`
- `AGI/frontend/react/src/types/index.ts`
- `Sophie/contracts/*`
- `Sophie/ports/*`

Keep these files as composition, delegation or compatibility surfaces. If a feature needs major
logic in a hotspot, first introduce a module-owned Facade/Controller without behavior change.

## Implement a vertical slice

For an implementation request:

1. Define the user-visible outcome and non-goals.
2. Identify the owning module, contract and adapter.
3. Add or update focused tests before changing a fragile contract.
4. Implement the smallest complete slice inside the owning module.
5. Preserve old adapters as the rollback path; use feature flags or shadow comparison for risky
   runtime replacement.
6. Use expand → backfill/shadow → switch → contract for data changes.
7. Test failure, cancellation, confirmation and cleanup paths, not only success.
8. Never report a simulated or queued operation as completed.

Do not split into microservices, add a microfrontend, rename `AGI`/`Base`, or rewrite working UI
as a side effect of a module task.

## Validate proportionally

Run focused tests while iterating. Before handing off an implementation, run:

```bash
PYTHONPATH=. .venv/bin/python -m pytest -p no:cacheprovider AGI/tests -q
cd AGI/frontend/react && pnpm test -- --run && pnpm build
```

For API, boundary, architecture, configuration or security changes, also run:

```bash
make test-architecture
docker compose config --quiet
```

For startup or user-flow changes, perform a real startup/API/browser smoke test. Do not weaken a
test, widen a dependency allowlist, or delete a contract assertion merely to make CI green. If a
test itself is stateful or flaky, isolate its external state and explain the correction.

## Hand off clearly

Report:

- the primary module and user outcome;
- files and public contracts changed;
- confirmation that frontend/backend behavior was preserved, or the explicitly approved change;
- tests and real validation performed;
- data/configuration effects and cleanup;
- rollback path, remaining risks and next independent slice.

Keep the worktree clean. Commit only the intended scope. When publishing, use a protected GitHub
workflow and never force-push or rewrite history without explicit authorization.
