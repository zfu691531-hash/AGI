"""Deterministic, policy-owned prompt composition for Registry components.

The Registry stores text, but it does not get to decide the execution order.
In particular, a user-owned prompt is a preference segment and can never
replace a system-owned stage prompt.  Runtime safety and permission gates stay
in code and are supplied to :meth:`PromptComposer.compose_bundle` by the
runtime; they are intentionally not Registry-editable content.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from AGI.registry.schemas import PromptComposition, RegistryComponentDraft, RegistrySnapshot, RequestScope


PROMPT_SEGMENT_ORDER = (
    "system_safety",
    "agent_personality",
    "system_stage",
    "skill",
    "user_preference",
    "structured_context",
    "capability_schema",
    "user_request",
)
_SEGMENT_INDEX = {name: index for index, name in enumerate(PROMPT_SEGMENT_ORDER)}
_USER_SEGMENTS = {"user_preference"}


@dataclass(frozen=True)
class ComposedPromptBundle:
    """Small Registry adapter until the runtime contract consumes this directly."""

    segments: tuple[tuple[str, str, str | None], ...]

    @property
    def content(self) -> str:
        return "\n\n".join(content for _, content, _ in self.segments if content)

    @property
    def prompt_ids(self) -> tuple[str, ...]:
        return tuple(component_id for component_id, _, _ in self.segments if component_id)


def _matches(scope: dict, request: RequestScope) -> bool:
    return all(value in (None, "", getattr(request, key, None)) for key, value in scope.items())


def prompt_segment(item: RegistryComponentDraft) -> str:
    """Return a safe segment for a published prompt component.

    User components are constrained to preferences even if old drafts contain a
    now-reserved ``segment`` value.  This makes the migration safe by default.
    """
    configured = str(item.config.get("segment", "")).strip()
    if item.origin == "user":
        return "user_preference"
    return configured if configured in _SEGMENT_INDEX and configured not in _USER_SEGMENTS else "system_stage"


class PromptComposer:
    """The sole prompt ordering policy used by Registry compatibility callers."""

    def registry_bundle(
        self,
        snapshot: RegistrySnapshot,
        request_scope: RequestScope,
        component_ids: tuple[str, ...] | None = None,
    ) -> ComposedPromptBundle:
        allowed = set(component_ids) if component_ids is not None else None
        selected: list[tuple[int, int, RegistryComponentDraft]] = []
        for original_index, item in enumerate(snapshot.components):
            if item.component_type != "prompt" or (allowed is not None and item.component_id not in allowed):
                continue
            if not _matches(item.config.get("scope", {}), request_scope):
                continue
            selected.append((_SEGMENT_INDEX[prompt_segment(item)], original_index, item))
        selected.sort(key=lambda value: (value[0], value[1]))
        return ComposedPromptBundle(tuple(
            (item.component_id, str(item.config.get("content", "")), snapshot.component_versions.get(item.component_id))
            for _, _, item in selected
        ))

    def compose_registry(
        self, snapshot: RegistrySnapshot, request_scope: RequestScope,
        component_ids: tuple[str, ...] | None = None,
    ) -> PromptComposition:
        bundle = self.registry_bundle(snapshot, request_scope, component_ids)
        return PromptComposition(prompt_ids=bundle.prompt_ids, content=bundle.content)

    def compose_bundle(self, segments: Iterable[tuple[str, str, str | None]]) -> ComposedPromptBundle:
        """Compose runtime-owned and Registry-owned segments in fixed order.

        Each tuple is ``(segment_name, content, component_id)``.  Unknown
        segment names are rejected instead of being allowed to leapfrog safety.
        """
        materialized = list(segments)
        if any(segment not in _SEGMENT_INDEX for segment, _, _ in materialized):
            raise ValueError("unknown_prompt_segment")
        materialized.sort(key=lambda value: _SEGMENT_INDEX[value[0]])
        return ComposedPromptBundle(tuple((component_id or "", content, None) for _, content, component_id in materialized))


prompt_composer = PromptComposer()
