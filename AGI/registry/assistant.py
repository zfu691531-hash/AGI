import difflib
import json
import re
from typing import Any

from pydantic import BaseModel, ConfigDict

from AGI.registry.schemas import RegistryComponentDraft
from AGI.registry.validation import validate_draft


class RegistryPageContext(BaseModel):
    model_config = ConfigDict(extra="forbid")
    route: str
    component_type: str
    component_id: str | None = None


class RegistryAssistantResult(BaseModel):
    reply: str
    summary: str
    diff: str
    component: RegistryComponentDraft | None = None


class RegistryAssistantService:
    def __init__(self, registry_service, provider=None):
        self.registry_service = registry_service
        if provider is None:
            from AGI.providers.provider_factory import create_chat_provider
            provider = create_chat_provider("local", "qwen3:8b")
        self.provider = provider

    @staticmethod
    def _decode_payload(raw: Any) -> dict:
        if not isinstance(raw, str):
            raise ValueError("assistant_invalid_response")
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if not match:
            raise ValueError("assistant_invalid_response")
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError as exc:
            raise ValueError("assistant_invalid_response") from exc

    def apply(self, message: str, context: RegistryPageContext) -> RegistryAssistantResult:
        if re.search(r"(?i)(password|api[_ -]?key|api[_ -]?token|cookie|verification[_ -]?code|credential|secret)\s*[:=]", message):
            raise ValueError("secret_input_forbidden")
        target_type = context.component_type if context.component_type in ("prompt", "skill") else None
        if target_type is None and re.search(r"(?i)(prompt|提示词)", message):
            target_type = "prompt"
        elif target_type is None and re.search(r"(?i)(skill|技能)", message):
            target_type = "skill"
        editable = target_type is not None
        current = None
        if editable and context.component_id and context.component_type == target_type:
            current = self.registry_service.get_draft(context.component_id)
            if current is None or current.component_id != context.component_id or current.component_type != context.component_type:
                raise ValueError("component_context_mismatch")
        instruction = (
            "你是 Sophie Registry 共创助手。只返回一个 JSON 对象，字段必须为 reply、name、config。"
            "不能发布、回滚、执行工具或写入凭据。只有 Prompt 或 Skill 页面允许生成草稿配置；其他页面只能解释。"
        )
        raw = self.provider.chat([
            {"role": "system", "content": instruction},
            {"role": "user", "content": json.dumps({"request": message, "component_type": target_type or context.component_type, "current": current.model_dump() if current else None}, ensure_ascii=False)},
        ], enable_thinking=False, enable_search=False)
        payload = self._decode_payload(raw)
        if not editable:
            reply = str(payload.get("reply") or "我可以解释当前页面，但这里没有可编辑草稿。")
            return RegistryAssistantResult(reply=reply, summary=reply, diff="", component=None)
        if current is None:
            base = self.registry_service.create_user_draft(target_type, str(payload.get("name") or "Sophie 创建的草稿"))
        else:
            base = current
        config = payload.get("config") if isinstance(payload.get("config"), dict) else dict(base.config)
        if base.component_type == "prompt":
            if not config.get("content") and isinstance(config.get("prompt"), str):
                config["content"] = config.pop("prompt")
            config.setdefault("content", "")
            config.setdefault("scope", {"route": "chat"})
        else:
            config.setdefault("input_schema", {"type": "object"})
            config.setdefault("output_schema", {"type": "object"})
            config.setdefault("steps", [])
            config.setdefault("failure_policy", "stop")
            config.setdefault("test_cases", [])
        draft = RegistryComponentDraft(
            component_id=base.component_id,
            component_type=base.component_type,
            origin="user",
            name=str(payload.get("name") or base.name),
            config=config,
        )
        errors = validate_draft(draft, self.registry_service._published_lookup())
        if errors:
            raise ValueError(errors[0].code)
        before = json.dumps(base.config, ensure_ascii=False, indent=2, sort_keys=True).splitlines()
        after = json.dumps(draft.config, ensure_ascii=False, indent=2, sort_keys=True).splitlines()
        self.registry_service.save_draft(draft)
        reply = str(payload.get("reply") or "草稿已更新。")
        return RegistryAssistantResult(
            reply=reply,
            summary=reply,
            diff="\n".join(difflib.unified_diff(before, after, fromfile="修改前", tofile="修改后", lineterm="")),
            component=draft,
        )
