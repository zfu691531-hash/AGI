from typing import Dict, List, Optional


class SkillRegistry:
    def __init__(self):
        self._skills: Dict[str, object] = {}

    def register(self, skill: object) -> None:
        name = getattr(skill, "name", "")
        if not name:
            raise ValueError("Skill name is required")
        if name in self._skills:
            raise ValueError(f"Duplicate skill name: {name}")
        self._skills[name] = skill

    def get(self, name: str) -> Optional[object]:
        return self._skills.get(name)

    def all(self) -> List[object]:
        return list(self._skills.values())

    def enabled(self) -> List[object]:
        return [skill for skill in self._skills.values() if getattr(skill, "enabled", True)]

    def list_metadata(self) -> List[dict]:
        return [
            {
                "name": getattr(skill, "name"),
                "display_name": getattr(skill, "display_name", getattr(skill, "name")),
                "description": getattr(skill, "description", ""),
                "risk_level": getattr(skill, "risk_level", "low"),
                "enabled": getattr(skill, "enabled", True),
            }
            for skill in self._skills.values()
        ]
