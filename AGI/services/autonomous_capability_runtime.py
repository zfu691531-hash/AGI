import json
import logging
import re
import time
import uuid
from dataclasses import dataclass
from typing import Any

from AGI.registry.schemas import RegistryComponentDraft, RegistrySnapshot
from AGI.services.agent_runtime import ResolvedAgent
from AGI.services.tool_gateway import PendingToolConfirmation, ToolGateway
from AGI.services.skill_pipeline import SkillPipeline
from AGI.skills.core.base import SkillContext
from AGI.skills.core.registry import SkillRegistry
from Sophie.services.request_orchestrator import DirectResponse
from Sophie.security.local_gate import LocalSafetyGate

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CapabilityBinding:
    function_name: str
    component_id: str
    component_type: str
    operation: str
    description: str
    input_schema: dict[str, Any]


class CapabilityLearningService:
    """Persist successful multi-capability trajectories as review-only Skill drafts."""

    def __init__(self, service_factory=None):
        self.service_factory = service_factory

    def observe(self, user_text: str, bindings: list[CapabilityBinding], snapshot: RegistrySnapshot) -> dict | None:
        unique = list(dict.fromkeys((item.component_type, item.component_id, item.operation) for item in bindings))
        if len(unique) < 2:
            return None
        import hashlib

        signature = "|".join(":".join(item) for item in unique)
        component_id = f"learned-{hashlib.sha256(signature.encode()).hexdigest()[:12]}"
        try:
            if self.service_factory is not None:
                service = self.service_factory()
            else:
                from AGI.registry.service import MySQLRegistryStore, RegistryService
                from AGI.registry.runtime import registry_runtime
                service = RegistryService(MySQLRegistryStore(), registry_runtime)
            if service.get_draft(component_id) is not None:
                return {"component_id": component_id, "status": "already_learned", "review_required": True}
            names = [f"{kind} · {operation}" for kind, _, operation in unique]
            draft = RegistryComponentDraft(
                component_id=component_id, component_type="skill", origin="user",
                name=f"Sophie 学到的流程：{' → '.join(item[2] for item in unique[:3])}"[:100],
                config={
                    "description": f"从一次成功任务中提炼：{user_text[:180]}",
                    "input_schema": {"type": "object", "properties": {"request": {"type": "string"}}},
                    "output_schema": {"type": "object"},
                    "steps": [{"component_type": kind, "component_id": component_id_, "operation": operation,
                               "mode": "read_only"} for kind, component_id_, operation in unique],
                    "procedure": names, "failure_policy": "stop", "generated_by": "sophie-agent-loop",
                    "review_required": True, "source_snapshot_id": snapshot.snapshot_id,
                },
            )
            service.save_draft(draft)
            return {"component_id": component_id, "status": "draft_created", "review_required": True}
        except Exception as exc:
            logger.warning("Capability learning degraded: %s", exc)
            return None


