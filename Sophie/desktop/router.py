import re
from pathlib import Path

from Sophie.desktop.contracts import (
    DesktopAction,
    DesktopActionType,
    ProcessingRoute,
    RequestKind,
    RouteDecision,
    TaskProfile,
)
from Sophie.security.local_gate import LocalSafetyGate


class SophieRequestRouter:
    APP_ALIASES = {
        "微信": "com.tencent.xinWeChat",
        "wechat": "com.tencent.xinWeChat",
    }
    NEWS_MARKERS = ("新闻", "资讯", "热点", "头条", "news")
    FRESHNESS_MARKERS = (
        "最近", "近期", "最新", "现在", "目前", "当前", "今天", "今日", "今年", "刚刚", "刚才",
        "recent", "latest", "today", "current", "now",
    )
    VOLATILE_MARKERS = (
        "更新", "新版", "新版本", "发布", "上线", "进展", "动态", "变化",
        "价格", "汇率", "股价", "行情", "比赛", "赛程", "政策", "法规", "规则",
        "排名", "负责人", "ceo", "总统", "版本", "可用性",
    )
    INHERENT_REALTIME_MARKERS = (
        "汇率", "股价", "行情", "油价", "金价", "利率", "多少钱", "价格", "库存",
        "下一场比赛", "赛程", "营业时间", "运营时间", "运营到几点", "航班", "延误",
        "签证", "稳定版本", "当前版本", "ceo", "总统", "在任", "票房", "实时排名",
        "空气质量", "路况", "交通状况",
    )
    STRONG_REALTIME_PHRASES = ("今天有什么", "今日有什么", "发生了什么", "值得关注")
    SYSTEM_STATUS_MARKERS = ("联网", "网络搜索", "搜索功能", "实时搜索")
    REASONING_MARKERS = ("深入分析", "详细分析", "严谨推理", "复杂推理", "长文分析", "deep analysis")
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

    def __init__(self, home: Path | None = None, safety_gate: LocalSafetyGate | None = None):
        self.home = (home or Path.home()).expanduser().resolve()
        self.safety_gate = safety_gate or LocalSafetyGate()

    def route(self, text: str) -> RouteDecision:
        cleaned = self._clean(text)
        lowered = cleaned.lower()
        safety = self.safety_gate.inspect(cleaned)

        def decision(
            kind: RequestKind,
            *,
            route: ProcessingRoute,
            action: DesktopAction | None = None,
            location: str | None = None,
            requires_online: bool = False,
            needs_location: bool = False,
        ) -> RouteDecision:
            return RouteDecision(
                kind=kind,
                action=action,
                location=location,
                requires_online=requires_online,
                route=route,
                profile=TaskProfile(
                    requires_realtime=route in {ProcessingRoute.CLOUD_SEARCH, ProcessingRoute.WEATHER_TOOL},
                    requires_reasoning=route is ProcessingRoute.CLOUD_REASONING,
                    sensitive_fields=safety.sensitive_fields,
                    local_action=route is ProcessingRoute.LOCAL_TOOL,
                ),
                safe_text=safety.safe_text,
                needs_location=needs_location,
            )

        if self._is_system_status_question(lowered):
            return decision(RequestKind.SYSTEM_STATUS, route=ProcessingRoute.LOCAL_TOOL)

        create_action = self._route_create_directory(cleaned)
        if create_action:
            return decision(RequestKind.DESKTOP_ACTION, route=ProcessingRoute.LOCAL_TOOL, action=create_action)

        for alias, bundle_id in self.APP_ALIASES.items():
            if "打开" in cleaned and alias in lowered:
                return decision(
                    RequestKind.DESKTOP_ACTION,
                    route=ProcessingRoute.LOCAL_TOOL,
                    action=DesktopAction(DesktopActionType.OPEN_APP, bundle_id),
                )

        if "打开" in cleaned and any(token in cleaned for token in ("浏览器", "网页浏览器")):
            return decision(
                RequestKind.DESKTOP_ACTION,
                route=ProcessingRoute.LOCAL_TOOL,
                action=DesktopAction(DesktopActionType.OPEN_BROWSER),
            )

        known_path = self._route_known_path(cleaned)
        if known_path:
            return decision(RequestKind.DESKTOP_ACTION, route=ProcessingRoute.LOCAL_TOOL, action=known_path)

        explicit_path = self._route_explicit_path(cleaned)
        if explicit_path:
            return decision(RequestKind.DESKTOP_ACTION, route=ProcessingRoute.LOCAL_TOOL, action=explicit_path)

        if any(marker in lowered for marker in self.WEATHER_MARKERS):
            location = self._extract_weather_location(cleaned)
            return decision(
                RequestKind.WEATHER,
                route=ProcessingRoute.WEATHER_TOOL,
                location=location,
                requires_online=True,
                needs_location=not bool(location),
            )

        if self._requires_realtime(lowered):
            return decision(
                RequestKind.REALTIME_SEARCH,
                route=ProcessingRoute.CLOUD_SEARCH,
                requires_online=True,
            )

        if any(marker in lowered for marker in self.REASONING_MARKERS):
            return decision(RequestKind.CHAT, route=ProcessingRoute.CLOUD_REASONING)

        return decision(RequestKind.CHAT, route=ProcessingRoute.CLOUD_FAST)

    @classmethod
    def _is_system_status_question(cls, text: str) -> bool:
        return any(marker in text for marker in cls.SYSTEM_STATUS_MARKERS) and any(
            marker in text for marker in ("开启", "打开", "关闭", "为什么", "能不能", "可用", "状态", "怎么")
        )

    @classmethod
    def _requires_realtime(cls, text: str) -> bool:
        if any(
            marker in text
            for marker in cls.NEWS_MARKERS + cls.STRONG_REALTIME_PHRASES + cls.INHERENT_REALTIME_MARKERS
        ):
            return True
        has_freshness = any(marker in text for marker in cls.FRESHNESS_MARKERS)
        has_volatile_subject = any(marker in text for marker in cls.VOLATILE_MARKERS)
        return has_freshness and has_volatile_subject or "新版本" in text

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
        candidate = (text or "").strip()
        marker_positions = [candidate.find(marker) for marker in ("天气", "气温") if marker in candidate]
        if not marker_positions:
            return None
        candidate = candidate[: min(marker_positions)].strip().rstrip("的")
        candidate = re.sub(
            r"^(?:请问|请|帮我|麻烦)?\s*(?:查询|查一下|查查|查|看看|看一下)?\s*",
            "",
            candidate,
        )
        candidate = re.sub(r"^(?:今天|今日|明天|明日|后天)\s*", "", candidate)
        candidate = re.sub(r"\s*(?:今天|今日|明天|明日|后天)$", "", candidate)
        candidate = candidate.strip().rstrip("的").strip()
        return candidate or None
