import json
import sys
from pathlib import Path


TOOLS = [
    {"name": "list_files", "description": "列出授权目录中的文件", "inputSchema": {"type": "object", "properties": {"relative_path": {"type": "string", "default": "."}}}, "annotations": {"readOnlyHint": True}},
    {"name": "read_text", "description": "读取授权目录中的 UTF-8 文本", "inputSchema": {"type": "object", "required": ["relative_path"], "properties": {"relative_path": {"type": "string"}}}, "annotations": {"readOnlyHint": True}},
    {"name": "search_files", "description": "按名称查找授权目录中的文件和文件夹", "inputSchema": {"type": "object", "required": ["query"], "properties": {"query": {"type": "string"}}}, "annotations": {"readOnlyHint": True}},
    {"name": "file_info", "description": "查看授权目录中单个文件或文件夹的信息", "inputSchema": {"type": "object", "required": ["relative_path"], "properties": {"relative_path": {"type": "string"}}}, "annotations": {"readOnlyHint": True}},
    {"name": "create_folder", "description": "在授权目录中创建文件夹", "inputSchema": {"type": "object", "required": ["relative_path"], "properties": {"relative_path": {"type": "string"}}}, "annotations": {"readOnlyHint": False, "destructiveHint": False}},
    {"name": "write_text", "description": "在授权目录中新建 UTF-8 文本文件（不覆盖已有文件）", "inputSchema": {"type": "object", "required": ["relative_path", "content"], "properties": {"relative_path": {"type": "string"}, "content": {"type": "string"}}}, "annotations": {"readOnlyHint": False, "destructiveHint": False}},
]


def safe_target(root: Path, relative: str) -> Path:
    if not relative.strip() or Path(relative).is_absolute():
        raise ValueError("只允许授权目录内的相对路径")
    target = (root / relative).resolve(strict=False)
    target.relative_to(root)
    return target


def call_tool(root: Path, name: str, arguments: dict) -> str:
    if name == "search_files":
        query = str(arguments.get("query", "")).strip().lower()
        if not query or len(query) > 100: raise ValueError("请输入 1 到 100 个字符的文件名关键词")
        matches = []
        for path in root.rglob("*"):
            relative = str(path.relative_to(root))
            if query in path.name.lower(): matches.append(relative + ("/" if path.is_dir() else ""))
            if len(matches) >= 50: break
        return "没有找到匹配项。" if not matches else "找到以下内容：\n" + "\n".join(f"- {item}" for item in matches)
    target = safe_target(root, str(arguments.get("relative_path", ".")))
    if name == "list_files":
        if not target.is_dir(): raise ValueError("目录不存在")
        names = sorted(path.name + ("/" if path.is_dir() else "") for path in target.iterdir())[:100]
        return "授权目录目前为空。" if not names else "授权目录中的内容：\n" + "\n".join(f"- {item}" for item in names)
    if name == "read_text":
        if not target.is_file(): raise ValueError("文件不存在")
        if target.stat().st_size > 1024 * 1024: raise ValueError("文件超过 1 MB 限制")
        return f"文件 {target.name} 的内容：\n\n{target.read_text(encoding='utf-8')[:20000]}"
    if name == "file_info":
        if not target.exists(): raise ValueError("文件或文件夹不存在")
        stat = target.stat()
        kind = "文件夹" if target.is_dir() else "文件"
        return f"名称：{target.name}\n类型：{kind}\n大小：{stat.st_size} 字节\n授权目录内路径：{target.relative_to(root)}"
    if name == "create_folder":
        target.mkdir(parents=False, exist_ok=True)
        return f"已在授权目录中创建文件夹：{target.name}。"
    if name == "write_text":
        content = str(arguments.get("content", ""))
        if target.exists(): raise ValueError("目标已存在；为避免覆盖，请使用新的文件名")
        if target.suffix.lower() not in {".txt", ".md", ".json", ".csv"}: raise ValueError("只允许新建 .txt、.md、.json 或 .csv 文本文件")
        encoded = content.encode("utf-8")
        if len(encoded) > 100 * 1024: raise ValueError("写入内容超过 100 KB 限制")
        if not target.parent.is_dir(): raise ValueError("父目录不存在")
        target.write_bytes(encoded)
        return f"已在授权目录中新建文本文件：{target.relative_to(root)}。"
    raise ValueError("mcp_tool_not_found")


def main() -> None:
    root = Path(sys.argv[1]).expanduser().resolve(strict=False)
    for line in sys.stdin:
        try:
            request = json.loads(line)
            method, request_id = request.get("method"), request.get("id")
            if method == "notifications/initialized": continue
            if method == "initialize":
                result = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {"listChanged": False}}, "serverInfo": {"name": "sophie-local-files", "version": "1.0.0"}}
            elif method == "tools/list": result = {"tools": TOOLS}
            elif method == "tools/call":
                params = request.get("params", {})
                result = {"content": [{"type": "text", "text": call_tool(root, params.get("name", ""), params.get("arguments", {}))}], "isError": False}
            else: raise ValueError("method_not_found")
            response = {"jsonrpc": "2.0", "id": request_id, "result": result}
        except Exception as exc:
            response = {"jsonrpc": "2.0", "id": request.get("id") if isinstance(request, dict) else None,
                        "error": {"code": -32000, "message": str(exc)}}
        sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
