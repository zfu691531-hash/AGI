from datetime import datetime
import unittest
from zoneinfo import ZoneInfo

from AGI.skills.builtin.datetime_skill import DateTimeSkill
from AGI.skills.core.base import SkillContext


class DateTimeSkillTest(unittest.TestCase):
    def test_returns_current_date_time_and_timezone(self):
        skill = DateTimeSkill(
            now_provider=lambda: datetime(2026, 7, 5, 21, 8, 0, tzinfo=ZoneInfo("Asia/Shanghai"))
        )

        result = skill.run(SkillContext(user_id="u1", session_uuid="s1", user_input="今天几号"))

        self.assertTrue(result.success)
        self.assertIn("2026 年 7 月 5 日", result.content)
        self.assertIn("星期日", result.content)
        self.assertEqual(result.data["timezone"], "Asia/Shanghai")


if __name__ == "__main__":
    unittest.main()
