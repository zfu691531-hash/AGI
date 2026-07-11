import unittest

from AGI.providers.news_provider import NewsArticle, RSSNewsProvider
from AGI.services.online_context_service import AGIOnlineContextService


SAMPLE_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Example News</title>
    <item>
      <title>AI model ships new search feature</title>
      <link>https://example.com/ai-search</link>
      <description>New search feature released today.</description>
      <pubDate>Sun, 05 Jul 2026 10:00:00 GMT</pubDate>
      <source>Example</source>
    </item>
  </channel>
</rss>
"""


class OnlineNewsContextTest(unittest.TestCase):
    def test_rss_provider_parses_articles(self):
        provider = RSSNewsProvider(feed_urls=[])

        articles = provider._parse_feed(SAMPLE_RSS, source_name="Example News")

        self.assertEqual(len(articles), 1)
        self.assertEqual(articles[0].title, "AI model ships new search feature")
        self.assertEqual(articles[0].url, "https://example.com/ai-search")
        self.assertEqual(articles[0].source, "Example")
        self.assertIn("released today", articles[0].summary)

    def test_online_context_formats_news_sources_when_enabled(self):
        class FakeNewsProvider:
            def search(self, query: str, limit: int = 6):
                return [
                    NewsArticle(
                        title="AI model ships new search feature",
                        url="https://example.com/ai-search",
                        source="Example",
                        published_at="2026-07-05 10:00:00 GMT",
                        summary="New search feature released today.",
                    )
                ]

        service = AGIOnlineContextService(news_provider=FakeNewsProvider())

        context, sources = service.build_context("最新的AI新闻整理一下", enabled=True)

        self.assertIn("联网新闻检索结果", context)
        self.assertIn("AI model ships new search feature", context)
        self.assertIn("https://example.com/ai-search", context)
        self.assertEqual(sources[0]["url"], "https://example.com/ai-search")

    def test_online_context_skips_news_fetch_when_disabled(self):
        class FailingNewsProvider:
            def search(self, query: str, limit: int = 6):
                raise AssertionError("search should not be called")

        service = AGIOnlineContextService(news_provider=FailingNewsProvider())

        context, sources = service.build_context("最新新闻", enabled=False)

        self.assertEqual(context, "")
        self.assertEqual(sources, [])


if __name__ == "__main__":
    unittest.main()
