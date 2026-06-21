# Commerce Agent Cluster

This is the first runnable branch of the e-commerce agent cluster. It keeps business orchestration out of `memory_platform` and exposes a traceable MVP flow:

```text
user request -> classifier -> buyer agent -> memory recall -> RAG mock
-> product candidates -> strategy filter -> decision -> feedback writeback
```

## Run

```powershell
cd commerce_agent_cluster
python -m pip install -e .[dev]
python -m uvicorn commerce_agent_cluster.interface.api:app --host 127.0.0.1 --port 8010 --reload
```

The service will call `memory_platform` at `MEMORY_PLATFORM_URL` when available. If it is unreachable, it uses an explicit mock memory fallback and records that state in trace details.

## Memory Integration

- Recommendation recall requests include buyer private memory, approved shared
  city/category memory, current working memory, and risk/task metadata.
- A successful empty recall is preserved as `status=empty`,
  `fallback_used=true`, `mock=false` in the trace so downstream behavior is
  visibly degraded without pretending memory was unavailable.
- Feedback, fulfillment, after-sales, merchant item drafts, merchant campaigns,
  campaign effects, and platform governance decisions are written to
  `memory_platform` only through HTTP APIs. The commerce service never reads or
  writes the memory database directly.
- Order, payment, inventory, fulfillment, and after-sales business facts remain
  in commerce/business storage. Memory receives only events, evidence,
  experiences, strategy candidates, and governance candidates.
- Memory write failures return `memory_write_status=compensating` with the
  attempted payload, mock flag, fallback flag, and error for trace inspection.

## Smoke

```powershell
python scripts/smoke_http.py http://127.0.0.1:8010
```

## API

- `POST /v1/recommendations`
- `GET /v1/traces`
- `GET /v1/traces/{trace_id}`
- `GET /v1/traces/{trace_id}/predictions`
- `GET /v1/traces/{trace_id}/training-samples`
- `GET /v1/training-samples`
- `GET /v1/training-datasets/{dataset_version_id}`
- `POST /v1/training-samples/{sample_id}/labels`
- `POST /v1/models/intent-classify`
- `POST /v1/models/memory-classify`
- `POST /v1/models/rerank`
- `POST /v1/traces/{trace_id}/annotations`
- `GET /v1/knowledge/search`
- `GET /v1/evaluations/{evaluation_run_id}`
- `GET /v1/agents/health`
- `GET /v1/reviews`
- `POST /v1/reviews/{target_type}/{target_id}/resolve`
- `POST /v1/feedback`
- `POST /v1/orders/drafts`
- `GET /v1/orders`
- `GET /v1/orders/{order_id}`
- `POST /v1/orders/{order_id}/refund-suggestions`
- `POST /v1/orders/{order_id}/fulfillment-events`
- `POST /v1/after-sales`
- `POST /v1/merchant/items/drafts`
- `POST /v1/merchant/campaigns/plans`
- `POST /v1/merchant/campaigns/{campaign_id}/effects`
- `POST /v1/platform/governance/decisions`
- `GET /v1/dlq`
- `POST /v1/tasks/{task_id}/replay`
- `POST /v1/tasks/{task_id}/steps/{step_id}/retry`

## Storage Boundary

Trace records are persisted to `.commerce_state/traces.sqlite` by default. If a
legacy `.json` path is supplied through `COMMERCE_TRACE_STORE_PATH` or
`create_app(...)`, the service stores data in the same path with a `.sqlite`
suffix and imports the JSON file once when the SQLite database is empty.

`TraceRecord` is now an observability read model. Orders, fulfillment events,
after-sales tickets, merchant drafts/campaigns, campaign effects, and platform
governance decisions are written first to the SQLite `business_records` table
through `BusinessRepository`, then projected back into trace details for the V0
workbench and trace-derived training samples.

By default, trace and business tables share the same SQLite database. Set
`COMMERCE_BUSINESS_STORE_PATH` when business state should live in a separate
SQLite file.
