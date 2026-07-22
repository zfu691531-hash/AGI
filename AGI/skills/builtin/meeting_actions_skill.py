import re

from AGI.skills.core.base import BaseSkill, SkillContext, SkillResult


class MeetingActionsSkill(BaseSkill):
    name = "meeting_actions"
    display_name = "会议行动项"
    description = "从会议记录中提取负责人、截止时间和下一步行动，不执行外部操作。"
    risk_level = "low"
    enabled = True
    requires_online = False
    trigger_keywords = ("会议纪要", "会议记录", "行动项", "action items", "会后待办")

    def run(self, context: SkillContext) -> SkillResult:
        text = re.sub(r"^(?:请)?(?:帮我)?(?:整理|提取|生成)?(?:这份)?(?:会议纪要|会议记录|行动项|会后待办)[:：]?\s*", "", context.user_input.strip(), flags=re.I)
        sentences = [item.strip(" -•\t") for item in re.split(r"[\n；;。]+", text) if item.strip()]
        actions = [item for item in sentences if re.search(r"负责|截止|需要|待办|跟进|完成|提交|确认|安排|下一步", item)]
        if not actions:
            actions = sentences[:8]
        actions = actions[:12]
        if not actions:
            return SkillResult(skill_name=self.name, title=self.display_name,
                               content="请粘贴会议记录，我会提取行动项、负责人和截止时间。", success=False)
        structured = []
        for index, action in enumerate(actions, 1):
            owner = re.search(r"(?:由|负责人[:：]?\s*)([\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z0-9_-]{0,15}?)(?:负责|跟进|完成|提交|确认|安排)", action)
            deadline = re.search(r"(?:截止|于|在)\s*(今天|明天|后天|本周[一二三四五六日末]?|下周[一二三四五六日末]?|\d{1,2}[月/-]\d{1,2}(?:日)?)", action)
            structured.append({"index": index, "action": action,
                               "owner": owner.group(1) if owner else None,
                               "deadline": deadline.group(1) if deadline else None})
        lines = [f"{item['index']}. {item['action']}" + (f"（负责人：{item['owner']}）" if item["owner"] else "") + (f"（截止：{item['deadline']}）" if item["deadline"] else "") for item in structured]
        return SkillResult(skill_name=self.name, title="会议行动项", content="\n".join(lines), data={"actions": structured})
