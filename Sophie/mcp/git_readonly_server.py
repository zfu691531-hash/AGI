import json
import subprocess
import sys
from pathlib import Path


TOOLS = [
    {"name": "git_status", "description": "查看授权仓库的当前分支和工作区状态", "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": True}},
    {"name": "git_log", "description": "查看授权仓库最近的提交记录", "inputSchema": {"type": "object", "properties": {"max_count": {"type": "integer", "minimum": 1, "maximum": 30}}}, "annotations": {"readOnlyHint": True}},
    {"name": "git_branches", "description": "列出授权仓库的本地分支", "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": True}},
    {"name": "git_diff_summary", "description": "查看工作区和暂存区的变更文件摘要", "inputSchema": {"type": "object", "properties": {}}, "annotations": {"readOnlyHint": True}},
]


def _git(root: Path, arguments: list[str]) -> str:
    completed = subprocess.run(
        ["git", "-C", str(root), "--no-pager", *arguments], capture_output=True, text=True,
        timeout=8, shell=False, check=False, env={"PATH": "/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin", "LC_ALL": "C.UTF-8"},
    )
    if completed.returncode:
        raise ValueError((completed.stderr or "git_command_failed").strip()[:500])
    return completed.stdout.strip()


def call_tool(root: Path, name: str, arguments: dict) -> str:
    if not (root / ".git").exists() and _git(root, ["rev-parse", "--is-inside-work-tree"]) != "true":
        raise ValueError("授权目录不是 Git 仓库")
    if name == "git_status":
        output = _git(root, ["status", "--short", "--branch", "--untracked-files=normal"])
        return output or "工作区干净。"
    if name == "git_log":
        count = max(1, min(int(arguments.get("max_count", 10)), 30))
        output = _git(root, ["log", f"-{count}", "--date=short", "--pretty=format:%h  %ad  %an  %s"])
        return output or "仓库还没有提交记录。"
    if name == "git_branches":
        output = _git(root, ["branch", "--format=%(if)%(HEAD)%(then)* %(else)  %(end)%(refname:short)"])
        return output or "没有本地分支。"
    if name == "git_diff_summary":
        unstaged = _git(root, ["diff", "--stat"])
        staged = _git(root, ["diff", "--cached", "--stat"])
        return f"未暂存变更：\n{unstaged or '无'}\n\n已暂存变更：\n{staged or '无'}"
    raise ValueError("mcp_tool_not_found")


def main() -> None:
    root = Path(sys.argv[1]).expanduser().resolve(strict=True)
    for line in sys.stdin:
        request = {}
        try:
            request = json.loads(line)
            method, request_id = request.get("method"), request.get("id")
            if method == "notifications/initialized":
                continue
            if method == "initialize":
                result = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {"listChanged": False}}, "serverInfo": {"name": "sophie-git-readonly", "version": "1.0.0"}}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                params = request.get("params", {})
                result = {"content": [{"type": "text", "text": call_tool(root, params.get("name", ""), params.get("arguments", {}))}], "isError": False}
            else:
                raise ValueError("method_not_found")
            response = {"jsonrpc": "2.0", "id": request_id, "result": result}
        except Exception as exc:
            response = {"jsonrpc": "2.0", "id": request.get("id"), "error": {"code": -32000, "message": str(exc)}}
        sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
