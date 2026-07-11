import logging
from typing import List, Tuple

from AGI.config import agi_settings
from AGI.providers.news_provider import NewsArticle, RSSNewsProvider

logger = logging.getLogger(__name__)


class AGIOnlineContextService:
    NEWS_MARKERS = ("新闻", "资讯", "热点", "头条", "最新", "news")

    def __init__(self, news_provider: RSSNewsProvider = None):
        self.news_provider = news_provider or RSSNewsProvider()

    def build_context(self, user_input: str, enabled: bool) -> Tuple[str, List[dict]]:
        if not enabled or not self.should_fetch_news(user_input):
            return "", []

        try:
            articles = self.news_provider.search(user_input, limit=agi_settings.news_max_items)
        except Exception as exc:
            logger.warning("AGI online news context failed: %s", exc, exc_info=True)
            return (
                "\n联网新闻检索结果：本轮新闻抓取失败。请明确告知用户无法获取实时新闻源，不要编造新闻。",
                [],
            )

        if not articles:
            return (
                "\n联网新闻检索结果：本轮没有从配置的新闻源抓取到可用条目。请明确说明结果为空，不要编造新闻。",
                [],
            )

        return self.format_news_context(articles), [article.to_dict() for article in articles]

    @classmethod
    def should_fetch_news(cls, user_input: str) -> bool:
        text = (user_input or "").lower()
        return any(marker in text for marker in cls.NEWS_MARKERS)

    @staticmethod
    def format_news_context(articles: List[NewsArticle]) -> str:
        parts = [
            "\n联网新闻检索结果（来自配置的 RSS/公开新闻源；回答新闻问题时必须优先基于这些条目，并附来源链接）："
        ]
        for idx, article in enumerate(articles, start=1):
            parts.append(
                "\n".join(
                    [
                        f"{idx}. {article.title}",
                        f"   来源：{article.source or '未知'}",
                        f"   时间：{article.published_at or '未知'}",
                        f"   链接：{article.url or '无'}",
                        f"   摘要：{article.summary or '无'}",
                    ]
                )
            )
        return "\n".join(parts)
