from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import tempfile
import time
import uuid
from collections.abc import AsyncIterable, MutableMapping
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import aiohttp
import numpy as np
import sherpa_onnx
from livekit import rtc
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    AutoSubscribe,
    JobContext,
    cli,
    inference,
    llm,
    stt,
    tokenize,
    tts,
)
from livekit.agents.types import DEFAULT_API_CONNECT_OPTIONS, NOT_GIVEN, APIConnectOptions, NotGivenOr
from livekit.agents.utils import AudioBuffer
from livekit.agents.voice.agent import ModelSettings
from livekit.plugins import silero

from AGI.config import agi_settings
from AGI.services.neural_tts_service import neural_tts_service
from AGI.services.voice_input_service import discover_asr_assets
from AGI.voice.asr import WhisperCppAsrProvider
from AGI.voice.contracts import VoiceRuntimeOptions
from Sophie.voice.desktop_control import (
    SophieDesktopRuntimeHttpClient,
    VoiceDesktopController,
    VoiceDesktopReply,
)


logger = logging.getLogger(__name__)

_ASR_FINAL_PADDING_SECONDS = 0.5
_CJK_TRANSCRIPT_GAP = re.compile(r"(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])")
_VOICE_CITATION_TOKEN = re.compile(r"^\[\s*K?\d+\s*\]$", re.IGNORECASE)

_PROXY_ENVIRONMENT_KEYS = (
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "http_proxy",
    "https_proxy",
    "all_proxy",
)


def disable_loopback_livekit_proxies(
    environment: MutableMapping[str, str] | None = None,
    livekit_url: str | None = None,
) -> bool:
    """Keep LiveKit's native job subprocesses off system HTTP proxies."""
    values = environment if environment is not None else os.environ
    target = livekit_url or values.get("LIVEKIT_URL") or values.get("AGI_LIVEKIT_URL", "")
    parsed = urlparse(target)
    if parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        return False
    for key in _PROXY_ENVIRONMENT_KEYS:
        values.pop(key, None)
    return True


def normalize_realtime_transcript(text: str) -> str:
    """Remove ASR segment gaps inside Chinese while preserving real word gaps."""
    return _CJK_TRANSCRIPT_GAP.sub("", " ".join(text.split())).strip()


class RealtimeSpeechTextFilter:
    """Remove display-only citation labels safely across streamed chunks."""

    def __init__(self) -> None:
        self._bracket_buffer = ""
        self._pending_whitespace = ""

    def feed(self, text: str) -> str:
        output: list[str] = []
        for char in text:
            if self._bracket_buffer:
                self._bracket_buffer += char
                if char == "]":
                    if _VOICE_CITATION_TOKEN.fullmatch(self._bracket_buffer):
                        self._pending_whitespace = ""
                    else:
                        output.append(self._pending_whitespace)
                        output.append(self._bracket_buffer)
                        self._pending_whitespace = ""
                    self._bracket_buffer = ""
                elif len(self._bracket_buffer) > 32:
                    output.append(self._pending_whitespace)
                    output.append(self._bracket_buffer)
                    self._pending_whitespace = ""
                    self._bracket_buffer = ""
                continue
            if char == "[":
                self._bracket_buffer = char
            elif char.isspace():
                self._pending_whitespace = " "
            else:
                output.append(self._pending_whitespace)
                self._pending_whitespace = ""
                output.append(char)
        return "".join(output)

    def flush(self) -> str:
        remainder = self._pending_whitespace + self._bracket_buffer
        self._pending_whitespace = ""
        self._bracket_buffer = ""
        return remainder


class SophieRuntimeLLMMarker(llm.LLM):
    """Enables LiveKit's pipeline; SophieRuntimeAgent supplies the real LLM node."""

    def chat(self, *args: Any, **kwargs: Any):
        raise NotImplementedError("Sophie Runtime is implemented by llm_node")


