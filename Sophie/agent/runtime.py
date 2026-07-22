import time
import uuid
from dataclasses import dataclass

from AGI.skills.core.base import SkillContext, SkillResult
from Sophie.mcp.gateway import LocalMCPGateway, MCPToolCall


@dataclass(frozen=True)
class AgentRunResult:
    results: tuple[SkillResult, ...]
    trace: dict


class SophieAgentLoop:
    """Bounded observation/replan loop over an audited, read-only MCP gateway."""

    def __init__(self, gateway: LocalMCPGateway, max_iterations: int = 4):
        self.gateway = gateway
        self.max_iterations = max(1, max_iterations)

    def run(self, context: SkillContext, requested_tools: list[str]) -> AgentRunResult:
        pending = list(dict.fromkeys(requested_tools))
        results: list[SkillResult] = []
        calls: list[dict] = []
        iterations = 0
        stop_reason = "completed"

        while pending and iterations < self.max_iterations:
            iterations += 1
            # Replan after every observation: failed dependencies stop the chain;
            # otherwise select the next still-pending allowlisted tool.
            if results and not results[-1].success:
                stop_reason = "tool_failed"
                break
            tool_name = pending.pop(0)
            call = MCPToolCall(call_id=uuid.uuid4().hex, tool_name=tool_name)
            started = time.monotonic()
            result = self.gateway.call(call, context)
            duration_ms = int((time.monotonic() - started) * 1000)
            results.append(result)
            calls.append({
                "call_id": call.call_id,
                "transport": "mcp",
                "server": self.gateway.server_id,
                "tool": tool_name,
                "status": "success" if result.success else "failed",
                "duration_ms": duration_ms,
                "source_count": len(result.sources),
            })

        if pending and stop_reason == "completed":
            stop_reason = "iteration_limit"
        return AgentRunResult(
            results=tuple(results),
            trace={
                "version": "agent-loop-v1",
                "max_iterations": self.max_iterations,
                "iterations": iterations,
                "stop_reason": stop_reason,
                "calls": calls,
            },
        )
