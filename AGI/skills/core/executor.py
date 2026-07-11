import logging
import time
from typing import List

from AGI.skills.core.base import SkillContext, SkillResult
from AGI.skills.core.registry import SkillRegistry
from AGI.skills.core.trace import SkillTraceStore, build_trace_record

logger = logging.getLogger(__name__)


class SkillExecutor:
    def __init__(self, registry: SkillRegistry, trace_store=None):
        self.registry = registry
        self.trace_store = trace_store or SkillTraceStore()

    def execute(self, skill_names: List[str], context: SkillContext, trigger_source: str = "rule") -> List[SkillResult]:
        results: List[SkillResult] = []
        for skill_name in skill_names:
            skill = self.registry.get(skill_name)
            if skill is None:
                continue
            started_at = time.time()
            try:
                result = skill.run(context)
            except Exception as exc:
                logger.warning("AGI skill failed: %s", skill_name, exc_info=True)
                result = SkillResult(
                    skill_name=skill_name,
                    title=getattr(skill, "display_name", skill_name),
                    content=f"{getattr(skill, 'display_name', skill_name)} 暂时不可用，请稍后再试。",
                    success=False,
                    error_msg=str(exc),
                )
            self.trace_store.record(build_trace_record(context, skill, result, started_at, trigger_source))
            results.append(result)
            context.metadata.setdefault("skill_results", []).append(result.to_dict())
        return results
