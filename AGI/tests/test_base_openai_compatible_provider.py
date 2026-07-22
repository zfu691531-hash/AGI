import unittest
import threading
import time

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
    def test_chat_filters_search_and_uses_default_model(self):
        client = _FakeClient()
        provider = OpenAICompatibleChatProvider(client=client, model_name="qwen2.5:7b")

        answer = provider.chat([{"role": "user", "content": "hi"}], enable_thinking=True, enable_search=True)

        call = client.chat.completions.calls[0]
        self.assertEqual(answer, "hello")
        self.assertEqual(call["model"], "qwen2.5:7b")
        self.assertNotIn("enable_thinking", call)
        self.assertNotIn("enable_search", call)
        self.assertIsNone(provider.runtime_metadata["ttft_ms"])

    def test_qwen3_explicitly_disables_thinking_for_ollama(self):
        client = _FakeClient()
        provider = OpenAICompatibleChatProvider(client=client, model_name="qwen3:8b")

        provider.chat([{"role": "user", "content": "hi"}], enable_thinking=False)

        self.assertEqual(client.chat.completions.calls[0]["extra_body"], {"think": False})

    def test_failed_invocation_still_exposes_timing_and_error_type(self):
        client = _FakeClient()

        def fail(**_kwargs):
            raise TimeoutError("timed out")

        client.chat.completions.create = fail
        provider = OpenAICompatibleChatProvider(client=client, model_name="qwen3:8b")

        with self.assertRaises(TimeoutError):
            provider.chat([{"role": "user", "content": "hi"}], enable_thinking=False)

        self.assertEqual(provider.runtime_metadata["error_type"], "TimeoutError")
        self.assertIn("total_ms", provider.runtime_metadata)

    def test_single_slot_is_shared_across_provider_instances(self):
        active = 0
        maximum = 0
        guard = threading.Lock()

        class SlowCompletions(_FakeCompletions):
            def create(self, **kwargs):
                nonlocal active, maximum
                with guard:
                    active += 1
                    maximum = max(maximum, active)
                time.sleep(0.03)
                with guard:
                    active -= 1
                return _FakeResponse()

        key = f"test-{time.monotonic_ns()}"
        clients = [_FakeClient(), _FakeClient()]
        clients[0].chat.completions = SlowCompletions()
        clients[1].chat.completions = SlowCompletions()
        providers = [
            OpenAICompatibleChatProvider(client=client, model_name="qwen3:8b", concurrency_key=key)
            for client in clients
        ]
        threads = [threading.Thread(target=p.chat, args=([{"role": "user", "content": "hi"}],)) for p in providers]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        self.assertEqual(maximum, 1)
        self.assertTrue(any(p.runtime_metadata["queue_wait_ms"] > 0 for p in providers))

    def test_chat_allows_request_model_override(self):
        client = _FakeClient()
        provider = OpenAICompatibleChatProvider(client=client, model_name="qwen2.5:7b")

        provider.chat([{"role": "user", "content": "hi"}], model="llama3")

        self.assertEqual(client.chat.completions.calls[0]["model"], "llama3")

    def test_stream_yields_content_chunks(self):
        client = _FakeClient()
        provider = OpenAICompatibleChatProvider(client=client, model_name="qwen2.5:7b")

        self.assertEqual(list(provider.stream([{"role": "user", "content": "hi"}])), ["hi"])
        self.assertIn("ttft_ms", provider.runtime_metadata)
        self.assertIsNotNone(provider.runtime_metadata["ttft_ms"])
        self.assertEqual(provider.runtime_metadata["concurrency_limit"], 1)


if __name__ == "__main__":
    unittest.main()
