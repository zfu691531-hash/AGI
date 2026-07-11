from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum
from typing import Any, Dict, List, Optional


def json_safe(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return str(value)
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [json_safe(item) for item in value]
    return value


class SkillRiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass
class SkillSource:
    title: str
    url: Optional[str] = None
    source_type: str = "web"
    published_at: Optional[str] = None
    snippet: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "url": self.url,
            "source_type": self.source_type,
            "published_at": self.published_at,
            "snippet": self.snippet,
            "metadata": json_safe(self.metadata),
        }


@dataclass
class SkillContext:
    user_id: str
    session_uuid: Optional[str]
    user_input: str
    message_uuid: Optional[str] = None
    model_name: Optional[str] = None
    is_online_search: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SkillResult:
    skill_name: str
    title: str
    content: str
    success: bool = True
    sources: List[SkillSource] = field(default_factory=list)
    data: Dict[str, Any] = field(default_factory=dict)
    error_msg: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "skill_name": self.skill_name,
            "title": self.title,
            "content": self.content,
            "success": self.success,
            "sources": [source.to_dict() for source in self.sources],
            "data": json_safe(self.data),
            "error_msg": self.error_msg,
        }


class BaseSkill:
    name: str = ""
    display_name: str = ""
    description: str = ""
    risk_level: str = SkillRiskLevel.LOW.value
    enabled: bool = True
    trigger_keywords: tuple[str, ...] = ()
    embedding_text: str = ""

    def run(self, context: SkillContext) -> SkillResult:
        raise NotImplementedError
