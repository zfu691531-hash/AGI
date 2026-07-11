import unittest

from Base.Ai.providers.openai_compatible import OpenAICompatibleChatProvider


class _FakeMessage:
    content = "hello"


class _FakeChoice:
    message = _FakeMessage()


class _FakeResponse:
    choices = [_FakeChoice()]


class _FakeDelta:
    content = "hi"


class _FakeStreamChoice:
    delta = _FakeDelta()


class _FakeChunk:
    choices = [_FakeStreamChoice()]


class _FakeCompletions:
    def __init__(self):
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs.get("stream"):
            return iter([_FakeChunk()])
        return _FakeResponse()


class _FakeClient:
    def __init__(self):
        self.chat = type("Chat", (), {"completions": _FakeCompletions()})()


class BaseOpenAICompatibleProviderTest(unittest.TestCase):
    def test_chat_filters_qwen_specific_kwargs_and_uses_default_model(self):
        client = _FakeClient()
        provider = OpenAICompatibleChatProvider(client=client, model_name="qwen2.5:7b")

        answer = provider.chat([{"role": "user", "content": "hi"}], enable_thinking=True, enable_search=True)

        call = client.chat.completions.calls[0]
        self.assertEqual(answer, "hello")
        self.assertEqual(call["model"], "qwen2.5:7b")
        self.assertNotIn("enable_thinking", call)
        self.assertNotIn("enable_search", call)

    def test_chat_allows_request_model_override(self):
        client = _FakeClient()
        provider = OpenAICompatibleChatProvider(client=client, model_name="qwen2.5:7b")

        provider.chat([{"role": "user", "content": "hi"}], model="llama3")

        self.assertEqual(client.chat.completions.calls[0]["model"], "llama3")

    def test_stream_yields_content_chunks(self):
        client = _FakeClient()
        provider = OpenAICompatibleChatProvider(client=client, model_name="qwen2.5:7b")

        self.assertEqual(list(provider.stream([{"role": "user", "content": "hi"}])), ["hi"])


if __name__ == "__main__":
    unittest.main()
