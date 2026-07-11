from dataclasses import dataclass, field
from typing import Any, Dict, Optional


@dataclass(frozen=True)
class VoiceRuntimeOptions:
    language: str = "zh"
    voice: str = "default"
    stream: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AsrResult:
    text: str
    language: str
    duration_ms: int
    provider: str
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "text": self.text,
            "language": self.language,
            "duration_ms": self.duration_ms,
            "provider": self.provider,
            "metadata": self.metadata,
        }


@dataclass(frozen=True)
class TtsResult:
    audio_path: str
    mime_type: str
    duration_ms: int
    provider: str
    object_name: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "audio_path": self.audio_path,
            "mime_type": self.mime_type,
            "duration_ms": self.duration_ms,
            "provider": self.provider,
            "object_name": self.object_name,
            "metadata": self.metadata,
        }
