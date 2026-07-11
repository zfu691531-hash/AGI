import json
import time
from dataclasses import dataclass
from typing import Optional

from AGI.models.db.skill import AGISkillRun
from AGI.skills.core.base import SkillContext, SkillResult


@dataclass
class SkillExecutionRecord:
    user_id: str
    session_uuid: Optional[str]
    message_uuid: Optional[str]
    skill_name: str
    trigger_source: str
    risk_level: str
    input_json: str
    output_json: str
    sources_json: str
    status: str
    duration_ms: int
    error_msg: Optional[str] = None


class SkillTraceStore:
    def record(self, record: SkillExecutionRecord) -> None:
        try:
            AGISkillRun(
                user_id=record.user_id,
                session_uuid=record.session_uuid,
                message_uuid=record.message_uuid,
                skill_name=record.skill_name,
                trigger_source=record.trigger_source,
                risk_level=record.risk_level,
                input_json=record.input_json,
                output_json=record.output_json,
                sources_json=record.sources_json,
                status=record.status,
                duration_ms=record.duration_ms,
                error_msg=record.error_msg,
            ).save()
        except Exception:
            return


def build_trace_record(
    context: SkillContext,
    skill: object,
    result: SkillResult,
    started_at: float,
    trigger_source: str = "rule",
) -> SkillExecutionRecord:
    return SkillExecutionRecord(
        user_id=context.user_id,
        session_uuid=context.session_uuid,
        message_uuid=context.message_uuid,
        skill_name=result.skill_name,
        trigger_source=trigger_source,
        risk_level=getattr(skill, "risk_level", "low"),
        input_json=json.dumps({"user_input": context.user_input, "metadata": context.metadata}, ensure_ascii=False),
        output_json=json.dumps(result.to_dict(), ensure_ascii=False),
        sources_json=json.dumps([source.to_dict() for source in result.sources], ensure_ascii=False),
        status="success" if result.success else "failed",
        duration_ms=max(0, int((time.time() - started_at) * 1000)),
        error_msg=result.error_msg,
    )