class SophieWhisperSTT(stt.STT):
    """Batch whisper.cpp adapter; LiveKit VAD supplies streaming turn boundaries."""

    def __init__(self) -> None:
        super().__init__(capabilities=stt.STTCapabilities(streaming=False, interim_results=False))
        binary, model = discover_asr_assets()
        if not binary or not model:
            raise RuntimeError("sophie_whisper_assets_missing")
        self._provider = WhisperCppAsrProvider(binary_path=binary, model_path=model)

    @property
    def model(self) -> str:
        return Path(self._provider.model_path).name

    @property
    def provider(self) -> str:
        return "whisper.cpp"

    async def _recognize_impl(
        self,
        buffer: AudioBuffer,
        *,
        language: NotGivenOr[str] = NOT_GIVEN,
        conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS,
    ) -> stt.SpeechEvent:
        del conn_options
        audio = rtc.combine_audio_frames(buffer).to_wav_bytes()
        language_code = "zh" if language is NOT_GIVEN else str(language)

        def recognize() -> str:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as handle:
                path = Path(handle.name)
                handle.write(audio)
            try:
                result = self._provider.transcribe(
                    str(path), VoiceRuntimeOptions(language=language_code or "zh")
                )
                return result.text.strip()
            finally:
                path.unlink(missing_ok=True)

        text = await asyncio.to_thread(recognize)
        return stt.SpeechEvent(
            type=stt.SpeechEventType.FINAL_TRANSCRIPT,
            alternatives=[stt.SpeechData(text=text, language=language_code or "zh")],
        )


class SophieSherpaSTT(stt.STT):
    """Local incremental Mandarin/English ASR for the realtime call path."""

    def __init__(self) -> None:
        super().__init__(capabilities=stt.STTCapabilities(streaming=True, interim_results=True))
        model_dir = Path(agi_settings.voice_streaming_asr_model_path).expanduser()
        self._endpoint_silence_seconds = min(
            1.2,
            max(0.6, float(agi_settings.voice_streaming_endpoint_silence_seconds)),
        )
        decoding_method = str(agi_settings.voice_streaming_decoding_method).strip()
        if decoding_method not in {"greedy_search", "modified_beam_search"}:
            decoding_method = "modified_beam_search"
        configured_hotwords = str(agi_settings.voice_streaming_hotwords_path).strip()
        hotwords_path = (
            Path(configured_hotwords).expanduser()
            if configured_hotwords
            else Path(__file__).with_name("desktop_hotwords.txt")
        )
        self._decoding_method = decoding_method
        self._hotwords_path = (
            hotwords_path
            if decoding_method == "modified_beam_search" and hotwords_path.is_file()
            else None
        )

        def first_model_file(*names: str) -> Path:
            return next((model_dir / name for name in names if (model_dir / name).is_file()), model_dir / names[0])

        files = {
            "tokens": model_dir / "tokens.txt",
            "encoder": first_model_file(
                "encoder-epoch-20-avg-1-chunk-16-left-128.int8.onnx",
                "encoder.int8.onnx",
                "encoder-epoch-99-avg-1.int8.onnx",
                "encoder-epoch-99-avg-1.onnx",
            ),
            "decoder": first_model_file(
                "decoder-epoch-20-avg-1-chunk-16-left-128.onnx",
                "decoder.onnx",
                "decoder-epoch-99-avg-1.int8.onnx",
                "decoder-epoch-99-avg-1.onnx",
            ),
            "joiner": first_model_file(
                "joiner-epoch-20-avg-1-chunk-16-left-128.int8.onnx",
                "joiner.int8.onnx",
                "joiner-epoch-99-avg-1.int8.onnx",
                "joiner-epoch-99-avg-1.onnx",
            ),
        }
        missing = [str(path) for path in files.values() if not path.is_file()]
        if missing:
            raise RuntimeError(f"sophie_streaming_asr_assets_missing:{','.join(missing)}")
        recognizer_options: dict[str, Any] = {
            **{name: str(path) for name, path in files.items()},
            "num_threads": 2,
            "sample_rate": 16000,
            "feature_dim": 80,
            "decoding_method": decoding_method,
            "max_active_paths": 4,
            "enable_endpoint_detection": True,
            "rule1_min_trailing_silence": max(
                0.65, self._endpoint_silence_seconds + 0.2
            ),
            "rule2_min_trailing_silence": self._endpoint_silence_seconds,
            "rule3_min_utterance_length": 15.0,
        }
        if self._hotwords_path is not None:
            recognizer_options.update(
                hotwords_file=str(self._hotwords_path),
                hotwords_score=2.0,
                modeling_unit="cjkchar",
            )
        self._recognizer = sherpa_onnx.OnlineRecognizer.from_transducer(
            **recognizer_options,
        )

    @property
    def model(self) -> str:
        return Path(agi_settings.voice_streaming_asr_model_path).expanduser().name

    @property
    def provider(self) -> str:
        return "sherpa-onnx-local"

    @property
    def decoding_method(self) -> str:
        return self._decoding_method

    def stream(
        self,
        *,
        language: NotGivenOr[str] = NOT_GIVEN,
        conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS,
    ) -> stt.RecognizeStream:
        language_code = "zh" if language is NOT_GIVEN else str(language)
        return SophieSherpaRecognizeStream(
            stt=self,
            recognizer=self._recognizer,
            language=language_code or "zh",
            endpoint_silence_seconds=self._endpoint_silence_seconds,
            conn_options=conn_options,
        )

    async def _recognize_impl(
        self,
        buffer: AudioBuffer,
        *,
        language: NotGivenOr[str] = NOT_GIVEN,
        conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS,
    ) -> stt.SpeechEvent:
        del conn_options
        frame = rtc.combine_audio_frames(buffer)
        samples = np.frombuffer(frame.data, dtype=np.int16).astype(np.float32) / 32768.0

        def recognize() -> str:
            stream = self._recognizer.create_stream()
            stream.accept_waveform(frame.sample_rate, samples)
            stream.input_finished()
            while self._recognizer.is_ready(stream):
                self._recognizer.decode_stream(stream)
            return self._recognizer.get_result(stream).strip()

        text = await asyncio.to_thread(recognize)
        language_code = "zh" if language is NOT_GIVEN else str(language)
        return stt.SpeechEvent(
            type=stt.SpeechEventType.FINAL_TRANSCRIPT,
            alternatives=[stt.SpeechData(text=text, language=language_code or "zh")],
        )


