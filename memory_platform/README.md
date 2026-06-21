# memory_platform = memory_agent MVP

`memory_platform/` is the current runnable MVP implementation of the project-level
`memory_agent` concept described in `参考文档/03_超级通用记忆智能体技术方案.md`.

Keep the directory name `memory_platform`; it is the implementation boundary. The
product and architecture name remains `memory_agent`.

## Boundary

This service owns long-term memory formulation, recall, feedback write-back,
evidence, confidence, scope/layer/function classification, and lightweight
governance metadata.

It does not own e-commerce business facts. Orders, payment, inventory,
fulfillment status, after-sales state machines, product matching, and RAG public
knowledge stay outside this service. `commerce_agent_cluster/` calls this service
through HTTP APIs and never reads the memory database directly.

## MVP Capabilities

- FastAPI endpoints under `/v1`.
- Neutral event ingest via `/v1/events/ingest`, compatible with the existing
  `/v1/memories/extract` write path.
- DDD domain models for memory atoms, nodes, evidence, confidence, and recall.
- SQLite + SQLAlchemy as the local truth store.
- In-memory vector-style recall as the replaceable Milvus/Qdrant fallback.
- Scenario plugins for generic assistant, e-commerce, education, and elder care.
- First-class Memory Unit fields in SQLite and API payloads: `subject_type`,
  `subject_id`, `scope`, `layer`, `function`, `normalized_key`, `status`,
  `version`, `trace_id`, confidence, activation, evidence, and metadata.
- Rule-based local extraction for buyer preferences, budget constraints,
  fulfillment and after-sales experience, merchant operations, platform shared
  candidates, working memory, and governance context. The rule baseline remains
  replaceable by an LLM classifier.
- Idempotent raw-event ingest, event de-duplication, node consolidation,
  contradiction recording, frozen-memory write protection, and confidence
  updates.
- Recall across working, private, shared, and governance memory groups with
  `token_budget`, `min_confidence`, `time_window_days`, `mode`,
  `why_recalled`, `evidence_details`, `impact`, `risk_notes`, and
  `priority_order`.
- Lifecycle actions: `merge`, `contradict`/`counter-evidence`, `freeze`,
  `unfreeze`, `delete`, `restore`, `decay`, `promote`, and `demote`.
- Shared-candidate governance actions: `approve`/`publish`, `reject`,
  `escalate`, `freeze`, and `rollback`.
- Projection failures are compensating/degraded metadata on the SQL truth store
  and never fail the primary memory write.
- Memory Unit compatibility fields carried in node metadata and recall output:
  `tenant_id`, `subject_type`, `subject_id`, `scope`, `scene`, `layer`,
  `function`, `content`, `confidence`, `activation`, `evidence`, `trace_id`,
  and `metadata`.
- Rule-baseline memory classification metadata with `model_version`,
  `prediction`, `confidence`, and `fallback_used`.

## API Contract Notes

`POST /v1/memories/recall` returns a Memory Context Package for front-end
observability:

- `mode`, `status`, `fallback_used`, `mock`
- `context_text`
- `items`
- per item: `memory_id`, `scope`, `layer`, `function`, `confidence`,
  `activation`, `score`, `why_recalled`, `evidence_refs`
- `risk_notes`
- `usage`

`POST /v1/memories/feedback` records the L1 feedback event and, when feedback
content is useful, routes it back through extraction so the response can expose
generated atoms and Memory Unit nodes.

`GET /v1/memories/{memory_id}` and
`GET /v1/memories/{memory_id}/evidence` expose Memory Unit drill-down data for
trace workbenches and governance tools.

`GET /v1/memories/shared-candidates` and
`POST /v1/memories/{memory_id}/govern` expose the MVP shared-memory governance
flow: list candidates, approve/publish to shared scope, reject, escalate,
freeze, or roll back with governance metadata retained on the Memory Unit.

`POST /v1/memories/{memory_id}/lifecycle` supports explicit lifecycle control:
merge evidence, correct content, add counter-evidence, freeze/unfreeze,
soft-delete/restore, decay, promote, and demote. Automatic extraction skips
overwriting frozen memories and records the blocked update in metadata.

`POST /v1/working-memory`, `GET /v1/working-memory`, and
`DELETE /v1/working-memory/{entry_id}` expose the HOT Working Memory fallback for
current task/session state. Entries carry TTL metadata and are recalled ahead of
persisted private/shared Memory Units without being promoted to long-term memory.

## Run

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m uvicorn memory_platform.interface.api:app --reload
```

Then open:

```text
http://127.0.0.1:8000/
```

## Real Multi-Store Infra

`docker-compose.multistore.yml` starts the real external stores used by the
multi-store projector:

- `memory-minio`: object store for raw events, evidence, chat messages, and
  node snapshots. API: `127.0.0.1:9000`; console: `http://127.0.0.1:9001`;
  credentials: `admin` / `admin123456`.
