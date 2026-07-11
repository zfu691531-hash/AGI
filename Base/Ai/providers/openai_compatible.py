from typing import Any, Dict, Generator, List, Optional

from openai import OpenAI


class OpenAICompatibleChatProvider:
    """Reusable chat provider for OpenAI-compatible local or remote APIs."""

    UNSUPPORTED_KWARGS = ("enable_thinking", "enable_search")

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434/v1",
        api_key: str = "ollama",
        model_name: str = "qwen2.5:7b",
        client: Optional[OpenAI] = None,
    ):
        self._client = client or OpenAI(base_url=base_url, api_key=api_key)
        self._model_name = model_name

    @property
    def model_name(self) -> str:
        return self._model_name

    def chat(self, messages: List[Dict[str, str]], **kwargs: Any) -> str:
        kwargs = self._prepare_kwargs(kwargs)
        response = self._client.chat.completions.create(
            model=self._pop_model(kwargs),
            messages=messages,
            **kwargs,
        )
        return response.choices[0].message.content or ""

    def stream(self, messages: List[Dict[str, str]], **kwargs: Any) -> Generator[str, None, None]:
        kwargs = self._prepare_kwargs(kwargs)
        stream = self._client.chat.completions.create(
            model=self._pop_model(kwargs),
            messages=messages,
            stream=True,
            **kwargs,
        )
        for chunk in stream:
            if chunk.choices and chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content

    @classmethod
    def _prepare_kwargs(cls, kwargs: Dict[str, Any]) -> Dict[str, Any]:
        filtered = dict(kwargs)
        for key in cls.UNSUPPORTED_KWARGS:
            filtered.pop(key, None)
        return filtered

    def _pop_model(self, kwargs: Dict[str, Any]) -> str:
        return kwargs.pop("model", None) or self._model_name
