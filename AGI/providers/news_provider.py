import html
import logging
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import List

from AGI.config import agi_settings

logger = logging.getLogger(__name__)


@dataclass
class NewsArticle:
    title: str
    url: str
    source: str = ""
    published_at: str = ""
    summary: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


class RSSNewsProvider:
    DEFAULT_FEEDS = (
        "https://news.google.com/rss?hl=zh-CN&gl=CN&ceid=CN:zh-Hans",
    )
    LATEST_INTENT_TOKENS = (
        "最近", "近期", "最新", "今天", "今日", "刚刚", "实时", "头条", "更新", "新版本"
    )
    FRESHNESS_DAYS = 14

    def __init__(self, feed_urls: List[str] = None, timeout_seconds: float = None, now: datetime = None):
        self.feed_urls = feed_urls if feed_urls is not None else self._configured_feeds()
        self.timeout_seconds = timeout_seconds or agi_settings.news_fetch_timeout_seconds
        self.now = now
        self.last_errors: list[dict[str, str]] = []

    def search(self, query: str, limit: int = 6) -> List[NewsArticle]:
        urls = self._feed_urls_for_query(query)
        articles: list[NewsArticle] = []
        seen = set()
        failed_hosts: set[str] = set()
        self.last_errors = []

        for url in urls:
            host = urllib.parse.urlparse(url).netloc
            # Query and fallback feeds commonly share the same Google News host.
            # Once that origin is unreachable, serially waiting for it again only
            # increases latency and cannot produce a different availability result.
            if host and host in failed_hosts:
                continue
            try:
                body = self._fetch(url)
                for article in self._parse_feed(body, source_name=self._source_name(url)):
                    key = article.url or article.title
                    if not key or key in seen:
                        continue
                    seen.add(key)
                    articles.append(article)
            except Exception as exc:
                if host:
                    failed_hosts.add(host)
                self.last_errors.append({"url": url, "error_type": type(exc).__name__})
                logger.warning("AGI news feed fetch failed url=%s error=%s", url, exc)

        articles = self._sort_newest_first(articles)
        if self._is_latest_intent(query):
            articles = self._filter_fresh_articles(articles)
        return articles[:limit]

    def _feed_urls_for_query(self, query: str) -> List[str]:
        normalized = self._normalize_query(query)
        urls = []
        if normalized:
            encoded = urllib.parse.quote(normalized)
            urls.append(agi_settings.news_search_rss_url_template.format(query=encoded))
        urls.extend(self.feed_urls)
        return urls

    def _fetch(self, url: str) -> str:
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": "AGIChat/0.1 (+local-dev)",
                "Accept": "application/rss+xml, application/xml, text/xml, */*",
            },
        )
        with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
            return response.read().decode("utf-8", errors="replace")

    def _parse_feed(self, xml_text: str, source_name: str = "") -> List[NewsArticle]:
        root = ET.fromstring(xml_text)
        channel_title = self._first_text(root, ["./channel/title"]) or source_name
        rss_items = root.findall("./channel/item")
        atom_items = root.findall("{http://www.w3.org/2005/Atom}entry")
        articles: list[NewsArticle] = []

        for item in rss_items:
            title = self._clean_text(self._first_text(item, ["title"]))
            url = self._clean_text(self._first_text(item, ["link"]))
            summary = self._clean_summary(self._first_text(item, ["description", "summary"]))
            source = self._clean_text(self._first_text(item, ["source"])) or channel_title
            published = self._clean_text(self._first_text(item, ["pubDate", "published", "updated"]))
            if title:
                articles.append(
                    NewsArticle(
                        title=title,
                        url=url,
                        source=source,
                        published_at=published,
                        summary=summary,
                    )
                )

        for item in atom_items:
            title = self._clean_text(self._first_text(item, ["{http://www.w3.org/2005/Atom}title"]))
            url = ""
            for link in item.findall("{http://www.w3.org/2005/Atom}link"):
                href = link.attrib.get("href")
                if href:
                    url = href
                    break
            summary = self._clean_summary(
                self._first_text(
                    item,
                    [
                        "{http://www.w3.org/2005/Atom}summary",
                        "{http://www.w3.org/2005/Atom}content",
                    ],
                )
            )
            published = self._clean_text(
                self._first_text(
                    item,
                    [
                        "{http://www.w3.org/2005/Atom}published",
                        "{http://www.w3.org/2005/Atom}updated",
                    ],
                )
            )
            if title:
                articles.append(
                    NewsArticle(
                        title=title,
                        url=url,
                        source=channel_title,
                        published_at=published,
                        summary=summary,
                    )
                )

        return articles

    @staticmethod
    def _configured_feeds() -> List[str]:
        feeds = [item.strip() for item in agi_settings.news_rss_feeds.split(",") if item.strip()]
        return feeds or list(RSSNewsProvider.DEFAULT_FEEDS)

    @staticmethod
    def _normalize_query(query: str) -> str:
        text = re.sub(r"[，。！？、,.!?]", " ", query or "")
        for token in (
            "请",
            "帮我",
            "给我",
            "一下",
            "整理",
            "汇总",
            "最新",
            "最近",
            "近期",
            "今天",
            "今日",
            "新闻",
            "资讯",
            "头条",
            "列出",
            "来源",
            "链接",
        ):
            text = text.replace(token, " ")
        text = re.sub(r"\s+", " ", text).strip()
        return text if len(text) >= 2 else ""

    @staticmethod
    def _source_name(url: str) -> str:
        host = urllib.parse.urlparse(url).netloc
        return host or "RSS"

    @staticmethod
    def _first_text(node, paths: List[str]) -> str:
        for path in paths:
            found = node.find(path)
            if found is not None and found.text:
                return found.text
        return ""

    @staticmethod
    def _clean_summary(value: str) -> str:
        value = re.sub(r"<[^>]+>", " ", value or "")
        return RSSNewsProvider._clean_text(value)[:500]

    @staticmethod
    def _clean_text(value: str) -> str:
        value = html.unescape(value or "")
        return re.sub(r"\s+", " ", value).strip()

    @classmethod
    def _is_latest_intent(cls, query: str) -> bool:
        return any(token in (query or "") for token in cls.LATEST_INTENT_TOKENS)

    def _filter_fresh_articles(self, articles: List[NewsArticle]) -> List[NewsArticle]:
        now = self._now_utc()
        fresh: list[NewsArticle] = []
        for article in articles:
            published = self._parse_published_at(article.published_at)
            if not published:
                continue
            age_days = (now - published).total_seconds() / 86400
            if 0 <= age_days <= self.FRESHNESS_DAYS:
                fresh.append(article)
        return fresh

    @classmethod
    def _sort_newest_first(cls, articles: List[NewsArticle]) -> List[NewsArticle]:
        return sorted(
            articles,
            key=lambda article: cls._parse_published_at(article.published_at) or datetime.min.replace(tzinfo=timezone.utc),
            reverse=True,
        )

    def _now_utc(self) -> datetime:
        now = self.now or datetime.now(timezone.utc)
        if now.tzinfo is None:
            return now.replace(tzinfo=timezone.utc)
        return now.astimezone(timezone.utc)

    @staticmethod
    def _parse_published_at(value: str) -> datetime | None:
        if not value:
            return None
        try:
            parsed = parsedate_to_datetime(value)
        except (TypeError, ValueError):
            return None
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
