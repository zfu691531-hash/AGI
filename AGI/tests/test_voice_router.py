import unittest

from AGI.api.voice_router import VoiceSynthesizeRequest, VoiceTranscribeRequest, synthesize_text, transcribe_audio


class FakeVoiceService:
    def transcribe(self, audio_path: str, language: str = "zh") -> dict:
        return {"text": "打开浏览器", "language": language, "provider": "fake-asr"}

    def synthesize(self, text: str, output_path: str, voice: str = "default") -> dict:
        return {"audio_path": output_path, "provider": "fake-tts", "voice": voice}


class VoiceRouterTest(unittest.TestCase):
    def test_transcribe_endpoint_delegates_to_voice_service(self):
        result = transcribe_audio(
            VoiceTranscribeRequest(audio_path="/tmp/in.wav", language="zh"),
            user_id="u1",
            service=FakeVoiceService(),
        )

        self.assertEqual(result["data"]["text"], "打开浏览器")
        self.assertEqual(result["data"]["provider"], "fake-asr")

    def test_synthesize_endpoint_delegates_to_voice_service(self):
        result = synthesize_text(
            VoiceSynthesizeRequest(text="你好", output_path="/tmp/out.wav", voice="zh_female"),
            user_id="u1",
            service=FakeVoiceService(),
        )

        self.assertEqual(result["data"]["audio_path"], "/tmp/out.wav")
        self.assertEqual(result["data"]["provider"], "fake-tts")


if __name__ == "__main__":
    unittest.main()
