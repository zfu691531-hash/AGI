import json

import pytest

from AGI.models.db.dataset import AGIDataset, AGIDatasetJob, AGIDatasetSample
from AGI.services.dataset_service import AGIDatasetService, DatasetImportError


def install_memory_store(monkeypatch):
    datasets = []
    samples = []
    jobs = []

    def save_dataset(item):
        item.dataset_uuid = item.dataset_uuid or f"dataset-{len(datasets) + 1}"
        datasets.append(item)
        return 1

    def save_sample(item):
        item.sample_uuid = item.sample_uuid or f"sample-{len(samples) + 1}"
        samples.append(item)
        return 1

    def save_job(item):
        item.job_uuid = item.job_uuid or f"job-{len(jobs) + 1}"
        jobs.append(item)
        return 1

    def update(item, **changes):
        for key, value in changes.items():
            setattr(item, key, value)
        return True

    def find(items):
        def finder(cls, **filters):
            ignored = {"limit", "offset", "order", "order_by"}
            return [
                item
                for item in items
                if all(getattr(item, key, None) == value for key, value in filters.items() if key not in ignored)
            ]

        return classmethod(finder)

    monkeypatch.setattr(AGIDataset, "save", save_dataset)
    monkeypatch.setattr(AGIDataset, "update", update)
    monkeypatch.setattr(AGIDataset, "find_by", find(datasets))
    monkeypatch.setattr(AGIDatasetSample, "save", save_sample)
    monkeypatch.setattr(AGIDatasetSample, "find_by", find(samples))
    monkeypatch.setattr(AGIDatasetJob, "save", save_job)
    monkeypatch.setattr(AGIDatasetJob, "find_by", find(jobs))
    return datasets, samples, jobs


def test_jsonl_import_persists_quality_hash_and_source_audit(monkeypatch):
    datasets, samples, _ = install_memory_store(monkeypatch)
    service = AGIDatasetService()

    result = service.import_dataset(
        user_id="local",
        name="客服微调",
        purpose="fine_tuning",
        source_type="file",
        source_uri="train.jsonl",
        data_format="jsonl",
        content='{"instruction":"打招呼","output":"你好"}\n{"text":"缺少输出"}',
        tags=["中文", "v1"],
    )

    assert result["sample_count"] == 2
    assert result["valid_count"] == 1
    assert result["warning_count"] == 1
    assert len(result["content_sha256"]) == 64
    assert result["source_audit"]["requested_uri"] == "train.jsonl"
    assert result["source_audit"]["content_bytes"] > 0
    assert result["schema"]["instruction"] == "string"
    assert len(datasets) == 1
    assert len(samples) == 2
    assert samples[1].validation_issue == "缺少可识别的输入/输出字段"


def test_dataset_schema_uses_the_versioned_schema_definition_column():
    dataset = AGIDataset(
        user_id="local",
        name="schema contract",
        schema_definition_json='{"instruction":"string"}',
    )

    assert "`schema_definition_json` MEDIUMTEXT" in AGIDataset.create_table_sql
    assert dataset.to_public_dict()["schema"] == {"instruction": "string"}


@pytest.mark.parametrize(
    ("content", "data_format", "message"),
    [
        ('{"bad":', "json", "无法解析 JSON"),
        ('["not-an-object"]', "json", "不是对象"),
        ('{"data":{"not":"a-list"}}', "json", "JSON 数据应为数组"),
    ],
)
def test_import_rejects_invalid_shapes(monkeypatch, content, data_format, message):
    install_memory_store(monkeypatch)
    with pytest.raises(DatasetImportError, match=message):
        AGIDatasetService().import_dataset(
            user_id="local",
            name="bad",
            purpose="both",
            source_type="manual",
            data_format=data_format,
            content=content,
        )


def test_file_source_rejects_path_traversal(monkeypatch):
    install_memory_store(monkeypatch)
    with pytest.raises(DatasetImportError, match="不能包含目录路径"):
        AGIDatasetService().import_dataset(
            user_id="local",
            name="bad path",
            purpose="both",
            source_type="file",
            source_uri="../../secret.jsonl",
            data_format="jsonl",
            content='{"input":"a","output":"b"}',
        )


def test_import_rejects_payload_over_size_limit(monkeypatch):
    install_memory_store(monkeypatch)
    with pytest.raises(DatasetImportError, match="不能超过 8 MB"):
        AGIDatasetService().import_dataset(
            user_id="local",
            name="too large",
            purpose="both",
            source_type="manual",
            data_format="jsonl",
            content=" " * (8 * 1024 * 1024 + 1),
        )


def test_remote_source_rejects_private_network_and_wrong_channel_host(monkeypatch):
    monkeypatch.setattr("socket.getaddrinfo", lambda *_args, **_kwargs: [(None, None, None, None, ("127.0.0.1", 0))])
    with pytest.raises(DatasetImportError, match="内网"):
        AGIDatasetService._validate_public_url("http://example.com/data.jsonl", "url")
    with pytest.raises(DatasetImportError, match="GitHub 导入"):
        AGIDatasetService._validate_public_url("https://example.com/data.jsonl", "github")


def test_job_is_persisted_as_waiting_not_completed(monkeypatch):
    datasets, _, jobs = install_memory_store(monkeypatch)
    dataset = AGIDataset(
        dataset_uuid="dataset-1",
        user_id="local",
        name="Agent 回归集",
        purpose="evaluation",
        source_type="manual",
        sample_count=8,
        valid_count=8,
        content_sha256="a" * 64,
    )
    datasets.append(dataset)

    result = AGIDatasetService().create_job(
        user_id="local",
        dataset_uuid="dataset-1",
        kind="agent_evaluation",
        target_id="support-agent",
        metric="pass_rate",
    )

    assert result["status"] == "waiting_for_executor"
    assert result["run_message_uuid"] is None
    assert "评测执行器" in result["next_step"]
    assert result["config"]["result_contract"]["runtime_metadata"] == [
        "dataset_uuid",
        "dataset_job_uuid",
        "metric",
        "score",
    ]
    assert len(jobs) == 1


def test_empty_dataset_cannot_create_job(monkeypatch):
    datasets, _, _ = install_memory_store(monkeypatch)
    datasets.append(
        AGIDataset(
            dataset_uuid="empty",
            user_id="local",
            name="empty",
            purpose="both",
            source_type="manual",
        )
    )
    with pytest.raises(DatasetImportError, match="空数据集"):
        AGIDatasetService().create_job("local", "empty", "fine_tuning")
