import json
import logging
import re
from dataclasses import dataclass
from typing import Optional

from AGI.prompts.memory_extraction_prompt import build_extraction_messages
from AGI.providers.chat_provider import QwenChatProvider

logger = logging.getLogger(__name__)

_JSON_RE = re.compile(r"\{[\s\S]*\}")


@dataclass
class MemoryCandidate:
    should_remember: bool
    memory_type: str = "fact"
    title: str = ""
    content: str = ""
    importance: float = 0.0


class MemoryExtractionService:
    """用 LLM 从一轮对话中抽取是否值得沉淀为长期记忆。"""

    def __init__(self, chat_provider: QwenChatProvider = None):
        self.chat_provider = chat_provider or QwenChatProvider()

    def extract(self, user_text: str, assistant_text: str) -> Optional[MemoryCandidate]:
        if not user_text or not user_text.strip():
            return None
        try:
            messages = build_extraction_messages(user_text, assistant_text or "")
            raw = self.chat_provider.chat(messages, enable_thinking=False, enable_search=False)
            return self._parse(raw)
        except Exception as exc:
            logger.warning("AGI memory extraction failed: %s", exc, exc_info=True)
            return None

    @staticmethod
    def _parse(raw: str) -> Optional[MemoryCandidate]:
        if not raw:
            return None
        text = raw.strip()
        if text.startswith("```"):
            text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
            text = re.sub(r"\n?```$", "", text).strip()
        match = _JSON_RE.search(text)
        if not match:
            return None
        try:
            data = json.loads(match.group(0))
        except json.JSONDecodeError:
            return None
        should = bool(data.get("should_remember", False))
        importance = float(data.get("importance", 0.0) or 0.0)
        importance = max(0.0, min(1.0, importance))
        return MemoryCandidate(
            should_remember=should,
            memory_type=str(data.get("memory_type", "fact") or "fact"),
            title=str(data.get("title", "") or "")[:255],
            content=str(data.get("content", "") or "")[:1000],
            importance=importance,
        )
