from typing import Any, Dict, Generator, List, Optional

from Base.Ai.providers.openai_compatible import OpenAICompatibleChatProvider


class QwenChatProvider:
    """Chat provider adapter backed by Base's Qwen LLM implementation."""

    def __init__(self, model_name: Optional[str] = None, llm: Any = None):
        if llm is None:
            from Base.Ai.llms.qwenLlm import create_qwen_llm

            llm = create_qwen_llm(model=model_name) if model_name else create_qwen_llm()
        self.llm = llm

    @property
    def model_name(self) -> str:
        return self.llm.model_name

    def chat(self, messages: List[Dict[str, str]], **kwargs: Any) -> str:
        return self.llm.chat(messages=messages, stream=False, **kwargs)

    def stream(self, messages: List[Dict[str, str]], **kwargs: Any) -> Generator:
        return self.llm.chat(messages=messages, stream=True, **kwargs)


class DeepSeekChatProvider:
    """Chat provider adapter backed by Base's DeepSeek LLM implementation."""

    def __init__(self, model_name: Optional[str] = None, llm: Any = None):
        if llm is None:
            from Base.Ai.llms.deepseekLlm import create_deepseek_llm

            llm = (
                create_deepseek_llm(model=model_name, client_max_retries=0)
                if model_name
                else create_deepseek_llm(client_max_retries=0)
            )
        self.llm = llm

    @property
    def model_name(self) -> str:
        return self.llm.model_name

    def chat(self, messages: List[Dict[str, str]], **kwargs: Any) -> str:
        kwargs.pop("enable_thinking", None)
        kwargs.pop("enable_search", None)
        kwargs.pop("search_options", None)
        return self.llm.chat(messages=messages, stream=False, **kwargs)

    def stream(self, messages: List[Dict[str, str]], **kwargs: Any) -> Generator:
        kwargs.pop("enable_thinking", None)
        kwargs.pop("enable_search", None)
        kwargs.pop("search_options", None)
        return self.llm.chat(messages=messages, stream=True, **kwargs)


def create_chat_provider(provider_name: str = "qwen", model_name: Optional[str] = None):
    normalized = (provider_name or "qwen").lower()
    if normalized == "qwen":
        return QwenChatProvider(model_name=model_name)
    if normalized == "deepseek":
        return DeepSeekChatProvider(model_name=model_name)
    if normalized in {"local", "ollama", "openai-compatible"}:
        return OpenAICompatibleChatProvider(model_name=model_name or "qwen2.5:7b")
    raise ValueError(f"Unsupported chat provider: {provider_name}")
