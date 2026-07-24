# Sophie repository map

This is an implementation map serving the [project master plan](../SOPHIE_PROJECT_MASTER_PLAN.md), not a second product plan.

```text
HTTP / SSE compatibility adapters (AGI/api, Sophie/api)
                │
AGIChatService facade ── existing services / database models
                │
         Linked runtime composition root (Sophie/runtime)
                │
 contracts (Sophie/contracts) ← ports (Sophie/ports) → compatibility adapters
                │
 context · agent · knowledge · registry · mcp · observability
```

## Dependency rules

- `Sophie/contracts` and `Sophie/ports` are pure, versioned interfaces: they do
  not import AGI, Base, FastAPI, persistence clients, or providers.
- `Sophie/runtime/composition.py` only composes ports. The AGI layer owns legacy
  HTTP/SSE conversion until a separately tested adapter migration.
- `Base` remains infrastructure/shared capability and must not depend on Sophie
  or AGI product code. Existing direct AGI/Base dependencies in Sophie are
  compatibility debt, not a precedent for new v2 contracts.
- Published Agent and Registry versions are immutable snapshots. Memory grants
  and knowledge-binding state are execution-time authorization and are recorded
  in the trace.

## Compatibility boundary

`/agi`, `/sophie`, existing SSE event names, and existing page behaviors remain
frozen. New runtime events are projected into the legacy SSE adapter rather than
renaming the public stream. A facade/shadow rollout allows the old aggregator to
remain the immediate rollback path.
