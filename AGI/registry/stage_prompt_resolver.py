"""Resolve code-owned runtime stage prompts from a pinned Registry snapshot.

Stage prompts are deliberately *not* user-editable.  They are represented in
the Registry so their released version can be inspected, tested and copied,
while this resolver keeps the execution stage and the safe code fallback
owned by the runtime.
"""

from __future__ import annotations

from dataclasses import dataclass

from AGI.registry.schemas import RegistrySnapshot


@dataclass(frozen=True)
class ResolvedStagePrompt:
    component_id: str
    content: str
    version_id: str


class StagePromptResolver:
    """Read only locked, system-owned Prompt components from a snapshot."""

    def __init__(self, snapshot: RegistrySnapshot):
        self.snapshot = snapshot
        self._components = {item.component_id: item for item in snapshot.components}

    def resolve(self, component_id: str, fallback: str) -> ResolvedStagePrompt:
        item = self._components.get(component_id)
        if (
            item is None
            or item.component_type != "prompt"
            or item.origin != "system"
            or not item.config.get("locked", False)
            or not isinstance(item.config.get("content"), str)
        ):
            return ResolvedStagePrompt(component_id, fallback, "code-fallback")
        return ResolvedStagePrompt(
            component_id,
            item.config["content"],
            self.snapshot.component_versions.get(component_id, "code-default"),
        )

    def trace(self, *resolved: ResolvedStagePrompt) -> dict[str, str]:
        return {item.component_id: item.version_id for item in resolved}
