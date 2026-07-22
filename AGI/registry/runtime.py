from threading import RLock

from AGI.registry.schemas import RegistrySnapshot


def build_code_default_snapshot() -> RegistrySnapshot:
    from AGI.registry.schemas import RegistryComponentDraft
    components = (
        RegistryComponentDraft(component_id="default-chat", component_type="prompt", origin="system", name="Sophie 默认对话", config={"content": "你是 Sophie，本地优先的个人助手。", "scope": {"route": "chat"}}),
        RegistryComponentDraft(component_id="model", component_type="model", origin="system", name="本地 Qwen", config={"asset_ref": "qwen3:8b"}),
        RegistryComponentDraft(component_id="provider", component_type="provider", origin="system", name="本地 Ollama", config={"asset_ref": "ollama"}),
        RegistryComponentDraft(component_id="router", component_type="router", origin="system", name="默认路由", config={"asset_ref": "sophie-router"}),
        RegistryComponentDraft(component_id="tool", component_type="tool", origin="system", name="天气工具", config={"asset_ref": "weather"}),
        RegistryComponentDraft(component_id="sophie-mcp", component_type="mcp", origin="system", name="Sophie 本地只读 MCP", config={"asset_ref": "sophie-local-readonly", "mode": "read_only", "allowed_tools": ["datetime", "weather", "news_research"]}),
        RegistryComponentDraft(component_id="daily-ai-news", component_type="skill", origin="system", name="每日 AI 新闻", config={"input_schema": {"type": "object"}, "output_schema": {"type": "string"}, "steps": [{"component_type": "prompt", "component_id": "default-chat", "mode": "simulate"}]}),
        RegistryComponentDraft(component_id="trace", component_type="trace", origin="system", name="Trace 状态", config={"asset_ref": "message-metadata"}),
        RegistryComponentDraft(component_id="storage", component_type="storage", origin="system", name="Storage 状态", config={"asset_ref": "mysql"}),
    )
    return RegistrySnapshot(snapshot_id="code-default", components=components, component_versions={item.component_id: "code-default" for item in components})




class RegistryRuntime:
    """Thread-safe current snapshot holder; callers pin before request execution."""

    def __init__(self, current: RegistrySnapshot | None, fallback: RegistrySnapshot | None = None):
        self._current = current
        self._fallback = fallback
        self._lock = RLock()

    def load(self, snapshot: RegistrySnapshot) -> None:
        with self._lock:
            self._current = snapshot

    def current_or_default(self) -> RegistrySnapshot:
        with self._lock:
            if self._current is not None:
                return self._current
            if self._fallback is not None:
                return self._fallback
        raise RuntimeError("no registry snapshot or fallback is available")

    def pin_request(self) -> RegistrySnapshot:
        return self.current_or_default().model_copy(deep=True)


registry_runtime = RegistryRuntime(None, fallback=build_code_default_snapshot())


def load_current_nonfatal(runtime: RegistryRuntime, store) -> bool:
    try:
        runtime.load(store.current_snapshot())
        return True
    except Exception:
        return False
