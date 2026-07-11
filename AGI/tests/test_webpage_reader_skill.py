import unittest

from AGI.skills.builtin.webpage_reader_skill import WebPageReaderSkill
from AGI.skills.core.base import SkillContext


HTML = """
<html>
<head><title>Example Research Page</title></head>
<body>
<nav>ignore nav</nav>
<article>
<p>First important paragraph about AI agents.</p>
<p>Second paragraph with useful implementation details.</p>
</article>
</body>
</html>
"""


class WebPageReaderSkillTest(unittest.TestCase):
    def test_fetches_url_and_extracts_title_summary_and_source(self):
        def fetcher(url: str, timeout: float):
            self.assertEqual(url, "https://example.com/research")
            return HTML

        skill = WebPageReaderSkill(fetcher=fetcher)

        result = skill.run(
            SkillContext(
                user_id="u1",
                session_uuid="s1",
                user_input="总结这个网页 https://example.com/research",
            )
        )

        self.assertTrue(result.success)
        self.assertIn("Example Research Page", result.content)
        self.assertIn("First important paragraph", result.content)
        self.assertEqual(result.sources[0].url, "https://example.com/research")

    def test_missing_url_returns_failed_result(self):
        skill = WebPageReaderSkill(fetcher=lambda url, timeout: HTML)

        result = skill.run(SkillContext(user_id="u1", session_uuid="s1", user_input="总结这个网页"))

        self.assertFalse(result.success)
        self.assertIn("没有找到 URL", result.content)


if __name__ == "__main__":
    unittest.main()
