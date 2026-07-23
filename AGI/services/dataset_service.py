import csv
import hashlib
import io
import ipaddress
import json
import socket
from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import Any, Optional
from urllib.parse import unquote, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from AGI.models.db.dataset import AGIDataset, AGIDatasetJob, AGIDatasetSample


MAX_IMPORT_BYTES = 8 * 1024 * 1024
MAX_SAMPLES = 10_000
SUPPORTED_FORMATS = {"jsonl", "json", "csv"}
REMOTE_SOURCE_TYPES = {"huggingface", "github", "url"}


class DatasetImportError(ValueError):
    pass


class AGIDatasetService:
    def import_dataset(
        self,
        user_id: str,
        name: str,
        purpose: str,
        source_type: str,
        data_format: Optional[str] = None,
        description: Optional[str] = None,
        source_uri: Optional[str] = None,
        content: Optional[str] = None,
        tags: Optional[list[str]] = None,
    ) -> dict:
        if source_type in REMOTE_SOURCE_TYPES:
            if not source_uri:
                raise DatasetImportError("远程导入必须提供公开数据源地址。")
            if content is not None:
                raise DatasetImportError("远程导入由服务端读取来源，不能同时提交本地内容。")
        elif content is None:
            raise DatasetImportError("本地导入必须提供数据内容。")
        if source_type == "file" and not source_uri:
            raise DatasetImportError("文件导入必须提供不含路径的文件名。")
        normalized_format = self._infer_format(data_format, source_uri)
        resolved_uri = None
        if content is None and source_uri:
            content, resolved_uri = self._fetch_public_source(source_uri, source_type)
        if source_type == "file" and source_uri:
            source_uri = self._safe_filename(source_uri)
        rows = self._parse_rows(content, normalized_format)
        content_bytes = (content or "").encode("utf-8")
        imported_at = datetime.now(timezone.utc).isoformat()
        audit = {
            "importer": "sophie-dataset-importer/1",
            "imported_at": imported_at,
            "requested_uri": source_uri,
            "resolved_uri": resolved_uri,
            "content_bytes": len(content_bytes),
            "sample_limit": MAX_SAMPLES,
        }

        dataset = AGIDataset(
            user_id=user_id,
            name=name.strip()[:255],
            description=(description or "").strip()[:2000] or None,
            purpose=purpose,
            source_type=source_type,
            source_uri=(source_uri or "").strip()[:2000] or None,
            data_format=normalized_format,
            content_sha256=hashlib.sha256(content_bytes).hexdigest(),
            tags_json=json.dumps(self._clean_tags(tags), ensure_ascii=False),
            source_audit_json=json.dumps(audit, ensure_ascii=False),
        )
        dataset.save()

        valid_count = 0
        warning_count = 0
        token_estimate = 0
        schema: dict[str, str] = {}
        for index, row in enumerate(rows):
            status, issue = self._validate_row(row, purpose)
            valid_count += int(status == "valid")
            warning_count += int(status != "valid")
            encoded = json.dumps(row, ensure_ascii=False, separators=(",", ":"))
            token_estimate += max(1, len(encoded) // 4)
            for key, value in row.items():
                schema.setdefault(str(key), self._value_type(value))
            AGIDatasetSample(
                dataset_uuid=dataset.dataset_uuid,
                user_id=user_id,
                sample_index=index,
                content_json=encoded,
                validation_status=status,
                validation_issue=issue,
            ).save()

        dataset.update(
            sample_count=len(rows),
            valid_count=valid_count,
            warning_count=warning_count,
            token_estimate=token_estimate,
            schema_definition_json=json.dumps(schema, ensure_ascii=False),
            status="ready",
        )
        dataset.sample_count = len(rows)
        dataset.valid_count = valid_count
        dataset.warning_count = warning_count
        dataset.token_estimate = token_estimate
        dataset.schema_definition_json = json.dumps(schema, ensure_ascii=False)
        return dataset.to_public_dict()

    def list_datasets(self, user_id: str, limit: int = 100, offset: int = 0) -> list[dict]:
        return [item.to_public_dict() for item in AGIDataset.list_by_user(user_id=user_id, limit=limit, offset=offset)]

    def get_dataset(self, user_id: str, dataset_uuid: str, sample_limit: int = 50, sample_offset: int = 0) -> Optional[dict]:
        matches = AGIDataset.find_by(user_id=user_id, dataset_uuid=dataset_uuid, limit=1)
        if not matches:
            return None
        data = matches[0].to_public_dict()
        data["samples"] = [
            item.to_public_dict()
            for item in AGIDatasetSample.list_by_dataset(
                user_id=user_id,
                dataset_uuid=dataset_uuid,
                limit=sample_limit,
                offset=sample_offset,
            )
        ]
        data["jobs"] = [item.to_public_dict() for item in AGIDatasetJob.list_by_dataset(user_id, dataset_uuid)]
        return data

    def delete_dataset(self, user_id: str, dataset_uuid: str) -> bool:
        matches = AGIDataset.find_by(user_id=user_id, dataset_uuid=dataset_uuid, limit=1)
        if not matches:
            return False
        for sample in AGIDatasetSample.find_by(user_id=user_id, dataset_uuid=dataset_uuid, limit=MAX_SAMPLES):
            sample.delete()
        for job in AGIDatasetJob.find_by(user_id=user_id, dataset_uuid=dataset_uuid, limit=1000):
            job.delete()
        return bool(matches[0].delete())

    def create_job(
        self,
        user_id: str,
        dataset_uuid: str,
        kind: str,
        target_id: Optional[str] = None,
        model: Optional[str] = None,
        train_split: float = 0.9,
        metric: Optional[str] = None,
    ) -> Optional[dict]:
        matches = AGIDataset.find_by(user_id=user_id, dataset_uuid=dataset_uuid, limit=1)
        if not matches:
            return None
        dataset = matches[0]
        if dataset.sample_count <= 0:
            raise DatasetImportError("空数据集不能创建训练或评测任务。")
        if kind == "fine_tuning" and dataset.purpose == "evaluation":
            raise DatasetImportError("该数据集仅用于评测，不能创建微调任务。")
        if kind == "agent_evaluation" and dataset.purpose == "fine_tuning":
            raise DatasetImportError("该数据集仅用于微调，不能创建 Agent 评测任务。")
        config = {
            "dataset_sha256": dataset.content_sha256,
            "sample_count": dataset.sample_count,
            "warning_count": dataset.warning_count,
            "model": model,
            "train_split": train_split if kind == "fine_tuning" else None,
            "metric": metric or ("pass_rate" if kind == "agent_evaluation" else None),
            "result_contract": (
                None
                if kind == "fine_tuning"
                else {
                    "run_message_uuid": "由评测执行器在完成后回填",
                    "runtime_metadata": ["dataset_uuid", "dataset_job_uuid", "metric", "score"],
                }
            ),
        }
        job = AGIDatasetJob(
            dataset_uuid=dataset_uuid,
            user_id=user_id,
            kind=kind,
            status="waiting_for_executor",
            target_id=(target_id or "").strip()[:255] or None,
            config_json=json.dumps(config, ensure_ascii=False),
        )
        job.save()
        return job.to_public_dict()

    @staticmethod
    def _parse_rows(content: str, data_format: str) -> list[dict[str, Any]]:
        if len(content.encode("utf-8")) > MAX_IMPORT_BYTES:
            raise DatasetImportError("数据文件不能超过 8 MB。")
        try:
            if data_format == "jsonl":
                rows = [json.loads(line) for line in content.splitlines() if line.strip()]
            elif data_format == "json":
                payload = json.loads(content)
                if isinstance(payload, dict):
                    payload = payload.get("data", payload.get("items"))
                rows = payload
            elif data_format == "csv":
                rows = list(csv.DictReader(io.StringIO(content)))
            else:
                raise DatasetImportError("仅支持 JSONL、JSON 和 CSV。")
        except (csv.Error, json.JSONDecodeError, UnicodeError) as exc:
            raise DatasetImportError(f"无法解析 {data_format.upper()} 数据，请检查文件格式。") from exc
        if not isinstance(rows, list):
            raise DatasetImportError("JSON 数据应为数组，或包含 data/items 数组。")
        if len(rows) > MAX_SAMPLES:
            raise DatasetImportError("单次最多导入 10,000 条样本。")
        normalized = []
        for index, row in enumerate(rows):
            if not isinstance(row, dict):
                raise DatasetImportError(f"第 {index + 1} 条样本不是对象。")
            normalized.append({str(key): value for key, value in row.items()})
        return normalized

    @staticmethod
    def _validate_row(row: dict[str, Any], purpose: str) -> tuple[str, Optional[str]]:
        if not row or not any(value not in ("", None, [], {}) for value in row.values()):
            return "warning", "样本内容为空"
        keys = {key.lower() for key in row}
        if purpose in {"fine_tuning", "both"}:
            fine_tune_shape = "messages" in keys or (
                bool(keys & {"input", "prompt", "instruction", "question"})
                and bool(keys & {"output", "response", "answer", "completion"})
            )
            if not fine_tune_shape:
                return "warning", "缺少可识别的输入/输出字段"
        if purpose == "evaluation":
            evaluation_shape = bool(keys & {"input", "prompt", "question", "messages"}) and bool(
                keys & {"expected", "reference", "answer", "rubric", "criteria"}
            )
            if not evaluation_shape:
                return "warning", "缺少问题与期望答案/评分标准字段"
        return "valid", None

    @staticmethod
    def _infer_format(data_format: Optional[str], source_uri: Optional[str]) -> str:
        value = (data_format or "").lower().lstrip(".")
        if not value and source_uri:
            value = PurePosixPath(urlparse(source_uri).path).suffix.lower().lstrip(".")
        value = "jsonl" if value in {"jsonlines", "ndjson"} else value
        if value not in SUPPORTED_FORMATS:
            raise DatasetImportError("请选择 JSONL、JSON 或 CSV 格式。")
        return value

    @staticmethod
    def _clean_tags(tags: Optional[list[str]]) -> list[str]:
        result = []
        for tag in tags or []:
            value = tag.strip()[:30]
            if value and value not in result:
                result.append(value)
        return result[:10]

    @staticmethod
    def _value_type(value: Any) -> str:
        if isinstance(value, bool):
            return "boolean"
        if isinstance(value, (int, float)):
            return "number"
        if isinstance(value, list):
            return "array"
        if isinstance(value, dict):
            return "object"
        if value is None:
            return "null"
        return "string"

    @classmethod
    def _fetch_public_source(cls, source_uri: str, source_type: str) -> tuple[str, str]:
        cls._validate_public_url(source_uri, source_type)

        class SafeRedirectHandler(HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                cls._validate_public_url(newurl, source_type)
                return super().redirect_request(req, fp, code, msg, headers, newurl)

        request = Request(source_uri, headers={"User-Agent": "Sophie-Dataset-Importer/1.0", "Accept-Encoding": "identity"})
        try:
            with build_opener(SafeRedirectHandler()).open(request, timeout=15) as response:
                resolved_uri = response.geturl()
                cls._validate_public_url(resolved_uri, source_type)
                content_type = response.headers.get_content_type()
                if content_type not in {"application/json", "application/x-ndjson", "text/plain", "text/csv", "application/csv", "application/octet-stream"}:
                    raise DatasetImportError("远程数据源不是受支持的文本、JSON 或 CSV 内容。")
                raw = response.read(MAX_IMPORT_BYTES + 1)
        except DatasetImportError:
            raise
        except Exception as exc:
            raise DatasetImportError("无法读取数据源，请确认链接可公开访问。") from exc
        if len(raw) > MAX_IMPORT_BYTES:
            raise DatasetImportError("远程数据文件不能超过 8 MB。")
        try:
            return raw.decode("utf-8-sig"), resolved_uri
        except UnicodeDecodeError as exc:
            raise DatasetImportError("数据源必须使用 UTF-8 编码。") from exc

    @staticmethod
    def _validate_public_url(source_uri: str, source_type: str) -> None:
        parsed = urlparse(source_uri)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
            raise DatasetImportError("开源数据地址必须是公开的 HTTP(S) 链接。")
        try:
            port = parsed.port
        except ValueError as exc:
            raise DatasetImportError("数据源端口格式不正确。") from exc
        if port not in {None, 80, 443}:
            raise DatasetImportError("数据源仅允许使用标准 HTTP(S) 端口。")
        path_parts = PurePosixPath(unquote(parsed.path)).parts
        if ".." in path_parts:
            raise DatasetImportError("数据源路径不能包含上级目录跳转。")
        host = parsed.hostname.rstrip(".").lower()
        if source_type == "github" and host not in {"github.com", "raw.githubusercontent.com"}:
            raise DatasetImportError("GitHub 导入仅接受 github.com 或 raw.githubusercontent.com。")
        if source_type == "huggingface" and host not in {"huggingface.co", "datasets-server.huggingface.co"}:
            raise DatasetImportError("Hugging Face 导入仅接受官方数据域名。")
        try:
            addresses = {item[4][0] for item in socket.getaddrinfo(parsed.hostname, parsed.port or 443)}
            parsed_addresses = [ipaddress.ip_address(address.split("%", 1)[0]) for address in addresses]
        except (socket.gaierror, ValueError) as exc:
            raise DatasetImportError("无法解析数据源地址。") from exc
        if not parsed_addresses or any(not address.is_global for address in parsed_addresses):
            raise DatasetImportError("不能从本机或内网地址导入数据。")

    @staticmethod
    def _safe_filename(value: str) -> str:
        normalized = value.replace("\\", "/")
        name = PurePosixPath(normalized).name
        if not name or name in {".", ".."} or name != normalized:
            raise DatasetImportError("文件名不能包含目录路径。")
        return name[:255]
