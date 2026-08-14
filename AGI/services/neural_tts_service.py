from __future__ import annotations

import base64
import io
import json
import os
from pathlib import Path
import select
import subprocess
import threading
import time
import wave
from collections.abc import Iterator

from AGI.config import agi_settings


COSY_VOICES = [
    {"id": "cosyvoice-warm", "name": "暖心伙伴", "description": "自然、亲近、有呼吸感的中文音色", "language": "普通话"},
    {"id": "cosyvoice-narrator", "name": "沉静叙述", "description": "低调克制、适合长对话的特色音色", "language": "多语言"},
]
COSY_VOICE_IDS = {voice["id"] for voice in COSY_VOICES}
KOKORO_VOICES = [
    {"id": "kokoro-xiaobei", "name": "小北", "description": "松弛、清亮的年轻女声", "language": "普通话"},
    {"id": "kokoro-xiaoni", "name": "小妮", "description": "温柔、有亲和力的女声", "language": "普通话"},
    {"id": "kokoro-xiaoxiao", "name": "晓晓", "description": "活泼、有表现力的女声", "language": "普通话"},
    {"id": "kokoro-xiaoyi", "name": "小艺", "description": "沉静、细腻的女声", "language": "普通话"},
    {"id": "kokoro-yunjian", "name": "云健", "description": "稳重、有质感的男声", "language": "普通话"},
    {"id": "kokoro-yunxi", "name": "云希", "description": "自然、年轻的男声", "language": "普通话"},
    {"id": "kokoro-yunxia", "name": "云夏", "description": "明快、有辨识度的男声", "language": "普通话"},
    {"id": "kokoro-yunyang", "name": "云扬", "description": "成熟、舒展的男声", "language": "普通话"},
    {"id": "kokoro-qinglan", "name": "清岚", "description": "清透但不甜腻的混合女声", "language": "普通话"},
    {"id": "kokoro-nuanju", "name": "暖橘", "description": "温暖、活泼的混合女声", "language": "普通话"},
    {"id": "kokoro-songmo", "name": "松墨", "description": "低沉、从容的混合男声", "language": "普通话"},
    {"id": "kokoro-chenxing", "name": "晨星", "description": "年轻、明快的混合男声", "language": "普通话"},
]
KOKORO_VOICE_IDS = {voice["id"] for voice in KOKORO_VOICES}


class NeuralTtsError(RuntimeError):
    pass


