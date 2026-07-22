from __future__ import annotations

import asyncio
import json
import logging
import tempfile
import uuid
from collections.abc import AsyncIterable
from pathlib import Path
from typing import Any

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


logger = logging.getLogger(__name__)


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
        self._recognizer = sherpa_onnx.OnlineRecognizer.from_transducer(
            **{name: str(path) for name, path in files.items()},
            num_threads=2,
            sample_rate=16000,
            feature_dim=80,
            decoding_method="greedy_search",
            enable_endpoint_detection=True,
            rule1_min_trailing_silence=1.2,
            rule2_min_trailing_silence=0.9,
            rule3_min_utterance_length=15.0,
        )

    @property
    def model(self) -> str:
        return "streaming-zipformer-multi-zh-hans"

    @property
    def provider(self) -> str:
        return "sherpa-onnx-local"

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
        conn_options: APIConnectOptions,
    ) -> None:
        super().__init__(stt=stt, conn_options=conn_options, sample_rate=16000)
        self._recognizer = recognizer
        self._language = language

    def _emit(self, event_type: stt.SpeechEventType, text: str) -> None:
        self._event_ch.send_nowait(
            stt.SpeechEvent(
                type=event_type,
                alternatives=[stt.SpeechData(text=text, language=self._language)],
            )
        )

    async def _run(self) -> None:
        stream = self._recognizer.create_stream()
        last_text = ""
        quiet_duration = 0.0
        async for item in self._input_ch:
            if isinstance(item, stt.RecognizeStream._FlushSentinel):
                stream.input_finished()
                while self._recognizer.is_ready(stream):
                    self._recognizer.decode_stream(stream)
                final_text = self._recognizer.get_result(stream).strip() or last_text
                if final_text:
                    self._emit(stt.SpeechEventType.FINAL_TRANSCRIPT, final_text)
                stream = self._recognizer.create_stream()
                last_text = ""
                quiet_duration = 0.0
                continue

            samples = np.frombuffer(item.data, dtype=np.int16).astype(np.float32) / 32768.0
            rms = float(np.sqrt(np.mean(np.square(samples)))) if samples.size else 0.0
            quiet_duration = quiet_duration + item.duration if last_text and rms < 0.012 else 0.0
            stream.accept_waveform(16000, samples)
            while self._recognizer.is_ready(stream):
                self._recognizer.decode_stream(stream)
            text = self._recognizer.get_result(stream).strip()
            if text and text != last_text:
                last_text = text
                self._emit(stt.SpeechEventType.INTERIM_TRANSCRIPT, text)
            if self._recognizer.is_endpoint(stream) or quiet_duration >= 0.9:
                final_text = self._recognizer.get_result(stream).strip() or last_text
                if final_text:
                    self._emit(stt.SpeechEventType.FINAL_TRANSCRIPT, final_text)
                stream = self._recognizer.create_stream()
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
        super().__init__(
            instructions=(
                "你是 Sophie 的实时语音入口。所有回答由 Sophie 统一 Runtime 生成。"
                "适合语音时尽量自然、简洁，但不得改变 Runtime 的工具、记忆和权限决定。"
            ),
            stt=SophieSherpaSTT(),
            llm=SophieRuntimeLLMMarker(),
            # Chinese replies are deliberately cut into short phrases.  The
            # default adapter waits for roughly 20 characters, which makes a
            # short voice answer feel batch-oriented even though the LLM is
            # already streaming.
            tts=tts.StreamAdapter(
                tts=SophieNeuralTTS(voice_id),
                sentence_tokenizer=tokenize.basic.SentenceTokenizer(
                    language="chinese",
                    min_sentence_len=4,
                    stream_context_len=2,
                    retain_format=True,
                ),
            ),
        )
        self.ctx = ctx
        self.metadata = metadata
        self.session_uuid = metadata.get("session_uuid")
        self.active_request_id: str | None = None

    async def _publish_runtime_event(self, event: str, payload: dict[str, Any]) -> None:
        packet = json.dumps(
            {"event": event, "payload": payload}, ensure_ascii=False
        ).encode("utf-8")
        await self.ctx.room.local_participant.publish_data(
            packet, reliable=True, topic="sophie.runtime"
        )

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
        text = user_message.text_content.strip() if user_message and user_message.text_content else ""
        if not text:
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
        buffer = ""
        timeout = aiohttp.ClientTimeout(total=None, connect=10, sock_read=180)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as client:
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
                            await self._publish_runtime_event(event, payload)
                            if event == "content" and payload.get("content"):
                                streamed_content = True
                                yield str(payload["content"])
                            elif event == "message_end":
                                completed = True
                                if payload.get("answer") and not streamed_content:
                                    # Direct responses often arrive only at message_end.
                                    yield str(payload["answer"])
                            elif event == "error":
                                raise RuntimeError(payload.get("message") or "sophie_runtime_error")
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


server = AgentServer(host="127.0.0.1", port=8081)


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
            min_speech_duration=0.12,
            min_silence_duration=0.42,
            prefix_padding_duration=0.35,
        ),
        turn_detection="vad",
        min_endpointing_delay=0.35,
        max_endpointing_delay=1.2,
        allow_interruptions=True,
        min_interruption_duration=0.12,
        false_interruption_timeout=1.0,
        resume_false_interruption=True,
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
            "tts": "kokoro-mlx-low-latency" if agent.metadata.get("voice_id", "").startswith("kokoro-") else "cosyvoice3-streaming-local",
        },
    )


if __name__ == "__main__":
    cli.run_app(server)
