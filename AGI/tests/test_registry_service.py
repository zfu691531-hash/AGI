from AGI.registry.schemas import RegistryComponentDraft, RegistrySnapshot
from AGI.registry.service import InMemoryRegistryStore, RegistryService
from AGI.models.db.registry import AGIRegistryComponent, AGIRegistrySnapshot, AGIRegistryTestRun, AGIRegistryVersion
from unittest.mock import patch
from AGI.registry.service import MySQLRegistryStore


class Runtime:
    def __init__(self, snapshot):
        self.snapshot = snapshot
        self.fail_next_load = False

    def load(self, snapshot):
        if self.fail_next_load:
            self.fail_next_load = False
            raise RuntimeError("load failed")
        self.snapshot = snapshot


def draft(content="draft"):
    return RegistryComponentDraft(component_id="prompt-writing", component_type="prompt", origin="user", name="Writing", config={"content": content, "scope": {"route": "chat"}})


def test_saving_draft_does_not_change_current_snapshot():
    old = RegistrySnapshot(snapshot_id="snapshot-old", components=())
    service = RegistryService(InMemoryRegistryStore(current=old), Runtime(old))
    service.save_draft(draft())
    assert service.get_current_snapshot().snapshot_id == "snapshot-old"


def test_loader_failure_keeps_old_snapshot_and_draft():
    old = RegistrySnapshot(snapshot_id="snapshot-old", components=())
    runtime = Runtime(old)
    runtime.fail_next_load = True
    service = RegistryService(InMemoryRegistryStore(current=old), runtime)
    service.save_draft(draft())
    result = service.publish("prompt-writing")
    assert result.applied is False
    assert service.get_current_snapshot().snapshot_id == "snapshot-old"
    assert service.get_draft("prompt-writing").config["content"] == "draft"


def test_rollback_republishes_historical_content_into_new_snapshot():
    old = RegistrySnapshot(snapshot_id="snapshot-old", components=())
    service = RegistryService(InMemoryRegistryStore(current=old), Runtime(old))
    service.save_draft(draft("first"))
    first = service.publish("prompt-writing")
    assert first.snapshot.component_versions["prompt-writing"] == first.version.version_id
    service.save_draft(draft("second"))
    service.publish("prompt-writing")
    rollback = service.rollback("prompt-writing", first.version.version_id)
    assert rollback.applied is True
    assert rollback.snapshot.snapshot_id != first.snapshot.snapshot_id
    assert rollback.snapshot.components[0].config["content"] == "first"


def test_registry_tables_encode_mutable_drafts_and_immutable_history():
    assert "UNIQUE KEY `uk_component_id`" in AGIRegistryComponent.create_table_sql
    assert "`draft_json` MEDIUMTEXT" in AGIRegistryComponent.create_table_sql
    assert "UNIQUE KEY `uk_version_id`" in AGIRegistryVersion.create_table_sql
    assert "UNIQUE KEY `uk_snapshot_id`" in AGIRegistrySnapshot.create_table_sql
    assert "`is_current` TINYINT(1)" in AGIRegistrySnapshot.create_table_sql


def test_mysql_draft_save_is_idempotent_when_content_is_unchanged():
    item = draft("same")
    row = AGIRegistryComponent(component_id=item.component_id, component_type=item.component_type, origin=item.origin, name=item.name, draft_json=item.model_dump_json())
    with patch.object(AGIRegistryComponent, "find_one_by", side_effect=[row, row]), patch.object(AGIRegistryComponent, "update", return_value=False):
        MySQLRegistryStore().save_draft(item)


def test_mysql_test_runs_use_stable_created_at_and_id_order():
    class Database:
        def __init__(self):
            self.sql = ""

        def execute(self, sql, params):
            self.sql = sql
            assert params == ("prompt-writing",)
            return []

    db = Database()
    with patch.object(AGIRegistryTestRun, "get_db_connection", return_value=db), patch.object(
        AGIRegistryTestRun, "get_table_name_with_db", return_value="agi_registry_test_runs"
    ):
        assert MySQLRegistryStore().test_runs_for("prompt-writing") == []
    assert "ORDER BY created_at DESC, id DESC LIMIT 20" in db.sql
