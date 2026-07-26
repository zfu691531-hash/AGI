"""Bounded, auditable v1 Skill recipe execution.

This is deliberately not a workflow engine: no code, branches, loops, or
model-selected context access.  The caller supplies the already-authorized
ContextPack text and all side effects cross the Capability Gateway.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass

from AGI.registry.schemas import RegistryComponentDraft, RegistrySnapshot
from AGI.services.tool_gateway import PendingToolConfirmation, ToolGateway
from AGI.skills.core.base import SkillContext


V1_STAGES = ("retrieve_context", "prompt", "tool", "format_output")


@dataclass(frozen=True)
class PipelineResult:
    text: str
    steps: list[dict]


class SkillPipeline:
    def __init__(self, skill_registry, gateway: ToolGateway):
        self.skill_registry = skill_registry
        self.gateway = gateway

    @staticmethod
    def is_v1_recipe(config: dict) -> bool:
        return [item.get("stage") for item in config.get("steps", [])] == list(V1_STAGES)

    def execute(self, skill: RegistryComponentDraft, *, user_id: str, session_uuid: str,
                message_uuid: str, user_text: str, context_text: str, resolved, snapshot: RegistrySnapshot,
                registry_trace: dict, permission_mode: str):
        if not self.is_v1_recipe(skill.config):
            raise ValueError("unsupported_skill_pipeline")
        by_id = {item.component_id: item for item in snapshot.components}
        recipe = skill.config["steps"]
        context = context_text[: int(recipe[0].get("budget", 6000))]
        prompt_component = by_id.get(recipe[1].get("component_id"))
        tool_component = by_id.get(recipe[2].get("component_id"))
        formatter_component = by_id.get(recipe[3].get("component_id"))
        if not all((prompt_component, tool_component, formatter_component)):
            raise ValueError("skill_dependency_missing")
        prompt = str(prompt_component.config.get("content", "{request}\n{context}"))
        rendered = prompt.replace("{request}", user_text).replace("{context}", context)
        implementation = str(tool_component.config.get("implementation_ref") or tool_component.config.get("asset_ref") or "")
        if tool_component.component_type == "mcp":
            operation = str(recipe[2].get("operation") or "")
            response = self.gateway.invoke_mcp(user_id, session_uuid, message_uuid, resolved, snapshot, registry_trace,
                                               tool_component.component_id, operation,
                                               dict(recipe[2].get("arguments") or {}), permission_mode)
            if isinstance(response, PendingToolConfirmation):
                return response
            output = response.answer
            tool_steps = response.skill_runs
        else:
            implementation = str(recipe[2].get("operation") or implementation)
            response = self.gateway.invoke_tool(user_id, session_uuid, message_uuid, resolved, snapshot,
                                                tool_component.component_id, implementation,
                                                str(recipe[2].get("input") or user_text))
            output, tool_steps = response.answer, response.skill_runs
        formatter = str(formatter_component.config.get("implementation_ref") or formatter_component.config.get("asset_ref") or "")
        if formatter and (formatter_skill := self.skill_registry.get(formatter)):
            formatted = formatter_skill.run(SkillContext(user_id=user_id, session_uuid=session_uuid,
                                                         message_uuid=message_uuid, user_input=output)).content
        else:
            formatted = output
        trace = [
            {"run_uuid": uuid.uuid4().hex, "skill_name": skill.component_id, "title": "Skill · retrieve_context",
             "status": "success", "success": True, "duration_ms": 0, "context_provider": True,
             "context_chars": len(context)},
            {"run_uuid": uuid.uuid4().hex, "skill_name": skill.component_id, "title": "Skill · prompt",
             "status": "success", "success": True, "duration_ms": 0, "component_id": prompt_component.component_id},
            *tool_steps,
            {"run_uuid": uuid.uuid4().hex, "skill_name": skill.component_id, "title": "Skill · format_output",
             "status": "success", "success": True, "duration_ms": 0, "component_id": formatter_component.component_id},
        ]
        return PipelineResult(formatted, trace)
