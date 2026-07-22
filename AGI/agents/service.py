import hashlib
import json
import re
import uuid
import logging
from datetime import datetime, timezone
from threading import Lock, RLock
from typing import Protocol

from AGI.agents.schemas import AgentDraft, AgentPublishResult, AgentSummary, AgentTestResult, AgentVersion
from AGI.models.db.agent import AGIAgentProfile, AGIAgentTestRun, AGIAgentVersion
from AGI.models.db.registry import AGIRegistryVersion

_AGENT_LOCKS: dict[str, RLock] = {}
_AGENT_LOCKS_GUARD = Lock()
logger = logging.getLogger(__name__)


def _fingerprint(draft: AgentDraft) -> str:
    return hashlib.sha256(draft.model_dump_json().encode()).hexdigest()


def _agent_id_from_name(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-") or "agent"
    suffix = uuid.uuid4().hex[:12]
    return f"{slug[:87].rstrip('-') or 'agent'}-{suffix}"


class AgentStore(Protocol):
    def save_draft(self, draft: AgentDraft) -> None: ...
    def get_draft(self, agent_id: str) -> AgentDraft | None: ...
    def list_drafts(self) -> list[AgentDraft]: ...
    def get_version(self, version_id: str) -> AgentVersion | None: ...
    def versions_for(self, agent_id: str) -> list[AgentVersion]: ...
    def save_test_result(self, agent_id: str, result: AgentTestResult, fingerprint: str) -> None: ...
    def latest_test_result(self, agent_id: str) -> dict | None: ...
    def apply_version(self, version: AgentVersion) -> None: ...
    def component_version_types(self, version_ids: tuple[str, ...]) -> dict[str, str]: ...
    def component_version_details(self, version_ids: tuple[str, ...]) -> dict[str, tuple[str, str]]: ...
    def component_version_specs(self, version_ids: tuple[str, ...]) -> dict[str, dict]: ...
    def current_published_version(self, agent_id: str) -> AgentVersion | None: ...


class InMemoryAgentStore:
    def __init__(self, component_versions: dict[str, str | dict] | None = None):
        self.component_versions = dict(component_versions or {})
        self.drafts: dict[str, AgentDraft] = {}
        self.versions: dict[str, list[AgentVersion]] = {}
        self.test_results: dict[str, list[dict]] = {}
        self.current_version_ids: dict[str, str] = {}

    def save_draft(self, draft):
        self.drafts[draft.agent_id] = draft.model_copy(deep=True)

    def get_draft(self, agent_id):
        draft = self.drafts.get(agent_id)
        return draft.model_copy(deep=True) if draft else None

    def list_drafts(self):
        return [draft.model_copy(deep=True) for draft in self.drafts.values()]

    def get_version(self, version_id):
        return next((item.model_copy(deep=True) for items in self.versions.values() for item in items if item.version_id == version_id), None)

    def versions_for(self, agent_id):
        return [item.model_copy(deep=True) for item in self.versions.get(agent_id, [])]

    def save_test_result(self, agent_id, result, fingerprint):
        self.test_results.setdefault(agent_id, []).insert(0, {"fingerprint": fingerprint, "result": result.model_dump()})

    def latest_test_result(self, agent_id):
        return self.test_results.get(agent_id, [None])[0]

    def apply_version(self, version):
        self.versions.setdefault(version.agent_id, []).append(version.model_copy(deep=True))
        draft = self.drafts.get(version.agent_id)
        if draft:
            self.drafts[version.agent_id] = draft.model_copy(update={"status": "published"}, deep=True)
        self.current_version_ids[version.agent_id] = version.version_id

    def component_version_types(self, version_ids):
        return {
            version_id: value if isinstance(value, str) else str(value.get("component_type", ""))
            for version_id in version_ids if (value := self.component_versions.get(version_id)) is not None
        }

    def component_version_details(self, version_ids):
        return {
            version_id: (
                str(value.get("component_id", version_id)) if isinstance(value, dict) else version_id,
                str(value.get("component_type", "")) if isinstance(value, dict) else value,
            )
            for version_id in version_ids if (value := self.component_versions.get(version_id)) is not None
        }

    def component_version_specs(self, version_ids):
        return {
            version_id: ({**value} if isinstance(value, dict) else {
                "component_id": version_id,
                "component_type": value,
                "execution_status": "executable",
                "declared_by_test_store": True,
            })
            for version_id in version_ids if (value := self.component_versions.get(version_id)) is not None
        }

    def current_published_version(self, agent_id):
        version_id = self.current_version_ids.get(agent_id)
        return self.get_version(version_id) if version_id else None


class MySQLAgentStore:
    def save_draft(self, draft: AgentDraft) -> None:
        row = AGIAgentProfile.find_one_by(agent_id=draft.agent_id)
        payload = draft.model_dump_json()
        if row:
            if not row.update(status=draft.status, draft_json=payload):
                persisted = AGIAgentProfile.find_one_by(agent_id=draft.agent_id)
                if not persisted or persisted.draft_json != payload or persisted.status != draft.status:
                    raise RuntimeError("agent_draft_write_failed")
        elif AGIAgentProfile(agent_id=draft.agent_id, status=draft.status, draft_json=payload).save() < 0:
            raise RuntimeError("agent_draft_write_failed")

    def get_draft(self, agent_id: str):
        row = AGIAgentProfile.find_one_by(agent_id=agent_id)
        return self._draft_from_profile(row) if row and row.draft_json else None

    def list_drafts(self):
        return [self._draft_from_profile(row) for row in AGIAgentProfile.get_all(order_by="updated_at", order="DESC") if row.draft_json]

    def published_versions(self) -> list[AgentVersion]:
        versions = []
        for row in AGIAgentProfile.find_by(status="published", order_by="updated_at", order="DESC"):
            if not row.current_version_id:
                continue
            try:
                version = self.get_version(row.current_version_id)
                if version is None or version.agent_id != row.agent_id:
                    raise ValueError("published_agent_version_missing")
                versions.append(version)
            except Exception as exc:
                logger.warning("Skipping unrestorable published Agent %s: %s", row.agent_id, exc)
        return versions

    def current_published_version(self, agent_id: str):
        row = AGIAgentProfile.find_one_by(agent_id=agent_id)
        if not row or row.status != "published" or not row.current_version_id:
            return None
        try:
            version = self.get_version(row.current_version_id)
            return version if version is not None and version.agent_id == agent_id else None
        except Exception:
            return None

    @staticmethod
    def _draft_from_profile(row) -> AgentDraft:
        return AgentDraft.model_validate_json(row.draft_json).model_copy(update={"status": row.status})

    def get_version(self, version_id: str):
        row = AGIAgentVersion.find_one_by(version_id=version_id)
        return AgentVersion.model_validate_json(row.content_json) if row else None

    def versions_for(self, agent_id: str):
        rows = AGIAgentVersion.find_by(agent_id=agent_id, order_by="version_number", order="ASC")
        return [AgentVersion.model_validate_json(row.content_json) for row in rows]

    def save_test_result(self, agent_id: str, result: AgentTestResult, fingerprint: str) -> None:
        payload = json.dumps({"fingerprint": fingerprint, "result": result.model_dump()}, ensure_ascii=False)
        row = AGIAgentTestRun(test_id=uuid.uuid4().hex, agent_id=agent_id, result_json=payload, status="passed" if result.ok else "failed")
        if row.save() < 0:
            raise RuntimeError("agent_test_result_write_failed")

    def latest_test_result(self, agent_id: str):
        db = AGIAgentTestRun.get_db_connection()
        rows = db.execute(
            f"SELECT * FROM {AGIAgentTestRun.get_table_name_with_db()} WHERE agent_id = %s ORDER BY created_at DESC, id DESC LIMIT 1",
            (agent_id,),
        )
        return json.loads(rows[0]["result_json"]) if rows else None

    def apply_version(self, version: AgentVersion) -> None:
        db = AGIAgentVersion.get_db_connection()
        with db.get_connection_for_transaction() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO agi_agent_versions (version_id, agent_id, version_number, content_json) VALUES (%s,%s,%s,%s)",
                        (version.version_id, version.agent_id, version.version_number, version.model_dump_json()),
                    )
                    cur.execute(
                        "UPDATE agi_agent_profiles SET status='published', current_version_id=%s WHERE agent_id=%s",
                        (version.version_id, version.agent_id),
                    )
                    if cur.rowcount != 1:
                        raise RuntimeError("agent_profile_update_failed")
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def component_version_types(self, version_ids: tuple[str, ...]):
        if not version_ids:
            return {}
        rows = [AGIRegistryVersion.find_one_by(version_id=version_id) for version_id in version_ids]
        result = {}
        for row in rows:
            if row:
                content = json.loads(row.content_json)
                result[row.version_id] = content["component_type"]
        return result

    def component_version_details(self, version_ids: tuple[str, ...]):
        result = {}
        for version_id in version_ids:
            row = AGIRegistryVersion.find_one_by(version_id=version_id)
            if row:
                content = json.loads(row.content_json)
                result[version_id] = (content["component_id"], content["component_type"])
        return result

    def component_version_specs(self, version_ids: tuple[str, ...]):
        result = {}
        for version_id in version_ids:
            row = AGIRegistryVersion.find_one_by(version_id=version_id)
            if row:
                result[version_id] = json.loads(row.content_json)
        return result


