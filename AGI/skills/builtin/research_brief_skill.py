from AGI.skills.core.base import BaseSkill, SkillContext, SkillResult, SkillSource


class ResearchBriefSkill(BaseSkill):
    name = "research_brief"
    display_name = "研究简报"
    description = "把已检索到的新闻、网页、文档材料整理成研究简报素材。"
    risk_level = "low"
    enabled = True
    requires_online = False
    trigger_keywords = ("研究简报", "简报", "综合分析")

    def run(self, context: SkillContext) -> SkillResult:
        materials = context.metadata.get("skill_results") or []
        useful = [
            item
            for item in materials
            if item.get("success", True) and item.get("skill_name") != self.name and item.get("content")
        ]
        if not useful:
            return SkillResult(
                skill_name=self.name,
                title="研究简报",
                content="没有可整合的资料。请先开启资料检索、提供网页 URL，或上传文档。",
                success=False,
            )

        sources: list[SkillSource] = []
        sections = ["研究简报材料（最终回答应基于这些材料组织为背景、要点、风险和建议）："]
        for idx, item in enumerate(useful, start=1):
            title = item.get("title") or item.get("skill_name") or f"材料 {idx}"
            content = (item.get("content") or "")[:1000]
            sections.append(f"{idx}. {title}\n{content}")
            for source in item.get("sources") or []:
                sources.append(
                    SkillSource(
                        title=source.get("title") or title,
                        url=source.get("url"),
                        source_type=source.get("source_type") or "reference",
                        published_at=source.get("published_at"),
                        snippet=source.get("snippet"),
                        metadata=source.get("metadata") or {},
                    )
                )

        return SkillResult(
            skill_name=self.name,
            title="研究简报",
            content="\n\n".join(sections),
            sources=sources,
            data={"material_count": len(useful)},
        )
