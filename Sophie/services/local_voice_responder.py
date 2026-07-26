from typing import Any

from AGI.providers.provider_factory import create_chat_provider
from AGI.skills.builtin.news_research_skill import NewsResearchSkill
from AGI.skills.core.base import SkillContext
from Sophie.desktop.contracts import RequestKind
from Sophie.desktop.router import SophieRequestRouter
from Sophie.security.local_gate import LocalSafetyGate


class LocalChatAndNewsResponder:
    SYSTEM_PROMPT = (
        "你是本地电脑助手 Sophie（苏菲）。回答要自然、简短、准确。"
        "如果系统提供了实时资料，只能基于资料回答，不得编造。"
    )

    def __init__(
        self,
        chat_provider: Any = None,
        news_skill: NewsResearchSkill | None = None,
        router: SophieRequestRouter | None = None,
    ):
        self.chat_provider = chat_provider or create_chat_provider("deepseek")
        self.news_skill = news_skill
        self.router = router or SophieRequestRouter()

    def __call__(self, text: str) -> str:
        decision = self.router.route(text)
        safe_text = LocalSafetyGate().inspect(text).safe_text
        if decision.kind is RequestKind.NEWS:
            skill = self.news_skill or NewsResearchSkill()
            result = skill.run(
                SkillContext(
                    user_id="local-voice",
                    session_uuid=None,
                    user_input=safe_text,
                    is_online_search=True,
                )
            )
            if not result.success:
                return result.content
            messages = [
                {
                    "role": "system",
                    "content": f"{self.SYSTEM_PROMPT}\n\n实时新闻资料：\n{result.content}",
                },
                {
                    "role": "user",
                    "content": f"请用适合语音播报的方式简要回答：{safe_text}",
                },
            ]
        else:
            messages = [
                {"role": "system", "content": self.SYSTEM_PROMPT},
                {"role": "user", "content": safe_text},
            ]
        answer = self.chat_provider.chat(
            messages,
            enable_thinking=False,
            enable_search=False,
        )
        return (answer or "苏菲暂时没有生成有效回答。").strip()
