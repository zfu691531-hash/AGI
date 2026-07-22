"""Sophie-owned MCP catalog and fixed local transports.

The public MCP boundary exposes only the fixed stdio catalog.  Agent Runtime
must go through ``ToolGateway`` for binding, confirmation and Trace semantics;
callers must not supply executables, argv, environments or shell commands.
"""

from Sophie.mcp.client import FixedStdioMCPClient, client_for

__all__ = ["FixedStdioMCPClient", "client_for"]
