from AGI.voice.contracts import VoiceRuntimeOptions


class AGIVoiceService:
    def __init__(self, asr_provider, tts_provider):
        self.asr_provider = asr_provider
        self.tts_provider = tts_provider

    def transcribe(self, audio_path: str, language: str = "zh") -> dict:
        result = self.asr_provider.transcribe(audio_path, VoiceRuntimeOptions(language=language))
        return result.to_dict()

    def synthesize(self, text: str, output_path: str, voice: str = "default") -> dict:
        result = self.tts_provider.synthesize(text, output_path, VoiceRuntimeOptions(voice=voice))
        return result.to_dict()
