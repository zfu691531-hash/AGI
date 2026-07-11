from AGI.skills.builtin import (
    DateTimeSkill,
    DocumentQASkill,
    NewsResearchSkill,
    NotesSkill,
    ResearchBriefSkill,
    TaskSkill,
    WebPageReaderSkill,
    WeatherSkill,
)
from AGI.skills.core.registry import SkillRegistry


def build_default_skill_registry() -> SkillRegistry:
    registry = SkillRegistry()
    registry.register(DateTimeSkill())
    registry.register(NewsResearchSkill())
    registry.register(WeatherSkill())
    registry.register(WebPageReaderSkill())
    registry.register(DocumentQASkill())
    registry.register(ResearchBriefSkill())
    registry.register(NotesSkill())
    registry.register(TaskSkill())
    return registry
