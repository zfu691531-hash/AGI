import re

from AGI.skills.core.base import BaseSkill, SkillContext, SkillResult


class TextStatsSkill(BaseSkill):
    name = "text_stats"
    display_name = "文本统计"
    description = "统计文本的字符、中文字符、单词、行数和段落数。"
    risk_level = "low"
    enabled = True
    requires_online = False
    trigger_keywords = ("统计字数", "字数统计", "多少字", "文本统计")

    def run(self, context: SkillContext) -> SkillResult:
        text = self._extract(context.user_input)
        if not text:
            return SkillResult(skill_name=self.name, title="文本统计", content="请在冒号后提供要统计的文本。", success=False)
        data = {
            "characters": len(text),
            "characters_without_spaces": len(re.sub(r"\s", "", text)),
            "chinese_characters": len(re.findall(r"[\u4e00-\u9fff]", text)),
            "words": len(re.findall(r"[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*", text)),
            "lines": len(text.splitlines()) or 1,
            "paragraphs": len([part for part in re.split(r"\n\s*\n", text) if part.strip()]),
        }
        return SkillResult(
            skill_name=self.name,
            title="文本统计",
            content=(f"共 {data['characters']} 个字符（不含空白 {data['characters_without_spaces']}），"
                     f"其中中文 {data['chinese_characters']} 字、英文/数字词 {data['words']} 个，"
                     f"{data['lines']} 行、{data['paragraphs']} 段。"),
            data=data,
        )

    @staticmethod
    def _extract(text: str) -> str:
        match = re.search(r"(?:统计字数|字数统计|文本统计)[:：]\s*(.+)", text or "", re.S)
        return match.group(1).strip() if match else ""
