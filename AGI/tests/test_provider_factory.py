import unittest

from Base.Ai.providers.factory import QwenChatProvider as BaseQwenChatProvider
from Base.Ai.providers.openai_compatible import OpenAICompatibleChatProvider
from AGI.providers.chat_provider import QwenChatProvider
from AGI.providers.local_llm_provider import LocalOpenAIChatProvider
from AGI.providers.provider_factory import create_chat_provider


class ProviderFactoryTest(unittest.TestCase):
    def test_creates_local_provider(self):
        provider = create_chat_provider(provider_name="local", model_name="qwen2.5:7b")

        self.assertIsInstance(provider, LocalOpenAIChatProvider)
        self.assertEqual(provider.model_name, "qwen2.5:7b")

    def test_local_provider_reuses_base_openai_compatible_provider(self):
        provider = create_chat_provider(provider_name="local", model_name="qwen2.5:7b")

        self.assertIsInstance(provider, OpenAICompatibleChatProvider)

    def test_qwen_provider_reuses_base_qwen_adapter(self):
        self.assertIs(QwenChatProvider, BaseQwenChatProvider)

    def test_creates_ollama_alias_as_local_provider(self):
        provider = create_chat_provider(provider_name="ollama", model_name="qwen2.5:7b")

        self.assertIsInstance(provider, LocalOpenAIChatProvider)

    def test_rejects_unknown_provider(self):
        with self.assertRaisesRegex(ValueError, "Unsupported chat provider"):
            create_chat_provider(provider_name="missing")


if __name__ == "__main__":
    unittest.main()
