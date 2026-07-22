from Base.Config.logConfig import setup_logging
from Base.Config.setting import settings

setup_logging()

__all__ = ['settings', 'default_qwen_llm']


def __getattr__(name: str):
    if name == 'default_qwen_llm':
        from Base.Ai.llms.qwenLlm import get_default_qwen_llm
        return get_default_qwen_llm()
    raise AttributeError(name)
