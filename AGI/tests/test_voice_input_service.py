import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace

import pytest

from AGI.services.voice_input_service import LocalTranscriptRefiner, VoiceInputError, VoiceInputService
from AGI.models.schemas import ChatRequest
from AGI.services.chat_service import AGIChatService


class FakeRefinementProvider:
    def chat(self, messages, **kwargs):
        return "请打开浏览器。"


class FakeAsr:
    def transcribe(self, audio_path):
        return SimpleNamespace(text="嗯 请请打开浏览器", provider="fake-whisper", duration_ms=24)


def make_service(tmp_path: Path, clock=lambda: 100.0):
    service = VoiceInputService(
        root=tmp_path,
        clock=clock,
        refiner=LocalTranscriptRefiner(FakeRefinementProvider()),
        asr_factory=lambda **kwargs: FakeAsr(),
    )
    service._run_command = lambda *args, **kwargs: subprocess.CompletedProcess([], 0, "", "")
    return service


def test_refiner_keeps_authentication_transcript_local():
    provider = FakeRefinementProvider()
    provider.chat = unittest.mock.Mock(side_effect=AssertionError("must stay local"))
    text = "密码: never-send-this"

    assert LocalTranscriptRefiner(provider).refine(text) == text
    provider.chat.assert_not_called()


def test_voice_draft_transcribes_refines_edits_and_sends(tmp_path):
    service = make_service(tmp_path)
    created = service.create("u1")
    voice_id = created["voice_input_id"]

    service.upload("u1", voice_id, b"webm", "audio/webm;codecs=opus", 1800)
    ready = service.transcribe("u1", voice_id, refine=True)

    assert ready["status"] == "ready"
    assert ready["raw_transcript"] == "嗯 请请打开浏览器"
    assert ready["refined_transcript"] == "请打开浏览器。"
    assert ready["refinement_status"] == "success"

    service.update_transcript("u1", voice_id, "请打开默认浏览器。")
    trace = service.prepare_send("u1", voice_id, "request-1", "请打开默认浏览器。")
    assert trace["type"] == "voice_transcript"
    assert trace["was_edited"] is True
    assert not (tmp_path / "u1" / voice_id).exists()
    assert service.prepare_send("u1", voice_id, "request-1", "请打开默认浏览器。")["voice_input_id"] == voice_id


def test_cancel_deletes_audio_and_prevents_transcription(tmp_path):
    service = make_service(tmp_path)
    voice_id = service.create("u1")["voice_input_id"]
    service.upload("u1", voice_id, b"webm", "audio/webm", 1000)

    result = service.cancel("u1", voice_id)

    assert result["status"] == "cancelled"
    with pytest.raises(VoiceInputError, match="voice_audio_missing"):
        service.transcribe("u1", voice_id)


def test_rejects_cross_user_and_unsupported_audio(tmp_path):
    service = make_service(tmp_path)
    voice_id = service.create("u1")["voice_input_id"]

    with pytest.raises(VoiceInputError, match="voice_input_not_found"):
        service.get("u2", voice_id)
    with pytest.raises(VoiceInputError, match="voice_audio_type_unsupported"):
        service.upload("u1", voice_id, b"bad", "text/plain", 100)


def test_cleanup_removes_expired_draft(tmp_path):
    now = [100.0]
    service = make_service(tmp_path, clock=lambda: now[0])
    voice_id = service.create("u1")["voice_input_id"]
    service.upload("u1", voice_id, b"webm", "audio/webm", 1000)
    now[0] = 1000.0

    assert service.cleanup_expired() == 1
    assert not (tmp_path / "u1" / voice_id).exists()


def test_chat_request_consumes_confirmed_voice_as_runtime_trace(monkeypatch):
    captured = {}

    def prepare(user_id, voice_input_id, request_id, text):
        captured.update(
            user_id=user_id, voice_input_id=voice_input_id, request_id=request_id, text=text,
        )
        return {"type": "voice_transcript", "voice_input_id": voice_input_id, "was_edited": True}

    monkeypatch.setattr("AGI.services.chat_service.voice_input_service.prepare_send", prepare)
    request = ChatRequest(
        message="请打开浏览器", input_type="voice_transcript", voice_input_id="voice-1",
        client_request_id="request-1",
    )

    AGIChatService._prepare_input(request, "u1")

    assert captured == {
        "user_id": "u1", "voice_input_id": "voice-1", "request_id": "request-1", "text": "请打开浏览器",
    }
    assert AGIChatService._input_trace(request)["voice_input_id"] == "voice-1"