class AgentService:
    def __init__(self, store: AgentStore, runtime):
        self.store = store
        self.runtime = runtime

    def create_draft(self, name: str, agent_id: str | None = None) -> AgentDraft:
        draft = AgentDraft(
            agent_id=agent_id or _agent_id_from_name(name), name=name.strip(),
            personality={"instructions": "请清晰、准确地帮助用户。"}, test_cases=("基础对话",),
        )
        with self._lock_for(draft.agent_id):
            self.store.save_draft(draft)
        return draft

    def save_draft(self, draft: AgentDraft) -> AgentDraft:
        with self._lock_for(draft.agent_id):
            if self.component_version_conflict(draft):
                raise ValueError("component_version_conflict")
            self.store.save_draft(draft)
        return draft

    def test_draft(self, agent_id: str) -> AgentTestResult:
        with self._lock_for(agent_id):
            return self._test_draft_locked(agent_id)

    def _test_draft_locked(self, agent_id: str) -> AgentTestResult:
        draft = self.store.get_draft(agent_id)
        if draft is None:
            return AgentTestResult(ok=False, errors=({"code": "draft_not_found", "message": "草稿不存在。"},))
        requested = draft.prompt_version_ids + draft.skill_version_ids + draft.tool_version_ids + draft.mcp_tool_version_ids
        found = self.store.component_version_types(requested)
        errors = []
        if self.component_version_conflict(draft):
            errors.append({"code": "component_version_conflict", "message": "同一组件只能固定一个版本。"})
        errors.extend([
            {"code": "component_version_missing", "message": f"组件固定版本不存在：{version_id}"}
            for version_id in requested if version_id not in found
        ])
        errors.extend(
            {"code": "component_version_type_mismatch", "message": f"组件版本类型错误：{version_id} 应为 prompt"}
            for version_id in draft.prompt_version_ids if found.get(version_id) not in (None, "prompt")
        )
        errors.extend(
            {"code": "component_version_type_mismatch", "message": f"组件版本类型错误：{version_id} 应为 tool"}
            for version_id in draft.tool_version_ids if found.get(version_id) not in (None, "tool")
        )
        errors.extend(
            {"code": "component_version_type_mismatch", "message": f"组件版本类型错误：{version_id} 应为 mcp"}
            for version_id in draft.mcp_tool_version_ids if found.get(version_id) not in (None, "mcp")
        )
        errors.extend(
            {"code": "component_version_type_mismatch", "message": f"组件版本类型错误：{version_id} 应为 skill"}
            for version_id in draft.skill_version_ids if found.get(version_id) not in (None, "skill")
        )
        capability_ids = draft.skill_version_ids + draft.tool_version_ids + draft.mcp_tool_version_ids
        specs = self.store.component_version_specs(capability_ids)
        execution_errors = self._execution_gate_errors(capability_ids, found, specs)
        errors.extend(execution_errors)
        case_results = tuple({
            "test_case": test_case,
            "status": "contract_verified" if not errors else "failed",
            "executed": False,
            "verification": "static_executability_gate",
            "errors": tuple(error["code"] for error in errors),
        } for test_case in draft.test_cases)
        result = AgentTestResult(
            ok=not errors,
            errors=tuple(errors),
            checked_component_versions=tuple(found),
            case_results=case_results,
        )
        self.store.save_test_result(agent_id, result, _fingerprint(draft))
        return result

    def publish(self, agent_id: str) -> AgentPublishResult:
        with self._lock_for(agent_id):
            return self._publish_locked(agent_id)

    def _publish_locked(self, agent_id: str) -> AgentPublishResult:
        draft = self.store.get_draft(agent_id)
        if draft is None:
            return AgentPublishResult(applied=False, error="draft_not_found")
        if self.component_version_conflict(draft):
            return AgentPublishResult(applied=False, error="component_version_conflict")
        tested = self.store.latest_test_result(agent_id)
        if not tested or not tested.get("result", {}).get("ok") or tested.get("fingerprint") != _fingerprint(draft):
            return AgentPublishResult(applied=False, error="agent_test_required")
        component_ids = draft.prompt_version_ids + draft.skill_version_ids + draft.tool_version_ids + draft.mcp_tool_version_ids
        found = self.store.component_version_types(component_ids)
        if any(version_id not in found for version_id in component_ids):
            return AgentPublishResult(applied=False, error="component_version_missing")
        version_content = draft.model_dump()
        version_content["status"] = "published"
        version = AgentVersion(
            **version_content, version_id=uuid.uuid4().hex,
            version_number=len(self.store.versions_for(agent_id)) + 1,
            component_versions={component_id: version_id for version_id, (component_id, _) in self.store.component_version_details(component_ids).items()},
            published_at=datetime.now(timezone.utc).isoformat(),
        )
        return self._activate(version)

    def rollback(self, agent_id: str, version_id: str) -> AgentPublishResult:
        with self._lock_for(agent_id):
            source = self.store.get_version(version_id)
            if source is None or source.agent_id != agent_id:
                return AgentPublishResult(applied=False, error="version_not_found")
            values = source.model_dump(exclude={"version_id", "version_number", "published_at"})
            version = AgentVersion(
                **values, version_id=uuid.uuid4().hex,
                version_number=len(self.store.versions_for(agent_id)) + 1,
                published_at=datetime.now(timezone.utc).isoformat(),
            )
            return self._activate(version)

    def list_agents(self) -> list[AgentSummary]:
        summaries = []
        for draft in self.store.list_drafts():
            versions = self.store.versions_for(draft.agent_id)
            current = None
            if draft.status == "published":
                current = self.store.current_published_version(draft.agent_id)
                if current is None:
                    continue
            summaries.append(AgentSummary(
                agent_id=draft.agent_id, name=draft.name, description=draft.description,
                avatar=draft.avatar, status=draft.status,
                current_version_id=current.version_id if current else (versions[-1].version_id if versions else None),
                capability_counts={
                    "prompt": len((current or draft).prompt_version_ids),
                    "skill": len((current or draft).skill_version_ids),
                    "tool": len((current or draft).tool_version_ids),
                    "mcp": len((current or draft).mcp_tool_version_ids),
                },
                activation_mode=(current or draft).activation_policy.mode,
            ))
        return summaries

    def _activate(self, version: AgentVersion) -> AgentPublishResult:
        try:
            previous = self.runtime.pin(version.agent_id)
        except KeyError:
            previous = None
        try:
            self.runtime.load(version)
        except Exception:
            return AgentPublishResult(applied=False, error="runtime_load_failed")
        try:
            self.store.apply_version(version)
        except Exception:
            if previous is None:
                self.runtime.remove(version.agent_id)
            else:
                self.runtime.load(previous)
            return AgentPublishResult(applied=False, error="agent_commit_failed")
        return AgentPublishResult(applied=True, version=version)

    def _lock_for(self, agent_id: str) -> RLock:
        with _AGENT_LOCKS_GUARD:
            return _AGENT_LOCKS.setdefault(agent_id, RLock())

    def component_version_conflict(self, draft: AgentDraft) -> bool:
        requested = draft.prompt_version_ids + draft.skill_version_ids + draft.tool_version_ids + draft.mcp_tool_version_ids
        details = self.store.component_version_details(requested)
        seen: dict[str, str] = {}
        for version_id in requested:
            detail = details.get(version_id)
            if detail is None:
                continue
            component_id = detail[0]
            if component_id in seen and seen[component_id] != version_id:
                return True
            seen[component_id] = version_id
        return False

    @staticmethod
    def _execution_gate_errors(version_ids: tuple[str, ...], found: dict[str, str], specs: dict[str, dict]) -> list[dict[str, str]]:
        supported_tools = {"weather", "calculator", "datetime"}
        supported_mcp_servers = {"sophie-local-files", "sophie-git-readonly"}
        errors = []
        for version_id in version_ids:
            component_type = found.get(version_id)
            if component_type not in {"skill", "tool", "mcp"}:
                continue
            spec = specs.get(version_id, {})
            config = spec.get("config") if isinstance(spec.get("config"), dict) else spec
            declared_status = str(spec.get("execution_status") or config.get("execution_status") or config.get("status") or "").lower()
            if declared_status == "planned":
                errors.append({"code": "planned", "message": f"组件尚在规划中，不能发布 Agent：{version_id}"})
                continue
            if declared_status == "not_executable":
                errors.append({"code": "not_executable", "message": f"组件不可执行，不能发布 Agent：{version_id}"})
                continue
            if spec.get("declared_by_test_store") and declared_status == "executable":
                continue
            executable = False
            if component_type == "skill":
                executable = bool(config.get("implementation_ref") or config.get("steps"))
            elif component_type == "tool":
                executable = (config.get("implementation_ref") or config.get("asset_ref")) in supported_tools
            elif component_type == "mcp":
                executable = config.get("server_definition_id") in supported_mcp_servers and bool(config.get("enabled_tools"))
            if not executable:
                errors.append({"code": "not_executable", "message": f"未找到已注册的可执行实现：{version_id}"})
        return errors
