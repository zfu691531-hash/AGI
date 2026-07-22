import json
import subprocess
import sys
from pathlib import Path


class FixedStdioMCPClient:
    """Fixed catalog client: no user supplied executable, argv, environment, or shell."""

    module_name = ""

    def __init__(self, root_path: str, timeout_ms: int = 10000):
        self.root_path = str(Path(root_path).expanduser().resolve(strict=False))
        self.timeout = max(0.1, min(timeout_ms, 60000) / 1000)

    def _session(self, method: str, params: dict | None = None):
        process = subprocess.Popen(
            [sys.executable, "-m", self.module_name, self.root_path],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            shell=False, start_new_session=True,
        )
        try:
            initialize = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "sophie", "version": "0.1"}}}
            request = {"jsonrpc": "2.0", "id": 2, "method": method, "params": params or {}}
            payload = "\n".join((json.dumps(initialize), json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}), json.dumps(request))) + "\n"
            stdout, stderr = process.communicate(payload, timeout=self.timeout)
        except subprocess.TimeoutExpired as exc:
            process.kill(); process.communicate()
            raise TimeoutError("mcp_connection_timeout") from exc
        lines = [json.loads(line) for line in stdout.splitlines() if line.strip()]
        response = next((item for item in lines if item.get("id") == 2), None)
        if response is None: raise RuntimeError(stderr.strip() or "mcp_connection_failed")
        if response.get("error"): raise RuntimeError(response["error"].get("message", "mcp_execution_failed"))
        return response["result"]

    def discover(self):
        return self._session("tools/list")["tools"]

    def call(self, name: str, arguments: dict):
        result = self._session("tools/call", {"name": name, "arguments": arguments})
        return "\n".join(item.get("text", "") for item in result.get("content", ()) if item.get("type") == "text")


class LocalFilesMCPClient(FixedStdioMCPClient):
    module_name = "Sophie.mcp.local_files_server"


class GitReadOnlyMCPClient(FixedStdioMCPClient):
    module_name = "Sophie.mcp.git_readonly_server"


def client_for(server_definition_id: str, root_path: str, timeout_ms: int = 10000) -> FixedStdioMCPClient:
    clients = {
        "sophie-local-files": LocalFilesMCPClient,
        "sophie-git-readonly": GitReadOnlyMCPClient,
    }
    try:
        client_type = clients[server_definition_id]
    except KeyError as exc:
        raise ValueError("unsupported_mcp_server") from exc
    return client_type(root_path, timeout_ms)
