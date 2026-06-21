from __future__ import annotations

from memory_platform.domain.models import RecallResult


class LocalPersonalAssistant:
    def generate(self, message: str, scene: str, recall: RecallResult) -> str:
        memory_line = self._memory_line(recall)

        if scene == "education":
            return (
                memory_line
                + "我先帮你把问题收窄成一个能推进的小块：先明确你真正卡住的是概念、例子，还是下一步行动。"
                + f"\n\n针对「{message}」，建议现在先做三步：复述你想解决的问题；列出一个最小验证例子；最后把结论写成一张可复习卡片。"
            )
        if scene == "elder_care":
            if recall.mode == "interrupt":
                return (
                    memory_line
                    + "当前先按安全优先处理。请确认对方是否清醒、呼吸是否正常、是否有明显疼痛或跌倒风险；"
                    + "如果出现高危症状，立即联系紧急联系人或当地急救。"
                )
            return memory_line + f"我已经记下这条照护信息。后续提醒和安全判断里，我会把「{message}」作为重要背景来考虑。"
        return (
            memory_line
            + f"我明白你在问「{message}」。先给你一个直接判断：我们应该把重点放在你现在最想推进的结果上，而不是解释系统做了什么。\n\n"
            + "下一步可以先把目标说清楚，再拆成一个今天就能执行的小动作；如果里面有值得长期保留的偏好或规则，我会把它作为候选记忆交给你确认。"
        )

    def _memory_line(self, recall: RecallResult) -> str:
        if recall.items:
            anchors = "；".join(item.content for item in recall.items[:2] if item.content)
            if anchors:
                return f"我记得一些相关背景：{anchors}\n\n"
        return ""