class SophieSherpaRecognizeStream(stt.RecognizeStream):
    def __init__(
        self,
        *,
        stt: SophieSherpaSTT,
        recognizer: sherpa_onnx.OnlineRecognizer,
        language: str,
        endpoint_silence_seconds: float,
        conn_options: APIConnectOptions,
    ) -> None:
        super().__init__(stt=stt, conn_options=conn_options, sample_rate=16000)
        self._recognizer = recognizer
        self._language = language
        self._endpoint_silence_seconds = endpoint_silence_seconds

    @staticmethod
    def _merge_transcript(committed: str, current: str) -> str:
        """Join recognizer segments without losing or duplicating overlap."""
        committed = committed.strip()
        current = current.strip()
        if not committed:
            return current
        if not current or committed.endswith(current):
            return committed
        if current.startswith(committed):
            return current
        overlap = 0
        for size in range(min(len(committed), len(current)), 0, -1):
            if committed.endswith(current[:size]):
                overlap = size
                break
        remainder = current[overlap:]
        if not remainder:
            return committed
        separator = " " if committed[-1].isascii() and remainder[0].isascii() else ""
        return f"{committed}{separator}{remainder}"

    def _decode_ready(self, stream: Any) -> None:
        while self._recognizer.is_ready(stream):
            self._recognizer.decode_stream(stream)

    def _finish_stream(self, stream: Any) -> str:
        # Sherpa needs a short zero tail to decode the final Chinese character.
        # This is computed immediately and does not add wall-clock silence.
        stream.accept_waveform(
            16000,
            np.zeros(int(16000 * _ASR_FINAL_PADDING_SECONDS), dtype=np.float32),
        )
        self._decode_ready(stream)
        stream.input_finished()
        self._decode_ready(stream)
        return self._recognizer.get_result(stream).strip()

    def _emit(self, event_type: stt.SpeechEventType, text: str) -> None:
        self._event_ch.send_nowait(
            stt.SpeechEvent(
                type=event_type,
                alternatives=[stt.SpeechData(text=text, language=self._language)],
            )
        )

    async def _run(self) -> None:
        stream = self._recognizer.create_stream()
        committed_text = ""
        last_text = ""
        quiet_duration = 0.0
        async for item in self._input_ch:
            if isinstance(item, stt.RecognizeStream._FlushSentinel):
                current_text = self._finish_stream(stream) or last_text
                final_text = self._merge_transcript(committed_text, current_text)
                if final_text:
                    self._emit(stt.SpeechEventType.FINAL_TRANSCRIPT, final_text)
                stream = self._recognizer.create_stream()
                committed_text = ""
                last_text = ""
                quiet_duration = 0.0
                continue

            samples = np.frombuffer(item.data, dtype=np.int16).astype(np.float32) / 32768.0
            rms = float(np.sqrt(np.mean(np.square(samples)))) if samples.size else 0.0
            has_transcript = bool(committed_text or last_text)
            quiet_duration = (
                quiet_duration + item.duration
                if has_transcript and rms < 0.012
                else 0.0
            )
            stream.accept_waveform(16000, samples)
            self._decode_ready(stream)
            text = self._recognizer.get_result(stream).strip()
            if text and text != last_text:
                last_text = text
                self._emit(
                    stt.SpeechEventType.INTERIM_TRANSCRIPT,
                    self._merge_transcript(committed_text, text),
                )
            if self._recognizer.is_endpoint(stream):
                # An internal ASR endpoint is only a decoding boundary.  It is
                # not necessarily the end of the user's conversational turn.
                # Keep accumulating until LiveKit's VAD/turn detector flushes.
                committed_text = self._merge_transcript(
                    committed_text,
                    self._recognizer.get_result(stream).strip() or last_text,
                )
                stream = self._recognizer.create_stream()
                last_text = ""
            if (committed_text or last_text) and quiet_duration >= self._endpoint_silence_seconds:
                current_text = self._finish_stream(stream) or last_text
                final_text = self._merge_transcript(committed_text, current_text)
                if final_text:
                    self._emit(stt.SpeechEventType.FINAL_TRANSCRIPT, final_text)
                stream = self._recognizer.create_stream()
                committed_text = ""
                last_text = ""
                quiet_duration = 0.0


