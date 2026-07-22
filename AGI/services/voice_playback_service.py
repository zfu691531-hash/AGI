import subprocess
import threading
import uuid


class VoicePlaybackService:
    def __init__(self):
        self._lock = threading.RLock()
        self._processes: dict[str, subprocess.Popen] = {}

    def speak(self, text: str) -> str:
        playback_id = uuid.uuid4().hex
        process = subprocess.Popen(
            ["say", text],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        with self._lock:
            self._processes[playback_id] = process
        return playback_id

    def stop(self, playback_id: str) -> bool:
        with self._lock:
            process = self._processes.pop(playback_id, None)
        if process is None or process.poll() is not None:
            return False
        process.terminate()
        return True


voice_playback_service = VoicePlaybackService()