class NeuralTtsService:
    def __init__(self) -> None:
        # A synthesis iterator is advanced through asyncio.to_thread and may
        # resume on a different executor thread.  Lock is intentionally used
        # instead of the thread-owned RLock so the streaming context can be
        # released safely after the final chunk.
        self._lock = threading.Lock()
        self._process: subprocess.Popen[str] | None = None
        self._log_handle = None
        self._worker_kind: str | None = None

    @staticmethod
    def voices() -> list[dict]:
        return KOKORO_VOICES + COSY_VOICES

    def warmup(self, voice: str) -> None:
        """Load the selected local model before the first spoken response."""
        worker_kind = "kokoro" if voice in KOKORO_VOICE_IDS else "cosyvoice"
        with self._lock:
            self._start(worker_kind)

    def _readline(self, timeout: float) -> str:
        if not self._process or not self._process.stdout:
            raise NeuralTtsError("cosyvoice_worker_unavailable")
        ready, _, _ = select.select([self._process.stdout], [], [], timeout)
        if not ready:
            raise NeuralTtsError("cosyvoice_timeout")
        line = self._process.stdout.readline()
        if not line:
            raise NeuralTtsError("cosyvoice_worker_stopped")
        return line

    def _start(self, worker_kind: str) -> None:
        if self._process and self._process.poll() is None and self._worker_kind == worker_kind:
            return
        if self._process and self._process.poll() is None:
            self._process.terminate()
            self._process.wait(timeout=5)
            self._process = None
        if worker_kind == "kokoro":
            python_path = Path(os.path.expanduser(agi_settings.fast_tts_python_path))
            worker_path = Path(__file__).with_name("kokoro_tts_worker.py")
        else:
            python_path = Path(os.path.expanduser(agi_settings.neural_tts_python_path))
            worker_path = Path(__file__).with_name("cosyvoice_tts_worker.py")
        if not python_path.exists():
            raise NeuralTtsError(f"{worker_kind}_runtime_not_installed")
        log_path = Path(os.path.expanduser(agi_settings.neural_tts_log_path))
        log_path.parent.mkdir(parents=True, exist_ok=True)
        self._log_handle = log_path.open("a", encoding="utf-8")
        env = os.environ.copy()
        env["SOPHIE_COSYVOICE_RUNTIME"] = agi_settings.neural_tts_runtime_path
        env["SOPHIE_COSYVOICE_MODEL"] = agi_settings.neural_tts_model
        env["SOPHIE_KOKORO_MODEL"] = agi_settings.fast_tts_model
        self._process = subprocess.Popen(
            [str(python_path), str(worker_path)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self._log_handle,
            text=True,
            bufsize=1,
            env=env,
        )
        payload = json.loads(self._readline(agi_settings.neural_tts_startup_timeout_seconds))
        if payload.get("event") != "ready":
            raise NeuralTtsError(payload.get("error") or f"{worker_kind}_startup_failed")
        self._worker_kind = worker_kind

    def stream_synthesize(self, text: str, voice: str, instruct: str | None = None) -> Iterator[dict]:
        del instruct
        if voice == "cosyvoice-default":
            voice = "kokoro-xiaobei"
        if voice in KOKORO_VOICE_IDS:
            worker_kind = "kokoro"
        elif voice in COSY_VOICE_IDS:
            worker_kind = "cosyvoice"
        else:
            raise NeuralTtsError("unsupported_natural_voice")
        with self._lock:
            self._start(worker_kind)
            assert self._process and self._process.stdin
            try:
                self._process.stdin.write(json.dumps({"text": text, "voice": voice}, ensure_ascii=False) + "\n")
                self._process.stdin.flush()
                while True:
                    payload = json.loads(self._readline(agi_settings.neural_tts_request_timeout_seconds))
                    event = payload.get("event")
                    if event == "chunk":
                        payload["audio"] = base64.b64decode(payload.pop("audio"))
                        yield payload
                    elif event == "done":
                        return
                    else:
                        raise NeuralTtsError(payload.get("error") or "cosyvoice_generation_failed")
            except (BrokenPipeError, json.JSONDecodeError) as exc:
                self._process = None
                raise NeuralTtsError("cosyvoice_worker_failed") from exc

    def synthesize(self, text: str, voice: str, instruct: str | None = None) -> dict:
        started = time.perf_counter()
        chunks = list(self.stream_synthesize(text, voice, instruct))
        if not chunks:
            raise NeuralTtsError("cosyvoice_empty_audio")
        pcm = b"".join(chunk["audio"] for chunk in chunks)
        sample_rate = int(chunks[0]["sample_rate"])
        wav_buffer = io.BytesIO()
        with wave.open(wav_buffer, "wb") as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(sample_rate)
            output.writeframes(pcm)
        return {
            "audio": wav_buffer.getvalue(),
            "sample_rate": sample_rate,
            "voice": chunks[0]["voice"],
            "provider": "kokoro-82m-mlx" if chunks[0]["voice"].startswith("kokoro-") else "cosyvoice3-local",
            "duration_ms": round(len(pcm) / 2 / sample_rate * 1000),
            "generation_ms": round((time.perf_counter() - started) * 1000),
        }

    def status(self) -> dict:
        python_path = Path(os.path.expanduser(agi_settings.neural_tts_python_path))
        model_path = Path(os.path.expanduser(agi_settings.neural_tts_model))
        fast_python_path = Path(os.path.expanduser(agi_settings.fast_tts_python_path))
        fast_model_path = Path(os.path.expanduser(agi_settings.fast_tts_model))
        cosy_minimum_sizes = {
            "llm.pt": 1_900_000_000,
            "flow.pt": 1_200_000_000,
            "hift.pt": 80_000_000,
            "speech_tokenizer_v3.onnx": 900_000_000,
        }
        cosy_ready = (model_path / "cosyvoice3.yaml").is_file() and all(
            (model_path / name).is_file() and (model_path / name).stat().st_size >= minimum
            for name, minimum in cosy_minimum_sizes.items()
        )
        fast_weights = fast_model_path / "kokoro-v1_0.safetensors"
        return {
            "provider": "open-source-natural-voice-local",
            "runtime_installed": python_path.exists() or fast_python_path.exists(),
            "model_ready": cosy_ready,
            "model": agi_settings.neural_tts_model,
            "fast_model_ready": fast_weights.is_file() and fast_weights.stat().st_size >= 320_000_000,
            "fast_model": agi_settings.fast_tts_model,
            "worker_ready": bool(self._process and self._process.poll() is None),
            "active_provider": self._worker_kind,
        }


neural_tts_service = NeuralTtsService()
