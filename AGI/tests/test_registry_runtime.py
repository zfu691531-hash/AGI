from AGI.registry.runtime import RegistryRuntime, load_current_nonfatal
from AGI.registry.schemas import RegistrySnapshot


def test_request_keeps_snapshot_pinned_after_later_publish():
    runtime = RegistryRuntime(RegistrySnapshot(snapshot_id="snapshot-a", components=()))
    pinned = runtime.pin_request()
    runtime.load(RegistrySnapshot(snapshot_id="snapshot-b", components=()))
    assert pinned.snapshot_id == "snapshot-a"
    assert runtime.current_or_default().snapshot_id == "snapshot-b"


def test_uses_code_default_when_no_snapshot_is_loaded():
    fallback = RegistrySnapshot(snapshot_id="code-default", components=())
    runtime = RegistryRuntime(None, fallback=fallback)
    assert runtime.current_or_default().snapshot_id == "code-default"


def test_startup_store_failure_keeps_fallback():
    class Store:
        def current_snapshot(self):
            raise RuntimeError("db unavailable")
    fallback = RegistrySnapshot(snapshot_id="code-default", components=())
    runtime = RegistryRuntime(None, fallback=fallback)
    assert load_current_nonfatal(runtime, Store()) is False
    assert runtime.current_or_default().snapshot_id == "code-default"

