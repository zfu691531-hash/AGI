from typing import Optional

from Base.Ai.providers.factory import create_chat_provider as create_base_chat_provider


def create_chat_provider(provider_name: str = "qwen", model_name: Optional[str] = None):
    return create_base_chat_provider(provider_name=provider_name, model_name=model_name)
