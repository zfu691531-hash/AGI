import logging
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any, Dict, List

import dashscope

from AGI.config import agi_settings
from Base.Config.setting import settings

logger = logging.getLogger(__name__)


@dataclass
class GeneratedImage:
    url: str
    revised_prompt: str = ""
    width: int = None
    height: int = None
    raw: Dict[str, Any] = None


class DashScopeQwenImageProvider:
    """DashScope image provider for Qwen Image.

    DashScope's image APIs have changed names over time, so this provider keeps
    response parsing defensive while preserving a small interface for AGI.
    """

    def __init__(self, model: str = None):
        self.model = model or agi_settings.image_model
        dashscope.base_http_api_url = settings.dashscope.api_url or "https://dashscope.aliyuncs.com/api/v1"

    def generate(self, prompt: str, size: str = "1024*1024", n: int = 1) -> List[GeneratedImage]:
        try:
            image_synthesis = getattr(dashscope, "ImageSynthesis")
        except AttributeError as exc:
            raise RuntimeError("当前 dashscope SDK 不包含 ImageSynthesis，请升级 dashscope 后重试") from exc

        response = image_synthesis.call(
            api_key=settings.dashscope.api_key,
            model=self.model,
            prompt=prompt,
            n=n,
            size=size,
        )

        status_code = getattr(response, "status_code", None)
        if status_code and status_code != HTTPStatus.OK:
            message = getattr(response, "message", "") or getattr(response, "code", "")
            raise RuntimeError(f"DashScope image generation failed: {status_code} {message}")

        payload = self._to_dict(response)
        images = self._extract_images(payload)
        if not images:
            raise RuntimeError(f"DashScope image response did not contain image URLs: {payload}")
        return images

    @staticmethod
    def _to_dict(response) -> Dict[str, Any]:
        if isinstance(response, dict):
            return response
        if hasattr(response, "to_dict"):
            return response.to_dict()
        if hasattr(response, "__dict__"):
            return dict(response.__dict__)
        return {"response": str(response)}

    @classmethod
    def _extract_images(cls, payload: Dict[str, Any]) -> List[GeneratedImage]:
        output = payload.get("output") or payload.get("Output") or {}
        candidates = []
        for key in ("results", "images", "task_results"):
            value = output.get(key) if isinstance(output, dict) else None
            if value:
                candidates = value
                break
        if not candidates and "url" in output:
            candidates = [output]
        if not candidates and "results" in payload:
            candidates = payload["results"]

        images = []
        for item in candidates or []:
            if isinstance(item, str):
                images.append(GeneratedImage(url=item, raw={"url": item}))
                continue
            if not isinstance(item, dict):
                continue
            url = item.get("url") or item.get("image_url") or item.get("result_url")
            if url:
                images.append(
                    GeneratedImage(
                        url=url,
                        revised_prompt=item.get("revised_prompt") or item.get("actual_prompt") or "",
                        width=item.get("width"),
                        height=item.get("height"),
                        raw=item,
                    )
                )
        return images

