from AGI.skills.builtin import (
    CalculatorSkill,
    DateTimeSkill,
    DocumentQASkill,
    JsonFormatterSkill,
    MeetingActionsSkill,
    NewsResearchSkill,
    NotesSkill,
    ResearchBriefSkill,
    TaskSkill,
    TextStatsSkill,
    UnitConverterSkill,
    WebPageReaderSkill,
    WeatherSkill,
)
from AGI.skills.core.registry import SkillRegistry


def build_default_skill_registry() -> SkillRegistry:
    registry = SkillRegistry()
    registry.register(CalculatorSkill())
    registry.register(DateTimeSkill())
    registry.register(NewsResearchSkill())
    registry.register(WeatherSkill())
    registry.register(WebPageReaderSkill())
    registry.register(DocumentQASkill())
    registry.register(ResearchBriefSkill())
    registry.register(NotesSkill())
    registry.register(TaskSkill())
    registry.register(TextStatsSkill())
    registry.register(JsonFormatterSkill())
    registry.register(UnitConverterSkill())
    registry.register(MeetingActionsSkill())
    return registry
