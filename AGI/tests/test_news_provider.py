import unittest

from AGI.providers.news_provider import RSSNewsProvider


STALE_FIRST_FEED = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Example News</title>
    <item>
      <title>Old AI headline</title>
      <link>https://example.com/old-ai</link>
      <pubDate>Thu, 19 Mar 2026 07:00:00 GMT</pubDate>
      <description>Old item.</description>
      <source>Example</source>
    </item>
    <item>
      <title>Fresh AI headline</title>
      <link>https://example.com/fresh-ai</link>
      <pubDate>Mon, 06 Jul 2026 07:00:00 GMT</pubDate>
      <description>Fresh item.</description>
      <source>Example</source>
    </item>
  </channel>
</rss>
"""


ONLY_STALE_FEED = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Example News</title>
    <item>
      <title>March AI headline</title>
      <link>https://example.com/march-ai</link>
      <pubDate>Thu, 19 Mar 2026 07:00:00 GMT</pubDate>
      <description>March item.</description>
      <source>Example</source>
    </item>
  </channel>
</rss>
"""


class FakeRSSNewsProvider(RSSNewsProvider):
    def __init__(self, feed_body: str):
        super().__init__(feed_urls=["https://example.com/feed.xml"], timeout_seconds=1)
        self.feed_body = feed_body

    def _fetch(self, url: str) -> str:
        return self.feed_body


class RSSNewsProviderTest(unittest.TestCase):
    def test_latest_intent_filters_stale_articles(self):
        provider = FakeRSSNewsProvider(STALE_FIRST_FEED)

        articles = provider.search("整理最新 AI 新闻", limit=5)

        self.assertEqual([article.title for article in articles], ["Fresh AI headline"])

    def test_latest_intent_returns_empty_when_only_stale_articles_exist(self):
        provider = FakeRSSNewsProvider(ONLY_STALE_FEED)

        articles = provider.search("今日新闻", limit=5)

        self.assertEqual(articles, [])

    def test_recent_ai_news_filters_stale_articles(self):
        provider = FakeRSSNewsProvider(STALE_FIRST_FEED)

        articles = provider.search("最近 AI 圈的新闻", limit=5)

        self.assertEqual([article.title for article in articles], ["Fresh AI headline"])

    def test_articles_are_sorted_newest_first(self):
        provider = FakeRSSNewsProvider(STALE_FIRST_FEED)

        articles = provider.search("AI 动态", limit=5)

        self.assertEqual([article.title for article in articles], ["Fresh AI headline", "Old AI headline"])


if __name__ == "__main__":
    unittest.main()
