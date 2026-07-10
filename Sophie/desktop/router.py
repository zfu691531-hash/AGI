import re
from pathlib import Path

from Sophie.desktop.contracts import DesktopAction, DesktopActionType, RequestKind, RouteDecision


class SophieRequestRouter:
    APP_ALIASES = {
        "微信": "com.tencent.xinWeChat",
        "wechat": "com.tencent.xinWeChat",
    }
    NEWS_MARKERS = ("新闻", "资讯", "热点", "头条", "news")
    WEATHER_MARKERS = ("天气", "气温", "下雨", "降温", "weather")
    KNOWN_LOCATIONS = {
        "主目录": "",
        "用户目录": "",
        "桌面": "Desktop",
        "文档": "Documents",
        "文稿": "Documents",
        "下载": "Downloads",
        "下载目录": "Downloads",
    }

    def __init__(self, home: Path | None = None):
        self.home = (home or Path.home()).expanduser().resolve()

    def route(self, text: str) -> RouteDecision:
        cleaned = self._clean(text)
        lowered = cleaned.lower()

        create_action = self._route_create_directory(cleaned)
        if create_action:
            return RouteDecision(RequestKind.DESKTOP_ACTION, action=create_action)

        for alias, bundle_id in self.APP_ALIASES.items():
            if "打开" in cleaned and alias in lowered:
                return RouteDecision(
                    RequestKind.DESKTOP_ACTION,
                    action=DesktopAction(DesktopActionType.OPEN_APP, bundle_id),
                )

        if "打开" in cleaned and any(token in cleaned for token in ("浏览器", "网页浏览器")):
            return RouteDecision(
                RequestKind.DESKTOP_ACTION,
                action=DesktopAction(DesktopActionType.OPEN_BROWSER),
            )

        known_path = self._route_known_path(cleaned)
        if known_path:
            return RouteDecision(RequestKind.DESKTOP_ACTION, action=known_path)

        explicit_path = self._route_explicit_path(cleaned)
        if explicit_path:
            return RouteDecision(RequestKind.DESKTOP_ACTION, action=explicit_path)

        if any(marker in lowered for marker in self.WEATHER_MARKERS):
            return RouteDecision(
                RequestKind.WEATHER,
                location=self._extract_weather_location(cleaned),
                requires_online=True,
            )

        if any(marker in lowered for marker in self.NEWS_MARKERS):
            return RouteDecision(RequestKind.NEWS, requires_online=True)

        return RouteDecision(RequestKind.CHAT)

    @staticmethod
    def _clean(text: str) -> str:
        return re.sub(r"\s+", " ", (text or "").strip())

    def _route_create_directory(self, text: str) -> DesktopAction | None:
        if "创建" not in text or not any(token in text for token in ("文件夹", "目录")):
            return None
        location_match = next((name for name in self.KNOWN_LOCATIONS if name in text), None)
        if not location_match:
            return None
        name_match = re.search(r"(?:叫|名为|名称为)\s*[“\"']?([^”\"']+?)[”\"']?(?:的)?(?:文件夹|目录)", text)
        if not name_match:
            return None
        name = name_match.group(1).strip()
        parent = self.home / self.KNOWN_LOCATIONS[location_match]
        return DesktopAction(DesktopActionType.CREATE_DIRECTORY, str(parent / name))

    def _route_known_path(self, text: str) -> DesktopAction | None:
        if "打开" not in text:
            return None
        for alias in sorted(self.KNOWN_LOCATIONS, key=len, reverse=True):
            if alias in text:
                return DesktopAction(
                    DesktopActionType.OPEN_PATH,
                    str(self.home / self.KNOWN_LOCATIONS[alias]),
                )
        return None

    @staticmethod
    def _route_explicit_path(text: str) -> DesktopAction | None:
        if "打开" not in text:
            return None
        match = re.search(r"打开(?:文件|目录|文件夹)?\s*[`“\"']?([~/][^`”\"']+)[`”\"']?$", text)
        if not match:
            return None
        return DesktopAction(DesktopActionType.OPEN_PATH, match.group(1).strip())

    @staticmethod
    def _extract_weather_location(text: str) -> str | None:
        candidate = text
        for prefix in ("请问", "帮我查一下", "查一下", "今天", "今日", "明天"):
            if candidate.startswith(prefix):
                candidate = candidate[len(prefix) :]
        marker_positions = [candidate.find(marker) for marker in ("天气", "气温") if marker in candidate]
        if not marker_positions:
            return None
        candidate = candidate[: min(marker_positions)].strip().rstrip("的")
        return candidate or None
