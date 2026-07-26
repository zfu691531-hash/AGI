import uuid
import json
import difflib
import hashlib
from dataclasses import dataclass

from AGI.registry.schemas import RegistryComponentDraft, RegistryComponentVersion, RegistrySnapshot
from AGI.registry.validation import validate_draft
from AGI.models.db.registry import AGIRegistryComponent, AGIRegistrySnapshot, AGIRegistryTestRun, AGIRegistryVersion


@dataclass(frozen=True)
class PublishResult:
    applied: bool
    snapshot: RegistrySnapshot | None = None
    version: RegistryComponentVersion | None = None
    error: str | None = None


class InMemoryRegistryStore:
    """Test seam; the MySQL store added later implements the same operations."""

    def __init__(self, current: RegistrySnapshot):
        self.current = current
        self.drafts: dict[str, RegistryComponentDraft] = {}
        self.versions: dict[str, list[RegistryComponentVersion]] = {}
        self.test_runs: dict[str, list[dict]] = {}

    def save_draft(self, draft):
        self.drafts[draft.component_id] = draft

    def get_draft(self, component_id):
        return self.drafts.get(component_id)

    def current_snapshot(self):
        return self.current

    def versions_for(self, component_id):
        return self.versions.get(component_id, [])

    def version_by_id(self, version_id):
        return next((version for versions in self.versions.values() for version in versions if version.version_id == version_id), None)

    def versions_by_id(self, version_ids):
        return {version_id: version for version_id in version_ids if (version := self.version_by_id(version_id)) is not None}

    def apply(self, version, snapshot):
        self.versions.setdefault(version.component_id, []).append(version)
        self.current = snapshot

    def list_drafts(self):
        return list(self.drafts.values())

    def save_test_run(self, component_id, result):
        run = {"test_id": uuid.uuid4().hex, "component_id": component_id, "status": "passed" if result.get("ok") else "failed", "result": result}
        self.test_runs.setdefault(component_id, []).insert(0, run)

    def test_runs_for(self, component_id):
        return self.test_runs.get(component_id, [])


class MySQLRegistryStore:
    def save_draft(self, draft: RegistryComponentDraft) -> None:
        row = AGIRegistryComponent.find_one_by(component_id=draft.component_id)
        payload = json.dumps(draft.model_dump(), ensure_ascii=False)
        if row:
            if not row.update(component_type=draft.component_type, origin=draft.origin, name=draft.name, status="draft", draft_json=payload):
                persisted = AGIRegistryComponent.find_one_by(component_id=draft.component_id)
                same_payload = bool(persisted and persisted.draft_json and json.loads(persisted.draft_json) == draft.model_dump())
                if not same_payload:
                    raise RuntimeError("registry_draft_write_failed")
        elif AGIRegistryComponent(component_id=draft.component_id, component_type=draft.component_type, origin=draft.origin, name=draft.name, draft_json=payload).save() < 0:
            raise RuntimeError("registry_draft_write_failed")

    def get_draft(self, component_id: str):
        row = AGIRegistryComponent.find_one_by(component_id=component_id)
        return RegistryComponentDraft.model_validate_json(row.draft_json) if row and row.draft_json else None

    def current_snapshot(self):
        row = AGIRegistrySnapshot.find_one_by(is_current=1, order_by="created_at", order="DESC")
        if row:
            return RegistrySnapshot.model_validate_json(row.versions_json)
        from AGI.registry.runtime import build_code_default_snapshot
        return build_code_default_snapshot()

    def versions_for(self, component_id: str):
        rows = AGIRegistryVersion.find_by(component_id=component_id, order_by="version_number", order="ASC")
        return [RegistryComponentVersion.model_validate_json(row.content_json) for row in rows]

    def version_by_id(self, version_id: str):
        row = AGIRegistryVersion.find_one_by(version_id=version_id)
        return RegistryComponentVersion.model_validate_json(row.content_json) if row else None

    def versions_by_id(self, version_ids):
        return {version_id: version for version_id in version_ids if (version := self.version_by_id(version_id)) is not None}

    def apply(self, version: RegistryComponentVersion, snapshot: RegistrySnapshot) -> None:
        db = AGIRegistrySnapshot.get_db_connection()
        with db.get_connection_for_transaction() as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO agi_registry_versions (version_id, component_id, version_number, content_json) VALUES (%s,%s,%s,%s)",
                        (version.version_id, version.component_id, version.version_number, version.model_dump_json()),
                    )
                    cur.execute("UPDATE agi_registry_snapshots SET is_current=0 WHERE is_current=1")
                    cur.execute(
                        "INSERT INTO agi_registry_snapshots (snapshot_id, versions_json, is_current) VALUES (%s,%s,1)",
                        (snapshot.snapshot_id, snapshot.model_dump_json()),
                    )
                    cur.execute("UPDATE agi_registry_components SET status='published' WHERE component_id=%s", (version.component_id,))
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def list_drafts(self):
        rows = AGIRegistryComponent.get_all(order_by="updated_at", order="DESC")
        return [RegistryComponentDraft.model_validate_json(row.draft_json) for row in rows if row.draft_json]

    def save_test_run(self, component_id: str, result: dict) -> None:
        status = "passed" if result.get("ok") else "failed"
        if AGIRegistryTestRun(test_id=uuid.uuid4().hex, component_id=component_id, result_json=json.dumps(result, ensure_ascii=False), status=status).save() < 0:
            raise RuntimeError("registry_test_run_write_failed")

    def test_runs_for(self, component_id: str):
        db = AGIRegistryTestRun.get_db_connection()
        table = AGIRegistryTestRun.get_table_name_with_db()
        records = db.execute(
            f"SELECT * FROM {table} WHERE component_id = %s ORDER BY created_at DESC, id DESC LIMIT 20",
            (component_id,),
        )
        rows = [AGIRegistryTestRun(**record) for record in records]
        return [{"test_id": row.test_id, "component_id": row.component_id, "status": row.status, "result": json.loads(row.result_json), "created_at": row.created_at.isoformat() if row.created_at else None} for row in rows]


