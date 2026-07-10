from dataclasses import dataclass, replace
from enum import Enum
from typing import Any


class RequestKind(str, Enum):
    DESKTOP_ACTION = "desktop_action"
    WEATHER = "weather"
    NEWS = "news"
    CHAT = "chat"


class DesktopActionType(str, Enum):
    OPEN_APP = "open_app"
    OPEN_BROWSER = "open_browser"
    OPEN_PATH = "open_path"
    CREATE_DIRECTORY = "create_directory"


@dataclass(frozen=True)
class DesktopAction:
    action_type: DesktopActionType
    target: str = ""

    def with_target(self, target: str) -> "DesktopAction":
        return replace(self, target=target)

    def to_dict(self) -> dict[str, str]:
        return {"action_type": self.action_type.value, "target": self.target}


@dataclass(frozen=True)
class RouteDecision:
    kind: RequestKind
    action: DesktopAction | None = None
    location: str | None = None
    requires_online: bool = False


@dataclass(frozen=True)
class ExecutionResult:
    success: bool
    action: DesktopAction
    message: str
    duration_ms: int = 0
    error: str | None = None
    metadata: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "success": self.success,
            "action": self.action.to_dict(),
            "message": self.message,
            "duration_ms": self.duration_ms,
            "error": self.error,
            "metadata": self.metadata or {},
        }
