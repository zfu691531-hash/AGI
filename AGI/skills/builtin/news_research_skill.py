from typing import List

from AGI.config import agi_settings
from AGI.providers.news_provider import NewsArticle, RSSNewsProvider
from AGI.skills.core.base import BaseSkill, SkillContext, SkillResult, SkillSource


class NewsResearchSkill(BaseSkill):
    name = "news_research"
    display_name = "新闻检索"
    description = "通过配置的 RSS/公开新闻源检索新闻，返回来源链接。"
    risk_level = "low"
    enabled = True
    requires_online = True
    trigger_keywords = ("新闻", "资讯", "热点", "头条", "news", "更新", "进展", "动态", "发布")

    def __init__(self, news_provider: RSSNewsProvider = None):
        self.news_provider = news_provider or RSSNewsProvider()

    def run(self, context: SkillContext) -> SkillResult:
        try:
            articles = self.news_provider.search(context.user_input, limit=agi_settings.news_max_items)
        except Exception as exc:
            return SkillResult(
                skill_name=self.name,
                title="新闻检索",
                content="实时新闻源暂时不可用，本轮不会使用模型旧知识补写新闻，请稍后重试。",
                success=False,
                data={"articles": [], "provider_errors": [{"error_type": type(exc).__name__}]},
                error_msg=str(exc),
            )
        if not articles:
            provider_errors = list(getattr(self.news_provider, "last_errors", []) or [])
            return SkillResult(
                skill_name=self.name,
                title="新闻检索",
                content=(
                    "本轮没有抓取到满足时效要求的新闻条目。回答时必须明确说明"
                    "资料检索未获得可用来源，不要编造新闻，也不要把模型训练截止时间当作原因。"
                ),
                success=False,
                data={"articles": [], "provider_errors": provider_errors},
                error_msg="news sources unavailable" if provider_errors else "no fresh news articles",
            )

        return SkillResult(
            skill_name=self.name,
            title="新闻检索",
            content=self._format_articles(articles),
            sources=[
                SkillSource(
                    title=article.title,
                    url=article.url,
                    source_type="news",
                    published_at=article.published_at,
                    snippet=article.summary,
                    metadata={"source": article.source},
                )
                for article in articles
            ],
            data={"articles": [article.to_dict() for article in articles]},
        )

    @staticmethod
    def _format_articles(articles: List[NewsArticle]) -> str:
        parts = ["联网新闻检索结果（回答新闻问题时必须附来源链接）："]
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