- `memory-neo4j`: graph projection. Browser: `http://127.0.0.1:7474`;
  Bolt: `bolt://127.0.0.1:7687`; credentials: `neo4j` / `password123`.
- `milvus-etcd`, `milvus-minio`, `milvus-standalone`: Milvus standalone
  dependencies and vector store. Milvus listens on `127.0.0.1:19530`.

Start only the infra:

```powershell
docker compose -f docker-compose.multistore.yml up -d
```

Run the API against the real stores:

```powershell
$env:MEMORY_MULTI_STORE_ENABLED = "true"
$env:MEMORY_OBJECT_STORE_ENABLED = "true"
$env:MEMORY_GRAPH_STORE_ENABLED = "true"
$env:MEMORY_VECTOR_STORE_ENABLED = "true"
$env:MEMORY_MINIO_ENDPOINT = "127.0.0.1:9000"
$env:MEMORY_MINIO_ACCESS_KEY = "admin"
$env:MEMORY_MINIO_SECRET_KEY = "admin123456"
$env:MEMORY_MINIO_BUCKET = "memory-platform"
$env:MEMORY_NEO4J_URI = "bolt://127.0.0.1:7687"
$env:MEMORY_NEO4J_USER = "neo4j"
$env:MEMORY_NEO4J_PASSWORD = "password123"
$env:MEMORY_MILVUS_HOST = "127.0.0.1"
$env:MEMORY_MILVUS_PORT = "19530"
python -m uvicorn memory_platform.interface.api:app --reload
```

Stop the infra:

```powershell
docker compose -f docker-compose.multistore.yml down
```

## Real Multi-Store Smoke

The smoke script can start Docker infra, wait for MinIO/Neo4j/Milvus, start
`uvicorn` with real multi-store env, write long extract/chat/feedback payloads,
call recall, and verify the persisted projections.

```powershell
python scripts\smoke_multistore.py --start-infra --start-api --cleanup
```

Windows shortcut:

```powershell
.\scripts\run_multistore_smoke.ps1
```

Expected success lines include:

```text
minio_ok=true
milvus_ok=true
neo4j_ok=true
sql_excerpts_ok=true
recall_chunks_ok=true
```

Use `--keep` instead of `--cleanup` to leave the started API and Docker services
running for inspection. The script uses `.smoke/multistore-smoke.db` and resets
that SQLite file whenever it starts the API.

When the default host ports are already occupied, `--start-infra` automatically
selects free host ports and prints them as `auto_ports={...}`. Container ports
and application env names stay the same. Pass `--no-auto-ports` to require the
default `9000/9001/7474/7687/19530` bindings.

Smoke assertions cover:

- `/health` `multi_store.stores.minio/neo4j/milvus.enabled=true` and no
  projection errors.
- SQLite excerpt columns stay at or below 500 characters, including raw events,
  chat messages, feedback comments, memory nodes, atoms, and
  `evidence_json[].content`.
- MinIO objects referenced by `object_uri` can be fetched and include the full
  long text plus matching `content_hash`.
- Milvus has `memory_nodes` and `memory_evidence_chunks`, recall sources include
  `milvus`, and returned metadata has non-empty `matched_chunks`.
- Neo4j has `Subject -> Memory -> Evidence`, Evidence nodes contain
  `object_uri/content_hash/excerpt` without full `content`, and Memory nodes
  have `MENTIONS` relations to Entity nodes.

Troubleshooting:

- If ports `9000`, `9001`, `7474`, `7687`, or `19530` are busy and you are not
  using the smoke script's automatic fallback, stop the conflicting service or
  pass matching host-port overrides such as `--neo4j-bolt-port 17687`.
- If Milvus or Neo4j keeps old local state after schema experiments, reset the
  compose volumes with:

  ```powershell
  docker compose -f docker-compose.multistore.yml down --volumes
  ```

- Ordinary `pytest` does not start Docker. `tests/test_smoke_multistore.py`
  covers only script helpers such as MinIO URI parsing, SQLite excerpt checks,
  and cleanup/keep policy.

## API Smoke Test

```powershell
Invoke-RestMethod -Method Post http://127.0.0.1:8000/v1/memories/extract `
  -ContentType 'application/json' `
  -Body '{"tenant_id":"demo","user_id":"001","scene":"ecommerce","source_event_id":"demo-1","trace_id":"trace_demo_1","content":"用户预算敏感，买生鲜通常控制在100元以内，优先同城配送，不喜欢进口品牌。","metadata":{"subject_type":"buyer","subject_id":"001","scope":"private"}}'

Invoke-RestMethod -Method Post http://127.0.0.1:8000/v1/memories/recall `
  -ContentType 'application/json' `
  -Body '{"tenant_id":"demo","user_id":"001","scene":"ecommerce","trace_id":"trace_demo_1","query":"今晚100元以内生鲜，30分钟能送到","context":{"task_type":"recommendation","risk_level":"normal","subject_type":"buyer","subject_id":"001","include_shared_scopes":["shared_city","shared_category"]},"policy":{"mode":"deep","token_budget":1200}}'
```