class SophieNeuralTTS(tts.TTS):
    """Publishes Sophie neural TTS WAV audio into the LiveKit room."""

    def __init__(self, voice_id: str) -> None:
        super().__init__(
            capabilities=tts.TTSCapabilities(streaming=False),
            sample_rate=24000,
            num_channels=1,
        )
        self.voice_id = voice_id

    @property
    def model(self) -> str:
        return "sophie-neural-voice"

    @property
    def provider(self) -> str:
        return "sophie-local"

    def synthesize(
        self,
        text: str,
        *,
        conn_options: APIConnectOptions = DEFAULT_API_CONNECT_OPTIONS,
    ) -> tts.ChunkedStream:
        return SophieNeuralChunkedStream(
            tts=self,
            input_text=text,
            conn_options=conn_options,
        )


class SophieNeuralChunkedStream(tts.ChunkedStream):
    def __init__(
        self,
        *,
        tts: SophieNeuralTTS,
        input_text: str,
        conn_options: APIConnectOptions,
    ) -> None:
        super().__init__(tts=tts, input_text=input_text, conn_options=conn_options)
        self._sophie_tts = tts

    async def _run(self, output_emitter: tts.AudioEmitter) -> None:
        chunks = neural_tts_service.stream_synthesize(
            self.input_text,
            self._sophie_tts.voice_id,
            None,
        )

        def next_chunk() -> dict[str, Any] | None:
            try:
                return next(chunks)
            except StopIteration:
                return None

        initialized = False
        try:
            while (chunk := await asyncio.to_thread(next_chunk)) is not None:
                if not initialized:
                    output_emitter.initialize(
                        request_id=uuid.uuid4().hex,
                        sample_rate=int(chunk.get("sample_rate") or 24000),
                        num_channels=1,
                        mime_type="audio/pcm",
                    )
                    initialized = True
                output_emitter.push(chunk["audio"])
            if not initialized:
                raise RuntimeError("cosyvoice_empty_audio")
            output_emitter.flush()
        finally:
            await asyncio.to_thread(chunks.close)


def _parse_sse_frame(frame: str) -> tuple[str, dict[str, Any]] | None:
    event = "message"
    data: list[str] = []
    for line in frame.splitlines():
        if line.startswith("event:"):
            event = line[6:].strip()
        elif line.startswith("data:"):
            data.append(line[5:].strip())
    if not data:
        return None
    return event, json.loads("\n".join(data))


