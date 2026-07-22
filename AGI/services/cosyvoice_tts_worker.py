"""Persistent local CosyVoice3 worker with newline-delimited streaming PCM output."""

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
    runtime_dir = Path(os.path.expanduser(os.environ["SOPHIE_COSYVOICE_RUNTIME"]))
    model_dir = Path(os.path.expanduser(os.environ["SOPHIE_COSYVOICE_MODEL"]))
    sys.path.insert(0, str(runtime_dir))
    sys.path.insert(0, str(runtime_dir / "third_party" / "Matcha-TTS"))

    with contextlib.redirect_stdout(sys.stderr):
        import numpy as np
        from cosyvoice.cli.cosyvoice import AutoModel

        model = AutoModel(model_dir=str(model_dir))

    assets = runtime_dir / "asset"
    profiles = {
        "cosyvoice-warm": {
            "mode": "zero_shot",
            "wav": assets / "zero_shot_prompt.wav",
            "prompt": "You are a helpful assistant.<|endofprompt|>希望你以后能够做的比我还好呦。",
        },
        "cosyvoice-narrator": {
            "mode": "cross_lingual",
            "wav": assets / "cross_lingual_prompt.wav",
            "prompt": "",
        },
    }
    respond({"event": "ready", "model": str(model_dir), "sample_rate": model.sample_rate})

    for line in sys.stdin:
        try:
            request = json.loads(line)
            text = str(request.get("text") or "").strip()
            voice = str(request.get("voice") or "cosyvoice-warm")
            profile = profiles.get(voice)
            if not text:
                raise ValueError("text_required")
            if profile is None:
                raise ValueError("unsupported_cosyvoice_voice")

            started = time.perf_counter()
            with contextlib.redirect_stdout(sys.stderr):
                if profile["mode"] == "zero_shot":
                    chunks = model.inference_zero_shot(
                        text,
                        profile["prompt"],
                        str(profile["wav"]),
                        stream=True,
                    )
                else:
                    chunks = model.inference_cross_lingual(
                        f"You are a helpful assistant.<|endofprompt|>{text}",
                        str(profile["wav"]),
                        stream=True,
                    )
                samples = 0
                for chunk in chunks:
                    audio = chunk["tts_speech"].detach().cpu().numpy().reshape(-1)
                    pcm = np.clip(audio * 32767.0, -32768, 32767).astype(np.int16).tobytes()
                    samples += len(pcm) // 2
                    respond(
                        {
                            "event": "chunk",
                            "audio": base64.b64encode(pcm).decode("ascii"),
                            "sample_rate": int(model.sample_rate),
                            "voice": voice,
                        }
                    )
            respond(
                {
                    "event": "done",
                    "voice": voice,
                    "duration_ms": round(samples / model.sample_rate * 1000),
                    "generation_ms": round((time.perf_counter() - started) * 1000),
                }
            )
        except Exception as exc:
            traceback.print_exc(file=sys.stderr)
            respond({"event": "error", "error": str(exc) or exc.__class__.__name__})


if __name__ == "__main__":
    main()
