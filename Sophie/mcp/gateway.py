from dataclasses import dataclass

from AGI.skills.core.base import SkillContext, SkillResult
from AGI.skills.core.executor import SkillExecutor
from AGI.skills.core.registry import SkillRegistry


@dataclass(frozen=True)
class MCPToolCall:
    call_id: str
    tool_name: str


class LocalMCPGateway:
    """Minimal in-process MCP execution boundary for registered read-only skills."""

    server_id = "sophie-local-readonly"

    def __init__(self, registry: SkillRegistry, executor: SkillExecutor, allowed_tools: set[str] | None = None):
        self.registry = registry
        self.executor = executor
        self.allowed_tools = frozenset(allowed_tools or (skill.name for skill in registry.enabled()))

    def list_tools(self) -> tuple[str, ...]:
        return tuple(sorted(self.allowed_tools))

    def call(self, call: MCPToolCall, context: SkillContext) -> SkillResult:
        if call.tool_name not in self.allowed_tools or self.registry.get(call.tool_name) is None:
            return SkillResult(
                skill_name=call.tool_name,
                title=call.tool_name,
                content="该工具不在 Sophie MCP 白名单中。",
                success=False,
                error_msg="mcp_tool_not_allowed",
            )
        results = self.executor.execute([call.tool_name], context, trigger_source="agent:mcp")
        if results:
            return results[0]
        return SkillResult(
            skill_name=call.tool_name,
            title=call.tool_name,
            content="工具未返回结果。",
            success=False,
            error_msg="mcp_empty_result",
        )