class SophieRuntimeAgent(Agent):
    def __init__(self, *, ctx: JobContext, metadata: dict[str, Any]) -> None:
        voice_id = str(metadata.get("voice_id") or "kokoro-qinglan")
        self.voice_id = voice_id
        self.sophie_stt = SophieSherpaSTT()
        super().__init__(
            instructions=(
                "你是 Sophie 的实时语音入口。所有回答由 Sophie 统一 Runtime 生成。"
                "适合语音时尽量自然、简洁，但不得改变 Runtime 的工具、记忆和权限决定。"
            ),
            stt=self.sophie_stt,
            llm=SophieRuntimeLLMMarker(),
            # Chinese replies are deliberately cut into short phrases.  The
            # default adapter waits for roughly 20 characters, which makes a
            # short voice answer feel batch-oriented even though the LLM is
            # already streaming.
            tts=tts.StreamAdapter(
                tts=SophieNeuralTTS(voice_id),
                sentence_tokenizer=tokenize.basic.SentenceTokenizer(
                    language="chinese",
                    min_sentence_len=6,
                    stream_context_len=4,
                    retain_format=True,
                ),
            ),
        )
        self.ctx = ctx
        self.metadata = metadata
        self.session_uuid = metadata.get("session_uuid")
        self.active_request_id: str | None = None
        self.voice_session: AgentSession | None = None
        desktop_session_id = str(
            self.session_uuid
            or getattr(ctx.room, "name", "")
            or f"voice-{uuid.uuid4().hex}"
        )
        self.desktop_controller = VoiceDesktopController(
            client=SophieDesktopRuntimeHttpClient(agi_settings.voice_runtime_api_url),
            session_id=desktop_session_id,
            on_event=self._handle_desktop_event,
            enabled=bool(metadata.get("desktop_control_enabled")),
        )
        self._desktop_progress_tasks: set[asyncio.Task[None]] = set()

    def _schedule_desktop_progress(self) -> None:
        async def speak_if_still_running() -> None:
            await asyncio.sleep(1.4)
            if self.desktop_controller.busy and self.voice_session is not None:
                self.voice_session.say(
                    "正在执行。",
                    allow_interruptions=True,
                    add_to_chat_ctx=False,
                )

        task = asyncio.create_task(
            speak_if_still_running(),
            name="sophie-desktop-progress-cue",
        )
        self._desktop_progress_tasks.add(task)
        task.add_done_callback(self._desktop_progress_tasks.discard)

    async def _publish_runtime_event(self, event: str, payload: dict[str, Any]) -> None:
        packet = json.dumps(
            {"event": event, "payload": payload}, ensure_ascii=False
        ).encode("utf-8")
        await self.ctx.room.local_participant.publish_data(
            packet, reliable=True, topic="sophie.runtime"
        )

    async def _handle_desktop_event(self, event: str, payload: dict[str, Any]) -> None:
        await self._publish_runtime_event(f"desktop.{event}", payload)
        session = self.voice_session
        if session is None:
            return
        if event == "approval.request":
            summary = str(payload.get("summary") or "执行下一步电脑操作")[:300]
            session.say(
                f"准备{summary}。请明确说确认允许、拒绝执行，或者点击屏幕上的按钮。",
                allow_interruptions=True,
                add_to_chat_ctx=False,
            )
        elif event == "run.completed":
            output = str(payload.get("output") or "电脑任务已经完成。").strip()
            session.say(
                output[:600] or "电脑任务已经完成。",
                allow_interruptions=True,
                add_to_chat_ctx=False,
            )
        elif event == "run.failed":
            session.say(
                "电脑任务没有完成。我已停止操作，请查看屏幕状态后再试。",
                allow_interruptions=True,
                add_to_chat_ctx=False,
            )
        elif event == "run.cancelled":
            session.say(
                "电脑任务已停止。",
                allow_interruptions=True,
                add_to_chat_ctx=False,
            )

    async def _publish_desktop_reply(self, reply: VoiceDesktopReply) -> None:
        await self._publish_runtime_event(
            "desktop.intent",
            {
                "action": reply.action,
                "enabled": self.desktop_controller.enabled,
                "active": self.desktop_controller.busy,
                "pending_approval": self.desktop_controller.pending_approval,
            },
        )

    async def handle_desktop_control(self, command: dict[str, Any]) -> None:
        action = command.get("action")
        if action == "desktop_approve":
            reply = await self.desktop_controller.resolve_approval(True)
        elif action == "desktop_deny":
            reply = await self.desktop_controller.resolve_approval(False)
        elif action == "desktop_stop":
            stopped = await self.desktop_controller.stop()
            reply = VoiceDesktopReply(
                True,
                "stopped" if stopped else "idle",
                "已请求停止当前电脑任务。" if stopped else "当前没有正在执行的电脑任务。",
            )
        elif action == "desktop_mode":
            reply = await self.desktop_controller.set_enabled(command.get("enabled") is True)
        else:
            return
        await self._publish_desktop_reply(reply)
        if reply.speech and self.voice_session is not None:
            self.voice_session.say(
                reply.speech,
                allow_interruptions=True,
                add_to_chat_ctx=False,
            )

    async def shutdown(self) -> None:
        for task in tuple(self._desktop_progress_tasks):
            task.cancel()
        if self._desktop_progress_tasks:
            await asyncio.gather(*self._desktop_progress_tasks, return_exceptions=True)
        await self.desktop_controller.close()

    async def llm_node(
        self,
        chat_ctx: llm.ChatContext,
        tools: list[llm.Tool],
        model_settings: ModelSettings,
    ) -> AsyncIterable[str]:
        del tools, model_settings
        messages = chat_ctx.messages()
        user_message = next(
            (item for item in reversed(messages) if item.role == "user"), None
        )
        text = normalize_realtime_transcript(
            user_message.text_content if user_message and user_message.text_content else ""
        )
        if not text:
            return

        desktop_reply = await self.desktop_controller.handle_utterance(text)
        if desktop_reply.handled:
            await self._publish_desktop_reply(desktop_reply)
            if desktop_reply.action == "started":
                self._schedule_desktop_progress()
            if desktop_reply.speech:
                yield desktop_reply.speech
            return

        request_id = f"realtime-{uuid.uuid4().hex}"
        self.active_request_id = request_id
        body: dict[str, Any] = {
            "message": text,
            "session_uuid": self.session_uuid,
            "memory_mode": self.metadata.get("memory_mode") or "auto",
            "client_request_id": request_id,
            "input_type": "realtime_voice",
            "enable_voice_reply": False,
        }
        if self.metadata.get("agent_id"):
            body["agent_id"] = self.metadata["agent_id"]

        completed = False
        streamed_content = False
        speech_filter = RealtimeSpeechTextFilter()
        timeout = aiohttp.ClientTimeout(total=None, connect=10, sock_read=180)
        request_started = time.perf_counter()
        first_content_at: float | None = None
        try:
            async with aiohttp.ClientSession(timeout=timeout) as client:
                for attempt in range(2):
                    buffer = ""
                    location_required = False
                    async with client.post(
                        f"{agi_settings.voice_runtime_api_url}/agi/chat/stream", json=body
                    ) as response:
                        response.raise_for_status()
                        async for raw in response.content.iter_any():
                            buffer += raw.decode("utf-8")
                            while "\n\n" in buffer:
                                frame, buffer = buffer.split("\n\n", 1)
                                parsed = _parse_sse_frame(frame)
                                if not parsed:
                                    continue
                                event, payload = parsed
                                if payload.get("session_uuid"):
                                    self.session_uuid = payload["session_uuid"]
                                published_payload = dict(payload)
                                if self.session_uuid:
                                    published_payload["session_uuid"] = self.session_uuid
                                if event == "content" and first_content_at is None:
                                    first_content_at = time.perf_counter()
                                    published_payload["voice_latency"] = {
                                        "runtime_first_content_ms": round(
                                            (first_content_at - request_started) * 1000
                                        )
                                    }
                                await self._publish_runtime_event(event, published_payload)
                                if event == "location_required":
                                    location_required = True
                                elif event == "content" and payload.get("content"):
                                    streamed_content = True
                                    spoken_content = speech_filter.feed(str(payload["content"]))
                                    if spoken_content:
                                        yield spoken_content
                                elif event == "message_end":
                                    completed = True
                                    if payload.get("answer") and not streamed_content:
                                        # Direct responses often arrive only at message_end.
                                        spoken_answer = speech_filter.feed(str(payload["answer"]))
                                        spoken_answer += speech_filter.flush()
                                        if spoken_answer:
                                            yield spoken_answer
                                elif event == "error":
                                    raise RuntimeError(payload.get("message") or "sophie_runtime_error")
                    if location_required and attempt == 0:
                        # The text UI retries the same request without location
                        # when browser geolocation is unavailable. Voice calls
                        # cannot open a permission prompt, so use the same safe
                        # fallback and let Sophie ask for a city if necessary.
                        body["location_denied"] = True
                        continue
                    break
                trailing_content = speech_filter.flush()
                if trailing_content:
                    yield trailing_content
        except asyncio.CancelledError:
            if self.active_request_id and not completed:
                await self._cancel_runtime(self.active_request_id)
            raise
        finally:
            self.active_request_id = None

    async def _cancel_runtime(self, request_id: str) -> None:
        try:
            async with aiohttp.ClientSession() as client:
                await client.post(
                    f"{agi_settings.voice_runtime_api_url}/agi/requests/{request_id}/cancel"
                )
        except Exception:
            logger.warning("Failed to cancel Sophie runtime request %s", request_id)