class RegistryService:
    def __init__(self, store: InMemoryRegistryStore, runtime):
        self.store = store
        self.runtime = runtime

    def save_draft(self, draft: RegistryComponentDraft) -> RegistryComponentDraft:
        errors = validate_draft(draft, self._published_lookup())
        if errors and draft.component_type != "skill":
            raise ValueError(errors[0].code)
        self.store.save_draft(draft)
        return draft

    def create_user_draft(self, component_type: str, name: str) -> RegistryComponentDraft:
        templates = {
            "prompt": {"content": "", "scope": {"route": "chat"}},
            "skill": {"input_schema": {"type": "object"}, "output_schema": {"type": "object"}, "steps": [], "failure_policy": "stop", "test_cases": []},
            "tool": {
                "implementation_ref": "weather",
                "description": "查询指定地点或当前位置的实时天气。",
                "input_constraints": {},
                "read_only": True,
                "confirmation_policy": "auto",
                "timeout_ms": 15000,
                "test_cases": [{"location": "上海"}],
            },
            "mcp": {
                "server_definition_id": "sophie-local-files",
                "description": "访问你明确授权目录中的文件。",
                "root_path": "~/Documents/Sophie MCP",
                "desired_state": "stopped",
                "enabled_tools": ["list_files", "read_text", "search_files", "file_info", "create_folder", "write_text"],
                "confirmation_policy": "confirm_writes",
                "timeout_ms": 10000,
                "test_cases": [{"tool": "list_files", "arguments": {"relative_path": "."}}],
            },
        }
        if component_type not in templates:
            raise ValueError("component_type_not_creatable")
        draft = RegistryComponentDraft(
            component_id=f"{component_type}-{uuid.uuid4().hex[:12]}", component_type=component_type,
            origin="user", name=name.strip(), config=templates[component_type],
        )
        self.store.save_draft(draft)
        return draft

    def get_draft(self, component_id: str) -> RegistryComponentDraft | None:
        return self.store.get_draft(component_id)

    def get_current_snapshot(self) -> RegistrySnapshot:
        return self.store.current_snapshot()

    def list_components(self) -> list[RegistryComponentDraft]:
        merged = {item.component_id: item for item in self.store.current_snapshot().components}
        merged.update({item.component_id: item for item in self.store.list_drafts()})
        return list(merged.values())

    def list_versions(self, component_id: str) -> list[RegistryComponentVersion]:
        return self.store.versions_for(component_id)

    def version_diffs(self, component_id: str) -> list[dict]:
        versions = self.list_versions(component_id)
        result = []
        for previous, current in zip(versions, versions[1:]):
            before = json.dumps(previous.config, ensure_ascii=False, indent=2, sort_keys=True).splitlines()
            after = json.dumps(current.config, ensure_ascii=False, indent=2, sort_keys=True).splitlines()
            result.append({
                "from_version": previous.version_number,
                "to_version": current.version_number,
                "diff": "\n".join(difflib.unified_diff(before, after, fromfile=f"版本 {previous.version_number}", tofile=f"版本 {current.version_number}", lineterm="")),
            })
        return result

    def test_draft(self, component_id: str):
        from AGI.registry.validation import safe_draft_test
        # Locked system prompts are inspectable/testable Registry components,
        # even though their source is code-owned and cannot be saved as a user
        # draft.  Testing them must not manufacture an editable draft.
        draft = self.get_draft(component_id) or next(
            (item for item in self.get_current_snapshot().components if item.component_id == component_id),
            None,
        )
        if draft is None:
            return {"ok": False, "errors": [{"code": "draft_not_found", "message": "草稿不存在。"}]}
        result = safe_draft_test(draft, self._published_lookup())
        result["draft_fingerprint"] = hashlib.sha256(draft.model_dump_json().encode()).hexdigest()
        self.store.save_test_run(component_id, result)
        return result

    def list_test_runs(self, component_id: str):
        return self.store.test_runs_for(component_id)

    def copy_system_component(self, component_id: str) -> RegistryComponentDraft | None:
        source = self.get_draft(component_id) or next((item for item in self.get_current_snapshot().components if item.component_id == component_id), None)
        if source is None or source.origin != "system" or source.component_type in ("trace", "storage"):
            return None
        copied = RegistryComponentDraft(
            component_id=f"{component_id}-copy-{uuid.uuid4().hex[:8]}", component_type=source.component_type,
            origin="user", name=f"{source.name} 副本", config=source.config,
        )
        self.store.save_draft(copied)
        return copied

    def ensure_initial_drafts(self) -> None:
        if self.get_draft("chinese-writing") is None:
            self.store.save_draft(RegistryComponentDraft(
                component_id="chinese-writing", component_type="prompt", origin="user", name="我的中文写作助手",
                config={"content": "请使用清晰、自然、简洁的中文表达。", "scope": {"route": "chat"}},
            ))

    def ensure_builtin_capabilities(self, *, publish: bool = False) -> None:
        """Explicitly bootstrap the built-in executable capability catalog.

        This method intentionally remains separate from read methods.  Callers
        must invoke it from a startup or migration boundary, never while
        servicing a GET request: Tool/MCP tests may launch fixed local
        transports and publishing changes the active Registry snapshot.

        The default is deliberately read-safe because the current API
        dependency constructs this service for both reads and writes.  Startup
        migration code must opt in with ``publish=True``.
        """
        if not publish:
            return
        from AGI.registry.runtime import build_builtin_capability_drafts, build_code_default_snapshot

        # Locked stage prompts share the same explicit startup migration as
        # executable built-ins.  Without this, an older persisted snapshot
        # would silently keep using the code fallback and the Registry could
        # not expose the actual released prompt version.
        locked_stage_prompts = tuple(
            item for item in build_code_default_snapshot().components
            if item.component_type == "prompt" and item.origin == "system" and item.config.get("locked")
        )
        for builtin in (*locked_stage_prompts, *build_builtin_capability_drafts()):
            existing = self.get_draft(builtin.component_id)
            if existing is None or (existing.origin == "system" and existing.config != builtin.config):
                self.store.save_draft(builtin)
            versions = self.store.versions_for(builtin.component_id)
            if versions and versions[-1].config == builtin.config and versions[-1].name == builtin.name:
                continue
            if builtin.component_type in ("tool", "mcp"):
                tested = self.test_draft(builtin.component_id)
                if not tested.get("ok"):
                    continue
            self.publish(builtin.component_id)

    def publish(self, component_id: str, *, require_current_test: bool = True) -> PublishResult:
        draft = self.get_draft(component_id)
        if draft is None:
            return PublishResult(applied=False, error="draft_not_found")
        if require_current_test and draft.component_type in ("tool", "mcp"):
            runs = self.store.test_runs_for(component_id)
            expected = hashlib.sha256(draft.model_dump_json().encode()).hexdigest()
            if not runs or runs[0].get("status") != "passed" or runs[0].get("result", {}).get("draft_fingerprint") != expected:
                return PublishResult(applied=False, error="component_test_required")
        errors = validate_draft(draft, self._published_lookup(excluding=component_id))
        if errors:
            return PublishResult(applied=False, error=errors[0].code)
        version = RegistryComponentVersion(**draft.model_dump(), version_id=uuid.uuid4().hex, version_number=len(self.store.versions_for(component_id)) + 1)
        current = self.store.current_snapshot()
        components = [item for item in current.components if item.component_id != component_id] + [draft]
        component_versions = {item.component_id: current.component_versions.get(item.component_id, "code-default") for item in current.components}
        component_versions[component_id] = version.version_id
        snapshot = RegistrySnapshot(snapshot_id=uuid.uuid4().hex, components=tuple(components), component_versions=component_versions)
        try:
            self.runtime.load(snapshot)
        except Exception:
            return PublishResult(applied=False, error="runtime_load_failed")
        try:
            self.store.apply(version, snapshot)
        except Exception:
            self.runtime.load(current)
            return PublishResult(applied=False, error="registry_commit_failed")
        return PublishResult(applied=True, snapshot=snapshot, version=version)

    def rollback(self, component_id: str, version_id: str) -> PublishResult:
        version = next((item for item in self.store.versions_for(component_id) if item.version_id == version_id), None)
        if version is None:
            return PublishResult(applied=False, error="version_not_found")
        self.store.save_draft(RegistryComponentDraft(**version.model_dump(exclude={"version_id", "version_number"})))
        # The source is an immutable version that already crossed the publish
        # boundary.  Requiring a fresh external MCP connection test would make
        # rollback unavailable precisely when a broken new connection must be
        # removed.
        return self.publish(component_id, require_current_test=False)

    def _published_lookup(self, excluding: str | None = None) -> dict[tuple[str, str], object]:
        return {(item.component_type, item.component_id): item for item in self.store.current_snapshot().components if item.component_id != excluding}
