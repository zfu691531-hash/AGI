import json
import re

from AGI.skills.core.base import BaseSkill, SkillContext, SkillResult


class JsonFormatterSkill(BaseSkill):
    name = "json_formatter"
    display_name = "JSON 校验与格式化"
    description = "在本地校验 JSON，并输出结构化、易读的格式。"
    risk_level = "low"
    enabled = True
    requires_online = False
    trigger_keywords = ("格式化json", "校验json", "json 格式化", "json校验")

    def run(self, context: SkillContext) -> SkillResult:
        raw = self._extract(context.user_input)
        try:
            value = json.loads(raw)
        except (json.JSONDecodeError, TypeError) as exc:
            return SkillResult(
                skill_name=self.name,
                title="JSON 校验",
                content=f"JSON 无效：第 {getattr(exc, 'lineno', 1)} 行，第 {getattr(exc, 'colno', 1)} 列附近存在问题。",
                success=False,
                error_msg="invalid_json",
            )
        formatted = json.dumps(value, ensure_ascii=False, indent=2)
        if len(formatted) > 20000:
            return SkillResult(skill_name=self.name, title="JSON 校验", content="JSON 有效，但格式化结果超过 20,000 字符显示限制。", data={"valid": True})
        return SkillResult(skill_name=self.name, title="JSON 格式化", content=f"JSON 有效：\n```json\n{formatted}\n```", data={"valid": True, "formatted": formatted})

    @staticmethod
    def _extract(text: str) -> str:
        cleaned = re.sub(r"^(?:请)?(?:帮我)?(?:格式化\s*json|校验\s*json|json\s*格式化|json\s*校验)[:：]?\s*", "", (text or "").strip(), flags=re.I)
        fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", cleaned, re.I | re.S)
        return fenced.group(1) if fenced else cleaned
