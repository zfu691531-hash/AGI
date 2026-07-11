from typing import List

from AGI.skills.core.base import SkillResult


class SkillPromptComposer:
    @staticmethod
    def format_skill_context(results: List[SkillResult]) -> str:
        if not results:
            return ""

        parts = ["\n已调用的知识生产 Skill 结果（回答必须优先基于这些可验证结果，不要编造）："]
        for idx, result in enumerate(results, start=1):
            status = "成功" if result.success else "失败"
            parts.append(f"{idx}. [{status}] {result.title}\n{result.content}")
            for source_idx, source in enumerate(result.sources, start=1):
                parts.append(
                    f"   来源 {source_idx}: {source.title} | {source.url or '无链接'} | {source.published_at or '未知时间'}"
                )
        return "\n".join(parts)
