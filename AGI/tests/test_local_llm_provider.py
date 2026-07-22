import unittest

from AGI.providers.local_llm_provider import LocalOpenAIChatProvider


class FakeCompletions:
    def __init__(self):
        self.kwargs = None

    def create(self, **kwargs):
        self.kwargs = kwargs
        if kwargs.get("stream"):
            class Delta:
                content = "本地"

            class StreamChoice:
                delta = Delta()

            class StreamChunk:
                choices = [StreamChoice()]

            return iter([StreamChunk()])

        class Message:
            content = "本地模型回答"

        class Choice:
            message = Message()

        class Response:
            choices = [Choice()]

        return Response()


class FakeClient:
    def __init__(self):
        self.chat = type("Chat", (), {"completions": FakeCompletions()})()


class LocalOpenAIChatProviderTest(unittest.TestCase):
    def test_chat_uses_openai_compatible_client(self):
        fake_client = FakeClient()
        provider = LocalOpenAIChatProvider(client=fake_client, model_name="qwen2.5:7b")

        answer = provider.chat([{"role": "user", "content": "hi"}], temperature=0.2)

        self.assertEqual(answer, "本地模型回答")
        self.assertEqual(fake_client.chat.completions.kwargs["model"], "qwen2.5:7b")
        self.assertEqual(fake_client.chat.completions.kwargs["temperature"], 0.2)

    def test_chat_filters_qwen_specific_kwargs_for_pre_qwen3_model(self):
        fake_client = FakeClient()
        provider = LocalOpenAIChatProvider(client=fake_client, model_name="qwen2.5:7b")

        provider.chat([{"role": "user", "content": "hi"}], enable_thinking=True, enable_search=True)

        self.assertNotIn("enable_thinking", fake_client.chat.completions.kwargs)
        self.assertNotIn("enable_search", fake_client.chat.completions.kwargs)

    def test_qwen3_sends_explicit_think_false(self):
        fake_client = FakeClient()
        provider = LocalOpenAIChatProvider(client=fake_client, model_name="qwen3:8b")

        provider.chat([{"role": "user", "content": "hi"}], enable_thinking=False)

        self.assertEqual(fake_client.chat.completions.kwargs["extra_body"], {"think": False})

    def test_chat_uses_default_model_when_model_is_none(self):
        fake_client = FakeClient()
        provider = LocalOpenAIChatProvider(client=fake_client, model_name="qwen2.5:7b")

        provider.chat([{"role": "user", "content": "hi"}], model=None)

        self.assertEqual(fake_client.chat.completions.kwargs["model"], "qwen2.5:7b")

    def test_stream_uses_default_model_when_model_is_none(self):
        fake_client = FakeClient()
        provider = LocalOpenAIChatProvider(client=fake_client, model_name="qwen2.5:7b")

        chunks = list(provider.stream([{"role": "user", "content": "hi"}], model=None))

        self.assertEqual(chunks, ["本地"])
        self.assertEqual(fake_client.chat.completions.kwargs["model"], "qwen2.5:7b")


if __name__ == "__main__":
    unittest.main()
