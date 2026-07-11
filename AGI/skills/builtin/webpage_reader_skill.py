import re
import urllib.request
from html.parser import HTMLParser
from typing import Callable, Optional

from AGI.config import agi_settings
from AGI.skills.core.base import BaseSkill, SkillContext, SkillResult, SkillSource


class _ReadableHTMLParser(HTMLParser):
    SKIP_TAGS = {"script", "style", "nav", "footer", "header", "aside"}

    def __init__(self):
        super().__init__()
        self.title = ""
        self._in_title = False
        self._skip_depth = 0
        self._chunks: list[str] = []

    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        if tag == "title":
            self._in_title = True
        if tag in self.SKIP_TAGS:
            self._skip_depth += 1
        if tag in {"p", "article", "section", "br", "li", "h1", "h2", "h3"}:
            self._chunks.append("\n")

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag == "title":
            self._in_title = False
        if tag in self.SKIP_TAGS and self._skip_depth:
            self._skip_depth -= 1
        if tag in {"p", "article", "section", "li", "h1", "h2", "h3"}:
            self._chunks.append("\n")

    def handle_data(self, data):
        text = re.sub(r"\s+", " ", data or "").strip()
        if not text:
            return
        if self._in_title:
            self.title = f"{self.title} {text}".strip()
        elif self._skip_depth == 0:
            self._chunks.append(text)

    def readable_text(self) -> str:
        text = "\n".join(chunk.strip() for chunk in self._chunks if chunk.strip())
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text.strip()


class WebPageReaderSkill(BaseSkill):
    name = "webpage_reader"
    display_name = "网页阅读"
    description = "读取用户提供的 URL，提取标题、正文摘要和来源。"
    risk_level = "low"
    enabled = True
    requires_online = True
    trigger_keywords = ("http://", "https://", "网页", "网址", "url")

    URL_RE = re.compile(r"https?://[^\s，。！？)）]+")

    def __init__(self, fetcher: Optional[Callable[[str, float], str]] = None):
        self.fetcher = fetcher or self._fetch

    def run(self, context: SkillContext) -> SkillResult:
        url = self._extract_url(context.user_input)
        if not url:
            return SkillResult(
                skill_name=self.name,
                title="网页阅读",
                content="没有找到 URL。请提供一个以 http:// 或 https:// 开头的网页链接。",
                success=False,
            )

        html = self.fetcher(url, agi_settings.webpage_fetch_timeout_seconds)
        title, text = self._extract_readable_content(html)
        if not text:
            return SkillResult(
                skill_name=self.name,
                title="网页阅读",
                content="网页已读取，但没有抽取到可用正文。回答时请说明该网页正文不可用。",
                success=False,
                sources=[SkillSource(title=title or url, url=url, source_type="webpage")],
            )

        snippet = text[:1800]
        page_title = title or url
        return SkillResult(
            skill_name=self.name,
            title="网页阅读",
            content=f"网页标题：{page_title}\n网页链接：{url}\n正文摘录：\n{snippet}",
            sources=[SkillSource(title=page_title, url=url, source_type="webpage", snippet=snippet[:500])],
            data={"url": url, "title": page_title, "text": text},
        )

    @classmethod
    def _extract_url(cls, text: str) -> str:
        match = cls.URL_RE.search(text or "")
        return match.group(0) if match else ""

    @staticmethod
    def _extract_readable_content(html: str) -> tuple[str, str]:
        parser = _ReadableHTMLParser()
        parser.feed(html or "")
        return parser.title.strip(), parser.readable_text()

    @staticmethod
    def _fetch(url: str, timeout: float) -> str:
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": "AGIChat/0.1 (+local-dev)",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            },
        )
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read().decode("utf-8", errors="replace")
