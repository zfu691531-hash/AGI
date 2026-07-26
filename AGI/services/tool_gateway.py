import copy
import hashlib
import json
import re
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from threading import RLock

from AGI.registry.schemas import RegistrySnapshot
from AGI.services.agent_runtime import ResolvedAgent
from Sophie.services.request_orchestrator import DirectResponse
from AGI.skills.builtin import CalculatorSkill, DateTimeSkill
from AGI.skills.core.base import SkillContext


@dataclass(frozen=True)
class PendingToolConfirmation:
    confirmation_id: str
    user_id: str
    session_uuid: str
    message_uuid: str
    agent_trace: dict
    registry_trace: dict
    component_id: str
    component_version_id: str
    component_config: dict
    component_config_digest: str
    tool_name: str
    arguments: dict
    summary: str
    expires_at: float


class ToolGateway:
    """Single safe execution boundary for Sophie-owned and catalogued MCP tools."""

    _pending: dict[str, PendingToolConfirmation] = {}
    # A write confirmation is deliberately one-shot.  This extra ledger makes
    # retries of the same message safe when an HTTP client reconnects after a
    # successful response was lost.
    _idempotent_writes: dict[str, DirectResponse] = {}
    _lock = RLock()

    @staticmethod
    def _component(snapshot: RegistrySnapshot, component_ids: tuple[str, ...], kind: str):
        allowed = set(component_ids)
        return next((item for item in snapshot.components if item.component_type == kind and item.component_id in allowed), None)

    def supports_weather(self, resolved: ResolvedAgent, snapshot: RegistrySnapshot) -> bool:
        allowed = set(resolved.tool_component_ids)
        return any(item.component_type == "tool" and item.component_id in allowed and
                   (item.config.get("implementation_ref") or item.config.get("asset_ref")) == "weather"
                   for item in snapshot.components)

    def plan_tool(self, user_id: str, session_uuid: str, message_uuid: str, text: str,
                  resolved: ResolvedAgent, snapshot: RegistrySnapshot):
        allowed = set(resolved.tool_component_ids)
        implementations = {item.config.get("implementation_ref") or item.config.get("asset_ref"): item
                           for item in snapshot.components if item.component_type == "tool" and item.component_id in allowed}
        lowered = text.lower()
        selected = None
        if "calculator" in implementations and any(token in lowered for token in CalculatorSkill.trigger_keywords):
            selected = (implementations["calculator"], CalculatorSkill())
        elif "datetime" in implementations and any(token in lowered for token in DateTimeSkill.trigger_keywords):
            selected = (implementations["datetime"], DateTimeSkill())
        if selected is None:
            return None
        item, implementation = selected
        started = time.monotonic()
        result = implementation.run(SkillContext(user_id=user_id, session_uuid=session_uuid,
                                                  message_uuid=message_uuid, user_input=text))
        duration = int((time.monotonic() - started) * 1000)
        status = "success" if result.success else "failed"
        return DirectResponse(answer=result.content, route="runtime_tool", provider="sophie-tool",
                              skill_runs=[self._tool_step(item.component_id, implementation.name, status, duration, result.error_msg)])

    def invoke_tool(self, user_id: str, session_uuid: str, message_uuid: str, resolved: ResolvedAgent,
                    snapshot: RegistrySnapshot, component_id: str, operation: str, user_input: str) -> DirectResponse:
        """Gateway entry for registry Tools; only audited built-ins may cross it."""
        if component_id not in set(resolved.tool_component_ids):
            raise ValueError("agent_capability_not_allowed")
        item = next((entry for entry in snapshot.components if entry.component_type == "tool" and entry.component_id == component_id), None)
        implementation = (item.config.get("implementation_ref") or item.config.get("asset_ref")) if item else None
        if implementation != operation or operation not in {"calculator", "datetime"}:
            raise ValueError("tool_not_allowed")
        if operation == "calculator" and not isinstance(user_input, str):
            raise ValueError("tool_invalid_argument:expression")
        skill = CalculatorSkill() if operation == "calculator" else DateTimeSkill()
        started = time.monotonic()
        result = skill.run(SkillContext(user_id=user_id, session_uuid=session_uuid,
                                        message_uuid=message_uuid, user_input=user_input))
        return DirectResponse(answer=result.content, route="runtime_tool", provider="sophie-tool", success=result.success,
                              error_msg=result.error_msg, skill_runs=[self._tool_step(
                                  component_id, operation, "success" if result.success else "failed",
                                  int((time.monotonic() - started) * 1000), result.error_msg)])

    def plan_mcp(self, user_id: str, session_uuid: str, message_uuid: str, text: str,
                 resolved: ResolvedAgent, snapshot: RegistrySnapshot, registry_trace: dict,
                 permission_mode: str = "unset"):
        allowed = set(resolved.mcp_component_ids)
        candidates = [entry for entry in snapshot.components if entry.component_type == "mcp" and entry.component_id in allowed]
        git_intent = any(word in text.lower() for word in ("git", "仓库", "提交记录", "工作区", "分支"))
        preferred_server = "sophie-git-readonly" if git_intent else "sophie-local-files"
        item = next((entry for entry in candidates if entry.config.get("server_definition_id") == preferred_server), None)
        if item is None:
            return None
        lowered = text.lower()
        enabled = set(item.config.get("enabled_tools", ()))
        if item.config.get("server_definition_id") == "sophie-git-readonly":
            if any(word in lowered for word in ("状态", "工作区", "改了什么")) and "git_status" in enabled:
                return self._execute(item.component_id, item.config, "git_status", {})
            if any(word in lowered for word in ("提交记录", "最近提交", "commit", "日志")) and "git_log" in enabled:
                count_match = re.search(r"最近\s*(\d+)\s*(?:条|个|次)", text)
                return self._execute(item.component_id, item.config, "git_log", {"max_count": min(int(count_match.group(1)), 30) if count_match else 10})
            if "分支" in lowered and "git_branches" in enabled:
                return self._execute(item.component_id, item.config, "git_branches", {})
            if any(word in lowered for word in ("变更摘要", "diff", "改动摘要")) and "git_diff_summary" in enabled:
                return self._execute(item.component_id, item.config, "git_diff_summary", {})
            return None
        if any(word in lowered for word in ("列出", "看看", "有哪些", "查看目录")) and any(word in lowered for word in ("文件", "目录")) and "list_files" in enabled:
            arguments = {"relative_path": "."}
            if self._requires_confirmation(False, item.config, permission_mode):
                return self._create_pending(user_id, session_uuid, message_uuid, resolved, registry_trace, item, snapshot, "list_files", arguments, "列出授权目录中的文件")
            return self._execute(item.component_id, item.config, "list_files", arguments)
        if any(word in lowered for word in ("读取", "打开内容", "文件内容")) and "read_text" in enabled:
            name = self._quoted_or_tail(text, ("读取", "文件内容"))
            if name:
                arguments = {"relative_path": name}
                if self._requires_confirmation(False, item.config, permission_mode):
                    return self._create_pending(user_id, session_uuid, message_uuid, resolved, registry_trace, item, snapshot, "read_text", arguments, f"读取授权目录中的文件“{name}”")
                return self._execute(item.component_id, item.config, "read_text", arguments)
        if any(word in lowered for word in ("搜索文件", "查找文件", "找文件")) and "search_files" in enabled:
            query = self._quoted_or_tail(text, ("搜索文件", "查找文件", "找文件"))
            if query:
                arguments = {"query": query}
                if self._requires_confirmation(False, item.config, permission_mode):
                    return self._create_pending(user_id, session_uuid, message_uuid, resolved, registry_trace, item, snapshot, "search_files", arguments, f"在授权目录中查找“{query}”")
                return self._execute(item.component_id, item.config, "search_files", arguments)
        if any(word in lowered for word in ("文件信息", "文件详情")) and "file_info" in enabled:
            name = self._quoted_or_tail(text, ("文件信息", "文件详情"))
            if name:
                arguments = {"relative_path": name}
                if self._requires_confirmation(False, item.config, permission_mode):
                    return self._create_pending(user_id, session_uuid, message_uuid, resolved, registry_trace, item, snapshot, "file_info", arguments, f"查看授权目录中“{name}”的信息")
                return self._execute(item.component_id, item.config, "file_info", arguments)
        if any(word in lowered for word in ("创建", "新建")) and any(word in lowered for word in ("文件夹", "目录")) and "create_folder" in enabled:
            name = self._folder_name(text)
            if not name:
                return DirectResponse(answer="请告诉我要创建的文件夹名称。", route="mcp_tool", provider="sophie-mcp")
            arguments = {"relative_path": name}
            if self._requires_confirmation(True, item.config, permission_mode):
                return self._create_pending(user_id, session_uuid, message_uuid, resolved, registry_trace, item, snapshot, "create_folder", arguments, f"在授权目录中创建文件夹“{name}”")
            return self._execute(item.component_id, item.config, "create_folder", arguments)
        if any(word in lowered for word in ("写入文件", "新建文件")) and "write_text" in enabled:
            match = re.search(r"(?:写入文件|新建文件)[“\"']([^”\"']+)[”\"']\s*[:：]\s*(.+)", text, re.S)
            if not match:
                return DirectResponse(answer="请使用“写入文件‘文件名.txt’：内容”的格式。", route="mcp_tool", provider="sophie-mcp")
            arguments = {"relative_path": match.group(1).strip(), "content": match.group(2).strip()}
            if self._requires_confirmation(True, item.config, permission_mode):
                return self._create_pending(user_id, session_uuid, message_uuid, resolved, registry_trace, item, snapshot, "write_text", arguments, f"在授权目录中新建文本文件“{arguments['relative_path']}”")
            return self._execute(item.component_id, item.config, "write_text", arguments)
        return None

    def invoke_mcp(self, user_id: str, session_uuid: str, message_uuid: str,
                   resolved: ResolvedAgent, snapshot: RegistrySnapshot, registry_trace: dict,
                   component_id: str, tool_name: str, arguments: dict,
                   permission_mode: str = "unset"):
        """Execute one model-selected MCP tool after binding, allowlist and permission checks."""
        if component_id not in set(resolved.mcp_component_ids):
            raise ValueError("agent_capability_not_allowed")
        item = next((entry for entry in snapshot.components
                     if entry.component_type == "mcp" and entry.component_id == component_id), None)
        if item is None or tool_name not in set(item.config.get("enabled_tools", ())):
            raise ValueError("mcp_tool_not_allowed")
        self._validate_mcp_arguments(tool_name, arguments)
        write_tools = {"create_folder", "write_text"}
        is_write = tool_name in write_tools
        if self._requires_confirmation(is_write, item.config, permission_mode):
            summary = self._confirmation_summary(item.name, tool_name, arguments)
            return self._create_pending(user_id, session_uuid, message_uuid, resolved, registry_trace,
                                        item, snapshot, tool_name, arguments, summary)
        return self._execute(component_id, item.config, tool_name, arguments,
                             idempotency_key=self._idempotency_key(user_id, session_uuid, message_uuid,
                                                                    component_id, tool_name, arguments) if is_write else None)

    def resolve(self, confirmation_id: str, user_id: str, allow: bool, snapshot: RegistrySnapshot):
        with self._lock:
            pending = self._pending.pop(confirmation_id, None)
        if pending is None or pending.user_id != user_id:
            raise ValueError("tool_confirmation_expired")
        if pending.expires_at < time.time():
            raise ValueError("tool_confirmation_expired")
        if not allow:
            return pending, DirectResponse(
                answer="已拒绝，本次操作没有执行。", route="mcp_tool", provider="sophie-mcp",
                skill_runs=[self._step(pending.component_id, pending.tool_name, "denied", 0, "用户拒绝")],
                success=False, error_msg="用户拒绝",
            )
        item = next((entry for entry in snapshot.components if entry.component_id == pending.component_id and entry.component_type == "mcp"), None)
        if item is None:
            raise ValueError("component_version_missing")
        current_version = snapshot.component_versions.get(pending.component_id, "")
        current_digest = self._config_digest(item.config)
        if current_version != pending.component_version_id or current_digest != pending.component_config_digest:
            raise ValueError("tool_confirmation_configuration_changed")
        return pending, self._execute(
            pending.component_id, pending.component_config, pending.tool_name, pending.arguments,
            idempotency_key=self._idempotency_key(pending.user_id, pending.session_uuid, pending.message_uuid,
                                                   pending.component_id, pending.tool_name, pending.arguments),
        )

    def list_pending(self, user_id: str, session_uuid: str | None = None):
        now = time.time()
        with self._lock:
            expired = [key for key, value in self._pending.items() if value.expires_at < now]
            for key in expired:
                self._pending.pop(key, None)
            return [value for value in self._pending.values() if value.user_id == user_id and (session_uuid is None or value.session_uuid == session_uuid)]

    def _create_pending(self, user_id, session_uuid, message_uuid, resolved, registry_trace,
                        item, snapshot, tool_name, arguments, summary):
        component_config = copy.deepcopy(item.config)
        pending = PendingToolConfirmation(
            confirmation_id=uuid.uuid4().hex, user_id=user_id, session_uuid=session_uuid,
            message_uuid=message_uuid, agent_trace=resolved.trace, registry_trace=registry_trace,
            component_id=item.component_id,
            component_version_id=snapshot.component_versions.get(item.component_id, ""),
            component_config=component_config,
            component_config_digest=self._config_digest(component_config),
            tool_name=tool_name, arguments=copy.deepcopy(arguments),
            summary=summary, expires_at=time.time() + 600,
        )
        with self._lock:
            self._pending[pending.confirmation_id] = pending
        return pending

    @staticmethod
    def _requires_confirmation(is_write: bool, config: dict, permission_mode: str) -> bool:
        component = config.get("confirmation_policy", "confirm_writes")
        if component == "confirm_all" or permission_mode == "confirm_all":
            return True
        if is_write and (component == "confirm_writes" or permission_mode in ("unset", "confirm_writes")):
            return True
        return False

    def _execute(self, component_id: str, config: dict, tool_name: str, arguments: dict,
                 idempotency_key: str | None = None) -> DirectResponse:
        self._validate_mcp_arguments(tool_name, arguments)
        if idempotency_key:
            with self._lock:
                prior = self._idempotent_writes.get(idempotency_key)
            if prior is not None:
                # Preserve the user-visible answer, but make replay auditable.
                return DirectResponse(answer=prior.answer, route=prior.route, provider=prior.provider,
                                      sources=prior.sources, success=prior.success, error_msg=prior.error_msg,
                                      skill_runs=[{**step, "idempotent_replay": True} for step in prior.skill_runs])
        started = time.monotonic()
        try:
            from Sophie.mcp.client import client_for
            answer = client_for(str(config["server_definition_id"]), str(config["root_path"]), int(config.get("timeout_ms", 10000))).call(tool_name, arguments)
            duration = int((time.monotonic() - started) * 1000)
            response = DirectResponse(answer=answer, route="mcp_tool", provider="sophie-mcp",
                                      skill_runs=[self._step(component_id, tool_name, "success", duration,
                                                            component_version=config.get("version_id"))])
            if idempotency_key:
                with self._lock:
                    self._idempotent_writes[idempotency_key] = response
            return response
        except (OSError, UnicodeError, ValueError, RuntimeError, TimeoutError) as exc:
            duration = int((time.monotonic() - started) * 1000)
            return DirectResponse(
                answer=f"MCP 工具没有执行：{exc}", route="mcp_tool", provider="sophie-mcp",
                skill_runs=[self._step(component_id, tool_name, "failed", duration, str(exc))],
                success=False, error_msg=str(exc),
            )

    @staticmethod
    def _config_digest(config: dict) -> str:
        payload = json.dumps(config, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @staticmethod
    def _idempotency_key(user_id: str, session_uuid: str, message_uuid: str, component_id: str,
                         tool_name: str, arguments: dict) -> str:
        payload = json.dumps(arguments, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(f"{user_id}|{session_uuid}|{message_uuid}|{component_id}|{tool_name}|{payload}".encode()).hexdigest()

    @staticmethod
    def _validate_mcp_arguments(tool_name: str, arguments: dict) -> None:
        """Small locked schema gate; model output is never passed through unchecked."""
        if not isinstance(arguments, dict):
            raise ValueError("mcp_arguments_must_be_object")
        required = {
            "read_text": ("relative_path",), "file_info": ("relative_path",),
            "search_files": ("query",), "create_folder": ("relative_path",),
            "write_text": ("relative_path", "content"),
        }.get(tool_name, ())
        for name in required:
            if not isinstance(arguments.get(name), str) or not arguments[name].strip():
                raise ValueError(f"mcp_invalid_argument:{name}")
        if tool_name == "git_log" and "max_count" in arguments:
            value = arguments["max_count"]
            if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 30:
                raise ValueError("mcp_invalid_argument:max_count")

    @staticmethod
    def _safe_target(root: Path, relative: str) -> Path:
        if not relative.strip() or Path(relative).is_absolute():
            raise ValueError("只允许授权目录内的相对路径")
        target = (root / relative).resolve(strict=False)
        try:
            target.relative_to(root)
        except ValueError as exc:
            raise ValueError("路径超出授权目录") from exc
        return target

    @staticmethod
    def _quoted_or_tail(text: str, markers: tuple[str, ...]) -> str | None:
        quoted = re.search(r"[“\"']([^”\"']+)[”\"']", text)
        if quoted:
            return quoted.group(1).strip()
        for marker in markers:
            if marker in text:
                value = text.split(marker, 1)[1].strip().removeprefix("文件").strip()
                return value or None
        return None

    @classmethod
    def _folder_name(cls, text: str) -> str | None:
        quoted = re.search(r"[“\"']([^”\"']+)[”\"']", text)
        if quoted:
            return quoted.group(1).strip()
        value = cls._quoted_or_tail(text, ("创建", "新建"))
        if not value:
            return None
        return re.sub(r"(?:文件夹|目录)$", "", value).strip()

    @staticmethod
    def _confirmation_summary(component_name: str, tool_name: str, arguments: dict) -> str:
        target = arguments.get("relative_path")
        descriptions = {"create_folder": "创建文件夹", "write_text": "新建文本文件"}
        action = descriptions.get(tool_name, f"执行 {tool_name}")
        return f"通过“{component_name}”{action}" + (f"“{target}”" if target else "")

    @staticmethod
    def _step(component_id: str, tool_name: str, status: str, duration_ms: int, error: str | None = None,
              component_version: str | None = None):
        return {"run_uuid": uuid.uuid4().hex, "skill_name": tool_name, "title": f"MCP · {tool_name}", "status": status,
                "success": status == "success", "duration_ms": duration_ms, "component_id": component_id,
                "component_version": component_version, "error_msg": error}

    @staticmethod
    def _tool_step(component_id: str, tool_name: str, status: str, duration_ms: int, error: str | None = None):
        return {"run_uuid": uuid.uuid4().hex, "skill_name": tool_name, "title": f"Tool · {tool_name}", "status": status,
                "success": status == "success", "duration_ms": duration_ms, "component_id": component_id, "error_msg": error}


tool_gateway = ToolGateway()
