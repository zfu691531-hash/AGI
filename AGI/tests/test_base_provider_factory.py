import unittest
from unittest.mock import patch

from Base.Ai.providers.factory import DeepSeekChatProvider, create_chat_provider
from Base.Ai.providers.openai_compatible import OpenAICompatibleChatProvider


class _FakeLlm:
    model_name = "deepseek-chat"

    def __init__(self):
        self.calls = []

    def chat(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs.get("stream"):
            return iter(["chunk"])
        return "answer"


class BaseProviderFactoryTest(unittest.TestCase):
    def test_deepseek_does_not_send_qwen_only_options(self):
        class FakeLlm:
            model_name = "deepseek-fast"

            def __init__(self):
                self.kwargs = None

            def chat(self, messages, stream=False, **kwargs):
                self.kwargs = kwargs
                return "ok"

        llm = FakeLlm()
        provider = DeepSeekChatProvider(llm=llm)

        provider.chat([], enable_thinking=False, enable_search=False)

        self.assertNotIn("enable_thinking", llm.kwargs)
        self.assertNotIn("enable_search", llm.kwargs)
    def test_creates_local_openai_compatible_provider(self):
        provider = create_chat_provider(provider_name="local", model_name="qwen2.5:7b")

        self.assertIsInstance(provider, OpenAICompatibleChatProvider)
        self.assertEqual(provider.model_name, "qwen2.5:7b")

    def test_creates_ollama_alias_as_openai_compatible_provider(self):
        provider = create_chat_provider(provider_name="ollama", model_name="qwen2.5:7b")

        self.assertIsInstance(provider, OpenAICompatibleChatProvider)

    def test_routes_deepseek_provider_without_instantiating_live_client(self):
        expected = object()

        with patch("Base.Ai.providers.factory.DeepSeekChatProvider", return_value=expected) as provider_cls:
            provider = create_chat_provider(provider_name="deepseek", model_name="deepseek-chat")

        self.assertIs(provider, expected)
        provider_cls.assert_called_once_with(model_name="deepseek-chat")

    def test_qwen_provider_preserves_explicit_model_name(self):
        with patch("Base.Ai.llms.qwenLlm.QwenLlm.init_openai_client"):
            provider = create_chat_provider(provider_name="qwen", model_name="qwen-plus")

        self.assertEqual(provider.model_name, "qwen-plus")

    def test_deepseek_adapter_delegates_to_llm(self):
        llm = _FakeLlm()
        provider = DeepSeekChatProvider(llm=llm)

        self.assertEqual(provider.model_name, "deepseek-chat")
        self.assertEqual(provider.chat([{"role": "user", "content": "hi"}]), "answer")
        self.assertEqual(list(provider.stream([{"role": "user", "content": "hi"}])), ["chunk"])
        self.assertEqual(llm.calls[0]["stream"], False)
        self.assertEqual(llm.calls[1]["stream"], True)

    def test_rejects_unknown_provider(self):
        with self.assertRaisesRegex(ValueError, "Unsupported chat provider"):
            create_chat_provider(provider_name="missing")


if __name__ == "__main__":
    unittest.main()
