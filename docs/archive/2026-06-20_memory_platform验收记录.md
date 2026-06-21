# Memory Platform Acceptance Notes

Date: 2026-06-20

## Architecture Boundaries

- `memory_platform` owns long-term memory extraction, recall, evidence,
  feedback, reflection, lifecycle, governance, and projection metadata.
- `commerce_agent_cluster` integrates through `MemoryClient` HTTP calls only.
  It never imports memory repositories and never reads or writes the memory
  SQLite database.
- Deterministic commerce facts such as orders, inventory, payment, fulfillment,
  and after-sales state stay in commerce/business storage. They may enter memory
  only as event evidence or experience/strategy candidates.
- Trace is an observability read model. It carries memory recall, writeback,
  evidence, feedback, lifecycle, governance, model/rule fallback, audit, and
  degraded/compensating metadata.

## Implemented Memory Contract

- Data model: `MemoryNode`, `MemoryAtom`, `Evidence`, `RawMemoryEvent`,
  `Feedback`, `Governance`, and `Lifecycle` domain models. Memory nodes expose
  layer, function, scope, confidence, activation, normalized key, status,
  version, evidence refs, trace id, and metadata.
- SQLite primary store: node columns now include subject, scope, function, and
  trace id with migration-compatible `ALTER TABLE` logic for old local DBs.
- Extraction: `/v1/memories/extract` and `/v1/events/ingest` are idempotent,
  deduplicate raw events, generate rule-based atoms, merge nodes, record
  contradictions, protect frozen memories from automatic overwrite, and record
  projection degradation.
- Recall: `/v1/memories/recall` supports working/private/shared/governance
  groups, `token_budget`, `min_confidence`, `time_window_days`, `mode`,
  `why_recalled`, `evidence_details`, `impact`, `risk_notes`, and
  `priority_order`.
- Lifecycle: `/v1/memories/{memory_id}/lifecycle` supports merge, correction,
  counter-evidence/contradict, freeze, unfreeze, soft delete, restore, decay,
  promote, and demote. Each action writes audit/lifecycle metadata.
- Feedback: `/v1/memories/feedback` records L1 feedback and can boost, lower,
  correct, or discard a target memory when `target_id` is a memory id.
- Reflection: `/v1/memories/reflect` supports `write=false` previews and
  `write=true` shared-candidate creation.
- Governance: shared candidates enter review first. `/v1/memories/{id}/govern`
  supports approve/publish, reject, escalate, freeze, and rollback with
  operator and trace metadata.
- Multi-store: object, graph, and vector stores are optional projections. A
  projection failure never fails the SQL write; it records compensating/degraded
  state and remains visible via `/health` and node metadata.

## Commerce Integration

- Recommendation recall includes buyer private preferences, working memory, and
  approved shared city/category context.
- Empty successful recall is preserved as `status=empty`,
  `fallback_used=true`, and `mock=false` in trace detail.
- Feedback, fulfillment, after-sales, merchant item drafts, campaign plans,
  campaign effects, and platform governance decisions write memory events with
  traceable payloads and `memory_write_status`.
- Memory-unavailable paths are explicit: `compensating`, `mock=true`,
  `fallback_used=true`, attempted payload, response placeholder, and error.

## Frontend Workbench

- Trace detail shows memory recall items, impact labels, evidence refs,
  evidence details, risk notes, and lifecycle controls.
- Feedback, fulfillment, after-sales, merchant ops, and platform governance
  cards expose memory writeback details.
- Memory Governance lists shared candidates, including escalated candidates,
  and supports approve, reject, escalate, freeze, and rollback.

## Verification

```powershell
cd memory_platform
python -m pytest

cd ..\commerce_agent_cluster
python -m pytest

cd ..\frontend_workbench
npm.cmd run build
```

Current local verification:

- `memory_platform`: 41 passed.
- `commerce_agent_cluster`: 6 passed.
- `frontend_workbench`: TypeScript and Vite production build passed.

## Remaining Risks

- Rule extraction is deterministic and local-testable, but still a baseline.
  Production use should replace or augment it with a governed model pipeline.
- Optional MinIO/Neo4j/Milvus projections are covered by fakes and smoke helper
  tests locally; full external-store validation requires Docker infrastructure.
- Existing SQLite files are migrated in place for new columns, but historical
  records may only fully backfill subject/scope/function columns after the node
  is next saved.
