import threading
import time
from typing import Any, Dict, Generator, List, Optional

from openai import OpenAI


class OpenAICompatibleChatProvider:
    """Reusable chat provider for OpenAI-compatible local or remote APIs."""

    UNSUPPORTED_KWARGS = ("enable_search",)
    _semaphores: Dict[str, threading.BoundedSemaphore] = {}
    _semaphores_guard = threading.Lock()

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:11434/v1",
        api_key: str = "ollama",
        model_name: str = "qwen2.5:7b",
        client: Optional[OpenAI] = None,
        max_concurrency: int = 1,
        concurrency_key: Optional[str] = None,
    ):
        self._client = client or OpenAI(base_url=base_url, api_key=api_key)
        self._model_name = model_name
        self._max_concurrency = max(1, int(max_concurrency))
        self._concurrency_key = concurrency_key or f"{base_url}|{model_name}|{self._max_concurrency}"
        self._last_runtime: Dict[str, Any] = {}

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def runtime_metadata(self) -> Dict[str, Any]:
        """Metrics for the last invocation, suitable for persisted RunRecord metadata."""
        return dict(self._last_runtime)

    def chat(self, messages: List[Dict[str, str]], **kwargs: Any) -> str:
        request_started = time.monotonic()
        semaphore = self._semaphore()
        semaphore.acquire()
        acquired_at = time.monotonic()
        error_type: str | None = None
        try:
            model = self._pop_model(kwargs)
            kwargs = self._prepare_kwargs(kwargs, model=model)
            response = self._client.chat.completions.create(model=model, messages=messages, **kwargs)
            completed_at = time.monotonic()
            self._record_runtime(request_started, acquired_at, None, completed_at)
            return response.choices[0].message.content or ""
        except Exception as exc:
            error_type = type(exc).__name__
            raise
        finally:
            if error_type:
                completed_at = time.monotonic()
                self._record_runtime(
                    request_started,
                    acquired_at,
                    completed_at,
                    completed_at,
                    error_type=error_type,
                )
            semaphore.release()

    def stream(self, messages: List[Dict[str, str]], **kwargs: Any) -> Generator[str, None, None]:
        request_started = time.monotonic()
        semaphore = self._semaphore()
        semaphore.acquire()
        acquired_at = time.monotonic()
        first_token_at: float | None = None
        error_type: str | None = None
        try:
            model = self._pop_model(kwargs)
            kwargs = self._prepare_kwargs(kwargs, model=model)
            stream = self._client.chat.completions.create(model=model, messages=messages, stream=True, **kwargs)
            for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    if first_token_at is None:
                        first_token_at = time.monotonic()
                        self._record_runtime(request_started, acquired_at, first_token_at, first_token_at)
                    yield chunk.choices[0].delta.content
        except Exception as exc:
            error_type = type(exc).__name__
            raise
        finally:
            completed_at = time.monotonic()
            self._record_runtime(
                request_started,
                acquired_at,
                first_token_at,
                completed_at,
                error_type=error_type,
            )
            semaphore.release()

    @classmethod
    def _prepare_kwargs(cls, kwargs: Dict[str, Any], *, model: str = "") -> Dict[str, Any]:
        filtered = dict(kwargs)
        for key in cls.UNSUPPORTED_KWARGS:
            filtered.pop(key, None)
        enable_thinking = filtered.pop("enable_thinking", None)
        if enable_thinking is not None and "qwen3" in (model or "").lower():
            extra_body = dict(filtered.pop("extra_body", None) or {})
            # Ollama's OpenAI-compatible endpoint passes this through to Qwen 3.
            # Omitting it lets the model default to thinking, so False must be explicit.
            extra_body["think"] = bool(enable_thinking)
            filtered["extra_body"] = extra_body
        return filtered

    def _pop_model(self, kwargs: Dict[str, Any]) -> str:
        return kwargs.pop("model", None) or self._model_name

    def _semaphore(self) -> threading.BoundedSemaphore:
        with self._semaphores_guard:
            semaphore = self._semaphores.get(self._concurrency_key)
            if semaphore is None:
                semaphore = threading.BoundedSemaphore(self._max_concurrency)
                self._semaphores[self._concurrency_key] = semaphore
            return semaphore

    def _record_runtime(
        self,
        request_started: float,
        acquired_at: float,
        first_token_at: float | None,
        completed_at: float,
        *,
        error_type: str | None = None,
    ) -> None:
        queue_wait_ms = max(0, int((acquired_at - request_started) * 1000))
        self._last_runtime = {
            "queue_wait_ms": queue_wait_ms,
            "ttft_ms": None if first_token_at is None else max(0, int((first_token_at - request_started) * 1000)),
            "inference_ms": max(0, int((completed_at - acquired_at) * 1000)),
            "total_ms": max(0, int((completed_at - request_started) * 1000)),
            "queued": queue_wait_ms > 0,
            "concurrency_limit": self._max_concurrency,
        }
        if error_type:
            self._last_runtime["error_type"] = error_type
