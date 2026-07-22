"""Low-latency Apple Silicon Kokoro worker using the MLX backend."""

from __future__ import annotations

import base64
import contextlib
import json
import os
from pathlib import Path
import sys
import time
import traceback


PROTOCOL_STDOUT = sys.stdout


def respond(payload: dict) -> None:
    PROTOCOL_STDOUT.write(json.dumps(payload, ensure_ascii=False) + "\n")
    PROTOCOL_STDOUT.flush()


def main() -> None:
    model_dir = Path(os.path.expanduser(os.environ["SOPHIE_KOKORO_MODEL"]))
    with contextlib.redirect_stdout(sys.stderr):
        import numpy as np
        from mlx_audio.tts.utils import load_model

        model = load_model(str(model_dir))

    voice_file = lambda name: str(model_dir / "voices" / f"{name}.safetensors")
    voices = {
        "kokoro-xiaobei": (voice_file("zf_xiaobei"), 1.02),
        "kokoro-xiaoni": (voice_file("zf_xiaoni"), 1.02),
        "kokoro-xiaoxiao": (voice_file("zf_xiaoxiao"), 1.02),
        "kokoro-xiaoyi": (voice_file("zf_xiaoyi"), 1.02),
        "kokoro-yunjian": (voice_file("zm_yunjian"), 1.02),
        "kokoro-yunxi": (voice_file("zm_yunxi"), 1.02),
        "kokoro-yunxia": (voice_file("zm_yunxia"), 1.02),
        "kokoro-yunyang": (voice_file("zm_yunyang"), 1.02),
        "kokoro-qinglan": (f'{voice_file("zf_xiaobei")},{voice_file("zf_xiaoyi")}', 0.96),
        "kokoro-nuanju": (f'{voice_file("zf_xiaoni")},{voice_file("zf_xiaoxiao")}', 1.01),
        "kokoro-songmo": (f'{voice_file("zm_yunjian")},{voice_file("zm_yunyang")}', 0.94),
        "kokoro-chenxing": (f'{voice_file("zm_yunxi")},{voice_file("zm_yunxia")}', 1.05),
    }
    respond({"event": "ready", "model": str(model_dir), "sample_rate": model.sample_rate})
    for line in sys.stdin:
        try:
            request = json.loads(line)
            text = str(request.get("text") or "").strip()
            voice_id = str(request.get("voice") or "kokoro-xiaobei")
            profile = voices.get(voice_id)
            if not text:
                raise ValueError("text_required")
            if profile is None:
                raise ValueError("unsupported_kokoro_voice")
            voice, speed = profile
            started = time.perf_counter()
            samples = 0
            with contextlib.redirect_stdout(sys.stderr):
                results = model.generate(text=text, voice=voice, lang_code="z", speed=speed)
                for result in results:
                    audio = np.asarray(result.audio, dtype=np.float32).reshape(-1)
                    pcm = np.clip(audio * 32767.0, -32768, 32767).astype(np.int16).tobytes()
                    samples += len(pcm) // 2
                    respond(
                        {
                            "event": "chunk",
                            "audio": base64.b64encode(pcm).decode("ascii"),
                            "sample_rate": int(result.sample_rate),
                            "voice": voice_id,
                        }
                    )
            respond(
                {
                    "event": "done",
                    "voice": voice_id,
                    "duration_ms": round(samples / model.sample_rate * 1000),
                    "generation_ms": round((time.perf_counter() - started) * 1000),
                }
            )
        except Exception as exc:
            traceback.print_exc(file=sys.stderr)
            respond({"event": "error", "error": str(exc) or exc.__class__.__name__})


if __name__ == "__main__":
    main()
