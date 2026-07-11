import unittest

from AGI.skills.core.base import SkillContext, SkillResult
from AGI.skills.core.registry import SkillRegistry


class EchoSkill:
    name = "echo"
    display_name = "Echo"
    description = "Echo input"
    risk_level = "low"
    enabled = True
    trigger_keywords = ("echo",)

    def run(self, context: SkillContext) -> SkillResult:
        return SkillResult(
            skill_name=self.name,
            title="Echo",
            content=context.user_input,
        )


class SkillRegistryTest(unittest.TestCase):
    def test_registers_and_lists_enabled_skills(self):
        registry = SkillRegistry()
        registry.register(EchoSkill())

        self.assertIs(registry.get("echo").__class__, EchoSkill)
        self.assertEqual(
            registry.list_metadata()[0],
            {
                "name": "echo",
                "display_name": "Echo",
                "description": "Echo input",
                "risk_level": "low",
                "enabled": True,
            },
        )

    def test_rejects_duplicate_skill_names(self):
        registry = SkillRegistry()
        registry.register(EchoSkill())

        with self.assertRaises(ValueError):
            registry.register(EchoSkill())


if __name__ == "__main__":
    unittest.main()