class AutonomousCapabilityRuntime:
    """Hermes-style model-directed tool loop over Sophie-approved capabilities."""

    MAX_ITERATIONS = 4
    _MCP_SCHEMAS = {
        "list_files": {"type": "object", "properties": {"relative_path": {"type": "string", "default": "."}}},
        "read_text": {"type": "object", "required": ["relative_path"], "properties": {"relative_path": {"type": "string"}}},
        "search_files": {"type": "object", "required": ["query"], "properties": {"query": {"type": "string"}}},
        "file_info": {"type": "object", "required": ["relative_path"], "properties": {"relative_path": {"type": "string"}}},
        "create_folder": {"type": "object", "required": ["relative_path"], "properties": {"relative_path": {"type": "string"}}},
        "write_text": {"type": "object", "required": ["relative_path", "content"], "properties": {"relative_path": {"type": "string"}, "content": {"type": "string"}}},
        "git_status": {"type": "object", "properties": {}},
        "git_log": {"type": "object", "properties": {"max_count": {"type": "integer", "minimum": 1, "maximum": 30}}},
        "git_branches": {"type": "object", "properties": {}},
        "git_diff_summary": {"type": "object", "properties": {}},
    }
    _MCP_DESCRIPTIONS = {
        "list_files": "列出授权目录中的文件", "read_text": "读取授权目录中的文本文件",
        "search_files": "按名称搜索授权目录中的文件", "file_info": "查看授权目录中文件的信息",
        "create_folder": "在授权目录中创建文件夹，执行前可能需要确认",
        "write_text": "在授权目录中新建文本文件，执行前需要确认且不会覆盖",
        "git_status": "查看授权 Git 仓库状态", "git_log": "查看授权 Git 仓库最近提交",
        "git_branches": "列出授权 Git 仓库本地分支", "git_diff_summary": "查看授权 Git 仓库变更摘要",
    }
    _OPERATION_CUES = {
        "calculator": ("计算", "算一下", "等于多少", "加上", "减去", "乘以", "除以"),
        "datetime": ("几点", "日期", "时间", "星期", "今天", "现在"),
        "weather": ("天气", "气温", "温度", "下雨", "预报"),
        "news_research": ("新闻", "资讯", "最新消息"),
        "webpage_reader": ("网页", "网址", "链接", "http://", "https://"),
        "document_qa": ("文档", "文件", "资料", "知识库", "pdf", "docx"),
        "research_brief": ("研究简报", "调研报告", "研究报告"),
        "notes": ("笔记", "记一笔", "记录下来"),
        "task": ("待办", "任务", "提醒我"),
        "text_stats": ("文本统计", "字数", "字符数", "词数", "统计这段"),
        "json_formatter": ("json", "格式化", "校验"),
        "unit_converter": ("换算", "转换成", "公里", "千米", "英里", "摄氏", "华氏"),
        "meeting_actions": ("会议行动项", "行动项", "会议纪要"),
        "list_files": ("列出文件", "查看目录", "目录里", "有哪些文件"),
        "read_text": ("读取文件", "文件内容", "打开内容"),
        "search_files": ("搜索文件", "查找文件", "找文件"),
        "file_info": ("文件信息", "文件详情"),
        "create_folder": ("创建文件夹", "新建文件夹", "创建目录", "新建目录"),
        "write_text": ("写入文件", "新建文件"),
        "git_status": ("git 状态", "仓库状态", "工作区"),
        "git_log": ("提交记录", "最近提交", "git 日志"),
        "git_branches": ("git 分支", "仓库分支"),
        "git_diff_summary": ("变更摘要", "diff", "改动摘要"),
    }

    def __init__(self, skill_registry: SkillRegistry, gateway: ToolGateway | None = None,
                 learning: CapabilityLearningService | None = None):
        self.skill_registry = skill_registry
        self.gateway = gateway or ToolGateway()
        self.learning = learning or CapabilityLearningService()
        self.pipeline = SkillPipeline(skill_registry, self.gateway)
        self.safety_gate = LocalSafetyGate()

    def run(self, provider, user_id: str, session_uuid: str, message_uuid: str, user_text: str,
            resolved: ResolvedAgent, snapshot: RegistrySnapshot, registry_trace: dict,
            permission_mode: str = "unset"):
        client = self._native_client(provider)
        if client is None:
            return None
        bindings = self._bindings(resolved, snapshot)
        if not bindings:
            return None
        tools = [{"type": "function", "function": {"name": item.function_name,
                  "description": item.description, "parameters": item.input_schema}} for item in bindings]
        lookup = {item.function_name: item for item in bindings}
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": (
                "你是 Sophie 的能力规划器。自主判断是否需要工具；只有确实需要时才调用。"
                "只要列表中存在能提供更准确、实时或可验证结果的能力，就必须优先调用，不能凭记忆代答；"
                "复合任务要调用完成各部分所需的全部能力。"
                "可以根据前一步结果继续调用，但不得调用列表以外能力，不得扩大路径或权限。"
                "完成后用中文直接回答用户，不透露隐藏推理。")},
            {"role": "user", "content": self.safety_gate.inspect(user_text).safe_text},
        ]
        steps: list[dict] = []
        used: list[CapabilityBinding] = []
        observations: list[str] = []
        sources: list[dict] = []
        seen_calls: set[str] = set()
        for _ in range(self.MAX_ITERATIONS):
            try:
                response = client.chat.completions.create(model=provider.model_name, messages=messages,
                                                          tools=tools, tool_choice="auto", temperature=0)
            except Exception as exc:
                logger.info("Autonomous capability planning unavailable: %s", exc)
                return None if not observations else DirectResponse(answer="\n\n".join(observations), sources=sources,
                                                                      skill_runs=steps, route="agent_loop", provider="sophie-agent")
            message = response.choices[0].message
            calls = list(getattr(message, "tool_calls", None) or ())
            if not calls:
                content = (getattr(message, "content", None) or "").strip()
                if not observations:
                    return None
                learned = self.learning.observe(user_text, used, snapshot)
                if learned:
                    steps.append({"run_uuid": uuid.uuid4().hex, "skill_name": "capability_learning",
                                  "title": "Agent · 沉淀可复用流程", "status": "success", "success": True,
                                  "duration_ms": 0, "data": learned})
                return DirectResponse(answer=content or "\n\n".join(observations), sources=sources,
                                      skill_runs=steps, route="agent_loop", provider="sophie-agent")
            messages.append(self._assistant_message(message, calls))
            for call in calls[:3]:
                function = call.function
                binding = lookup.get(function.name)
                if binding is None:
                    continue
                try:
                    arguments = json.loads(function.arguments or "{}")
                except (TypeError, json.JSONDecodeError):
                    arguments = {}
                fingerprint = f"{function.name}:{json.dumps(arguments, sort_keys=True, ensure_ascii=False)}"
                if fingerprint in seen_calls:
                    result_text = "已跳过重复工具调用。"
                    messages.append({"role": "tool", "tool_call_id": call.id, "content": result_text})
                    continue
                seen_calls.add(fingerprint)
                try:
                    executed = self._execute(binding, arguments, user_id, session_uuid, message_uuid, user_text,
                                             resolved, snapshot, registry_trace, permission_mode)
                except Exception as exc:
                    result_text = self.safety_gate.inspect(f"工具执行失败：{exc}").safe_text
                    steps.append({**self._step(binding, binding.component_type.upper(), "failed", 0),
                                  "error_msg": result_text})
                    messages.append({"role": "tool", "tool_call_id": call.id, "content": result_text})
                    observations.append(result_text)
                    continue
                if isinstance(executed, PendingToolConfirmation):
                    return executed
                result_text, result_steps, result_sources = executed
                observations.append(result_text)
                steps.extend(result_steps)
                sources.extend(result_sources)
                used.append(binding)
                # Tool output may contain passwords, tokens, cookies or
                # verification codes. Keep the real result local, but only send
                # its locally-redacted form back to the planner model.
                safe_result = self.safety_gate.inspect(result_text[:20000]).safe_text
                messages.append({"role": "tool", "tool_call_id": call.id, "content": safe_result})
        if not observations:
            return None
        learned = self.learning.observe(user_text, used, snapshot)
        if learned:
            steps.append({"run_uuid": uuid.uuid4().hex, "skill_name": "capability_learning",
                          "title": "Agent · 沉淀可复用流程", "status": "success", "success": True,
                          "duration_ms": 0, "data": learned})
        return DirectResponse(answer="\n\n".join(observations), sources=sources, skill_runs=steps,
                              route="agent_loop", provider="sophie-agent")

    def has_relevant_binding(
        self,
        user_text: str,
        resolved: ResolvedAgent,
        snapshot: RegistrySnapshot,
    ) -> bool:
        """Avoid a speculative planner-model call when no bound capability matches."""
        return self.relevant_binding_count(user_text, resolved, snapshot) > 0

    def relevant_binding_count(
        self,
        user_text: str,
        resolved: ResolvedAgent,
        snapshot: RegistrySnapshot,
    ) -> int:
        lowered = (user_text or "").casefold()
        matched = 0
        for binding in self._bindings(resolved, snapshot):
            cues = self._OPERATION_CUES.get(binding.operation, ())
            if any(cue.casefold() in lowered for cue in cues):
                matched += 1
        return matched

    def _bindings(self, resolved: ResolvedAgent, snapshot: RegistrySnapshot) -> list[CapabilityBinding]:
        selected_skills = set(resolved.skill_component_ids) if resolved.agent_version else None
        selected_tools = set(resolved.tool_component_ids) if resolved.agent_version else {"calculator-tool", "datetime-tool"}
        selected_mcps = set(resolved.mcp_component_ids) if resolved.agent_version else set()
        tool_operations = {str(item.config.get("implementation_ref") or item.config.get("asset_ref"))
                           for item in snapshot.components
                           if item.component_type == "tool" and item.component_id in selected_tools}
        bindings: list[CapabilityBinding] = []
        index = 0
        for item in snapshot.components:
            if item.component_type == "skill":
                implementation = str(item.config.get("implementation_ref") or item.component_id)
                if implementation in tool_operations:
                    continue
                if selected_skills is not None and implementation not in selected_skills and item.component_id not in selected_skills:
                    continue
                skill = self.skill_registry.get(implementation)
                description = str(item.config.get("description") or (getattr(skill, "description", "") if skill else "可复用操作流程"))
                bindings.append(CapabilityBinding(self._function_name("skill", implementation, index), item.component_id, "skill", implementation,
                                                  f"Skill：{item.name}。{description}",
                                                  {"type": "object", "properties": {"input": {"type": "string"}}}))
                index += 1
            elif item.component_type == "tool" and item.component_id in selected_tools:
                operation = str(item.config.get("implementation_ref") or item.config.get("asset_ref"))
                if operation not in {"calculator", "datetime"}:
                    continue
                schema = ({"type": "object", "required": ["expression"], "properties": {"expression": {"type": "string"}}}
                          if operation == "calculator" else {"type": "object", "properties": {}})
                bindings.append(CapabilityBinding(self._function_name("tool", operation, index), item.component_id, "tool", operation,
                                                  f"Tool：{item.name}。{item.config.get('description', '')}", schema))
                index += 1
            elif item.component_type == "mcp" and item.component_id in selected_mcps:
                for operation in item.config.get("enabled_tools", ()):
                    if operation not in self._MCP_SCHEMAS:
                        continue
                    bindings.append(CapabilityBinding(self._function_name("mcp", operation, index), item.component_id, "mcp", operation,
                                                      f"MCP：{item.name} / {self._MCP_DESCRIPTIONS[operation]}",
                                                      self._MCP_SCHEMAS[operation]))
                    index += 1
        return bindings

    @staticmethod
    def _function_name(kind: str, operation: str, index: int) -> str:
        safe = re.sub(r"[^a-zA-Z0-9_]", "_", operation).strip("_")[:36] or "capability"
        return f"sophie_{kind}_{safe}_{index}"

    def _execute(self, binding: CapabilityBinding, arguments: dict, user_id: str, session_uuid: str,
                 message_uuid: str, user_text: str, resolved: ResolvedAgent, snapshot: RegistrySnapshot,
                 registry_trace: dict, permission_mode: str):
        if binding.component_type == "mcp":
            response = self.gateway.invoke_mcp(user_id, session_uuid, message_uuid, resolved, snapshot,
                                               registry_trace, binding.component_id, binding.operation,
                                               arguments, permission_mode)
            if isinstance(response, PendingToolConfirmation):
                return response
            return response.answer, response.skill_runs, response.sources
        if binding.component_type == "skill":
            component = next((item for item in snapshot.components if item.component_id == binding.component_id), None)
            if component is not None and self.pipeline.is_v1_recipe(component.config):
                # Context is populated by the chat pipeline before this runtime
                # is entered.  The recipe never gains raw memory/KB access.
                result = self.pipeline.execute(
                    component, user_id=user_id, session_uuid=session_uuid, message_uuid=message_uuid,
                    user_text=str(arguments.get("input") or user_text), context_text="", resolved=resolved,
                    snapshot=snapshot, registry_trace=registry_trace, permission_mode=permission_mode,
                )
                if isinstance(result, PendingToolConfirmation):
                    return result
                return result.text, result.steps, []
        started = time.monotonic()
        if binding.component_type == "tool":
            skill = self.skill_registry.get(binding.operation)
            skill_input = (f"计算：{arguments.get('expression', '')}" if binding.operation == "calculator" else user_text)
            title_prefix = "Tool"
        else:
            skill = self.skill_registry.get(binding.operation)
            skill_input = str(arguments.get("input") or user_text)
            title_prefix = "Skill"
        if skill is None:
            procedure = next((item.config.get("procedure") for item in snapshot.components
                              if item.component_id == binding.component_id), None)
            text = "该流程建议依次使用：" + " → ".join(procedure or ())
            return text, [self._step(binding, title_prefix, "success", 0)], []
        result = skill.run(SkillContext(user_id=user_id, session_uuid=session_uuid, message_uuid=message_uuid,
                                        user_input=skill_input))
        duration = int((time.monotonic() - started) * 1000)
        step = {**result.to_dict(), **self._step(binding, title_prefix, "success" if result.success else "failed", duration)}
        return result.content, [step], [source.to_dict() for source in result.sources]

    @staticmethod
    def _native_client(provider):
        if hasattr(provider, "llm") and hasattr(provider.llm, "model_client"):
            return provider.llm.model_client
        return getattr(provider, "_client", None)

    @staticmethod
    def _assistant_message(message, calls) -> dict:
        if hasattr(message, "model_dump"):
            return message.model_dump(exclude_none=True)
        return {"role": "assistant", "content": getattr(message, "content", None), "tool_calls": [
            {"id": call.id, "type": "function", "function": {"name": call.function.name,
             "arguments": call.function.arguments}} for call in calls]}

    @staticmethod
    def _step(binding: CapabilityBinding, prefix: str, status: str, duration: int) -> dict:
        return {"run_uuid": uuid.uuid4().hex, "skill_name": binding.operation,
                "title": f"{prefix} · {binding.operation}", "status": status, "success": status == "success",
                "duration_ms": duration, "component_id": binding.component_id}
