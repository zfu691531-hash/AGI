from AGI.registry.runtime import RegistryRuntime, build_code_default_snapshot
from AGI.registry.service import InMemoryRegistryStore, RegistryService


def test_startup_bootstrap_publishes_locked_stage_prompts_for_old_snapshot():
    runtime = RegistryRuntime(build_code_default_snapshot().model_copy(update={"components": (), "component_versions": {}}))
    store = InMemoryRegistryStore(runtime.current_or_default())
    service = RegistryService(store, runtime)

    service.ensure_builtin_capabilities(publish=True)

    published = {item.component_id for item in store.current_snapshot().components}
    assert {"default-chat", "knowledge-citation-policy", "memory-extractor-policy", "memory-verifier-policy", "memory-critic-policy"}.issubset(published)
    assert all(store.versions_for(component_id) for component_id in published if component_id.endswith("policy") or component_id == "default-chat")
