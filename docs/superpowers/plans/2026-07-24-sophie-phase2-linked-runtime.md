# Sophie Phase 2 linked runtime implementation plan

This plan implements the Phase 2 vertical runtime without replacing the existing
HTTP, SSE, database, or page contracts.  `docs/SOPHIE_PROJECT_MASTER_PLAN.md`
remains the product master plan.

## Boundaries and order

1. **W0 contracts and composition root** — `Sophie/contracts`, `Sophie/ports`,
   `Sophie/runtime/factory.py`; adapters retain `/agi`, `/sophie`, and current
   SSE event shapes.  The runtime request pins the resolved Agent and component
   versions for a turn/session; runtime grants are evaluated at execution time.
2. **W1/W2 context** — cognitive memory is the write authority; legacy memory
   stays a compatibility reader only.  Memory grants and ready/enabled
   `AGIAgentKnowledgeBinding` decide ContextPack inclusion and are traceable.
3. **W3 registry prompts** — a single ordered composer consumes published
   components. Locked system segments, safety, privacy, confirmation, budgets,
   schemas, and trace filtering remain code-owned.
4. **W4/W5 orchestration** — `AGIChatService` remains a facade while resolution,
   context, prompts, route, capability, postprocess, and trace are explicit
   pipeline collaborators. Capability confirmation revalidates the pinned
   version/configuration before execution.
5. **W6 UI** — incrementally surface actual runtime scope, proposals,
   suggestions, confirmations, references, and trace details in existing pages.

## Rollout and rollback

New runtime composition is introduced behind the internal `linked-runtime-v2`
contract/factory seam. Existing `AGIChatService` adapters remain the rollback
path. Published Agent/component snapshots are immutable; runtime-only memory
and knowledge grants are always re-read so revocation takes effect immediately.
No data migration deletes legacy memory records; compatibility reads are
strictly read-only.

## Acceptance matrix

| Scenario | Contract/test evidence |
| --- | --- |
| Agent/version and prompt/version pin | runtime request/plan and agent registry tests |
| Memory proposal, edit/reject/delete, isolation/revocation | cognitive-memory and context-provider tests |
| Ready/enabled knowledge binding only | knowledge binding/context tests |
| Composer order and locked prompt protection | prompt composer/registry tests |
| Sophie suggestion only, no silent switch | agent runtime and SSE contract tests |
| Capability confirmation/TOCTOU | gateway confirmation tests |
| Trace provenance, route, capability and duration | TraceV2 tests and run-record contract tests |
| Compatibility | full Python, Vitest, tsc, production build, compileall |
