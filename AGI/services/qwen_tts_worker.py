"""Persistent MLX Qwen3-TTS worker.

This process runs in a dedicated virtualenv because the main Sophie backend does
not depend on MLX.  Requests and responses are newline-delimited JSON on stdio.
"""

from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import traceback
import uuid


PROTOCOL_STDOUT = sys.stdout


def respond(payload: dict) -> None:
    PROTOCOL_STDOUT.write(json.dumps(payload, ensure_ascii=False) + "\n")
    PROTOCOL_STDOUT.flush()


def main() -> None:
    model_name = os.path.expanduser(
        os.environ.get(
            "SOPHIE_QWEN_TTS_MODEL",
            "~/.cache/sophie/models/Qwen3-TTS-12Hz-0.6B-CustomVoice-8bit",
        )
    )
    output_root = Path(tempfile.gettempdir()) / "sophie-qwen-tts"
    output_root.mkdir(parents=True, exist_ok=True)

    with contextlib.redirect_stdout(sys.stderr):
        import mlx.core as mx
        import numpy as np
        from mlx_audio.tts.utils import load_model
        from scipy.io import wavfile

        model = load_model(model_name)

    respond({"event": "ready", "model": model_name})
    for line in sys.stdin:
        try:
            request = json.loads(line)
            text = str(request.get("text") or "").strip()
            voice = str(request.get("voice") or "Vivian")
            instruct = str(request.get("instruct") or "").strip() or None
            language = {"Dylan": "Beijing_Dialect", "Eric": "Sichuan_Dialect"}.get(voice, "Chinese")
            if not text:
                raise ValueError("text_required")
            started = time.perf_counter()
            with contextlib.redirect_stdout(sys.stderr):
                results = list(
                    model.generate(
                        text=text,
                        voice=voice,
                        instruct=instruct,
                        lang_code=language,
                        temperature=0.75,
                        top_p=0.95,
                        repetition_penalty=1.08,
                        verbose=False,
                    )
                )
            if not results:
                raise RuntimeError("empty_audio")
            audio = mx.concatenate([result.audio for result in results], axis=0) if len(results) > 1 else results[0].audio
            audio_np = np.asarray(audio, dtype=np.float32).reshape(-1)
            sample_rate = int(results[0].sample_rate)
            output_path = output_root / f"{uuid.uuid4().hex}.wav"
            wavfile.write(output_path, sample_rate, np.clip(audio_np * 32767.0, -32768, 32767).astype(np.int16))
            respond(
                {
                    "event": "result",
                    "path": str(output_path),
                    "sample_rate": sample_rate,
                    "duration_ms": round(len(audio_np) / sample_rate * 1000),
                    "generation_ms": round((time.perf_counter() - started) * 1000),
                    "voice": voice,
                }
            )
        except Exception as exc:  # worker must survive one bad request
            traceback.print_exc(file=sys.stderr)
            respond({"event": "error", "error": str(exc) or exc.__class__.__name__})


if __name__ == "__main__":
    main()