# LiveKit Agents otherwise copies HTTP(S)_PROXY directly into its worker
# WebSocket and ignores NO_PROXY. Sophie always connects this worker to the
# loopback-only LiveKit server, so an explicit None is required on machines
# that use a system proxy for public internet traffic.
server = AgentServer(host="127.0.0.1", port=8081, http_proxy=None)


@server.rtc_session(agent_name=agi_settings.livekit_agent_name)
async def entrypoint(ctx: JobContext) -> None:
    await ctx.connect(auto_subscribe=AutoSubscribe.AUDIO_ONLY)
    participant = await ctx.wait_for_participant()
    try:
        metadata = json.loads(participant.metadata or "{}")
    except json.JSONDecodeError:
        metadata = {}

    agent = SophieRuntimeAgent(ctx=ctx, metadata=metadata)
    session = AgentSession(
        vad=silero.VAD.load(
            min_speech_duration=0.16,
            min_silence_duration=0.45,
            prefix_padding_duration=0.35,
        ),
        turn_handling={
            "turn_detection": inference.TurnDetector(version="v1-mini"),
            "endpointing": {
                "mode": "dynamic",
                # ASR intentionally waits for a natural pause before emitting
                # FINAL_TRANSCRIPT. Keep endpointing behind that deadline so
                # LiveKit never commits an empty turn just before STT arrives.
                "min_delay": 0.85,
                "max_delay": 1.8,
                "alpha": 0.75,
            },
            "interruption": {
                "enabled": True,
                "mode": "vad",
                "min_duration": 0.4,
                "min_words": 1,
                "resume_false_interruption": True,
                "false_interruption_timeout": 1.2,
                "backchannel_boundary": (1.2, 0.8),
            },
            "preemptive_generation": {
                "enabled": False,
                "preemptive_tts": False,
            },
        },
        aec_warmup_duration=0.8,
    )

    @ctx.room.on("data_received")
    def on_data_received(packet: rtc.DataPacket) -> None:
        if packet.topic != "sophie.control":
            return
        try:
            command = json.loads(packet.data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return
        if command.get("action") == "interrupt":
            asyncio.create_task(session.interrupt(force=True))
            if agent.active_request_id:
                asyncio.create_task(agent._cancel_runtime(agent.active_request_id))
            return
        if command.get("action") in {
            "desktop_approve",
            "desktop_deny",
            "desktop_stop",
            "desktop_mode",
        }:
            asyncio.create_task(agent.handle_desktop_control(command))

    agent.voice_session = session
    ctx.add_shutdown_callback(agent.shutdown)
    await session.start(agent=agent, room=ctx.room)
    # Load the voice model while the call is being established so the first
    # answer does not pay the multi-second cold-start cost.
    await asyncio.to_thread(neural_tts_service.warmup, agent.voice_id)
    await agent._publish_runtime_event(
        "voice_ready",
        {
            "session_uuid": agent.session_uuid,
            "transport": "livekit-webrtc",
            "asr": "sherpa-onnx-streaming",
            "asr_decoding": agent.sophie_stt.decoding_method,
            "turn_detection": "livekit-v1-mini-local",
            "tts": "kokoro-mlx-low-latency" if agent.metadata.get("voice_id", "").startswith("kokoro-") else "cosyvoice3-streaming-local",
            "desktop_control_enabled": agent.desktop_controller.enabled,
        },
    )


if __name__ == "__main__":
    # AgentServer's own proxy option does not propagate to native RTC job
    # subprocesses. Clear proxy variables before the pool is created so room
    # signaling reaches the loopback LiveKit server directly.
    disable_loopback_livekit_proxies()
    cli.run_app(server)
