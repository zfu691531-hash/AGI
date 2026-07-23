from fastapi import FastAPI
from fastapi.testclient import TestClient

from AGI.api.router import router as api_router
from AGI.services.dataset_service import AGIDatasetService


def test_dataset_api_contract_exposes_audited_import_detail_and_waiting_job(monkeypatch):
    dataset = {
        "dataset_uuid": "d1",
        "name": "Agent 回归集",
        "description": "",
        "purpose": "evaluation",
        "source_type": "manual",
        "source_uri": None,
        "data_format": "jsonl",
        "status": "ready",
        "sample_count": 1,
        "valid_count": 1,
        "warning_count": 0,
        "token_estimate": 12,
        "content_sha256": "a" * 64,
        "schema": {"input": "string", "expected": "string"},
        "tags": [],
        "source_audit": {"importer": "sophie-dataset-importer/1", "content_bytes": 48},
    }
    detail = {
        **dataset,
        "samples": [{"sample_uuid": "s1", "sample_index": 0, "content": {"input": "hi", "expected": "hello"}, "validation_status": "valid", "validation_issue": None}],
        "jobs": [],
    }
    job = {
        "job_uuid": "j1",
        "dataset_uuid": "d1",
        "kind": "agent_evaluation",
        "status": "waiting_for_executor",
        "target_id": "support-agent",
        "config": {"result_contract": {"runtime_metadata": ["dataset_uuid", "dataset_job_uuid", "metric", "score"]}},
        "run_message_uuid": None,
        "next_step": "配置 Agent 评测执行器后提交此任务；执行结果将关联到运行记录。",
    }
    monkeypatch.setattr(AGIDatasetService, "import_dataset", lambda self, **kwargs: dataset)
    monkeypatch.setattr(AGIDatasetService, "list_datasets", lambda self, **kwargs: [dataset])
    monkeypatch.setattr(AGIDatasetService, "get_dataset", lambda self, **kwargs: detail)
    monkeypatch.setattr(AGIDatasetService, "create_job", lambda self, **kwargs: job)

    app = FastAPI()
    app.include_router(api_router)
    api = TestClient(app)

    imported = api.post(
        "/agi/datasets/import",
        json={
            "name": "Agent 回归集",
            "purpose": "evaluation",
            "source_type": "manual",
            "data_format": "jsonl",
            "content": '{"input":"hi","expected":"hello"}',
        },
    )
    assert imported.status_code == 200
    assert imported.json()["data"]["source_audit"]["importer"] == "sophie-dataset-importer/1"
    assert api.get("/agi/datasets").json()["data"][0]["dataset_uuid"] == "d1"
    assert api.get("/agi/datasets/d1").json()["data"]["samples"][0]["content"]["expected"] == "hello"

    created_job = api.post(
        "/agi/datasets/d1/jobs",
        json={"kind": "agent_evaluation", "target_id": "support-agent", "metric": "pass_rate"},
    )
    assert created_job.status_code == 200
    payload = created_job.json()["data"]
    assert payload["status"] == "waiting_for_executor"
    assert payload["run_message_uuid"] is None
    assert payload["config"]["result_contract"]["runtime_metadata"][-1] == "score"
