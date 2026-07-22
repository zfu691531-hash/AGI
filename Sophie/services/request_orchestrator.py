from dataclasses import dataclass, field
import time
from typing import Any

from AGI.skills.builtin.weather_skill import WeatherSkill
from AGI.skills.builtin.news_research_skill import NewsResearchSkill
from AGI.skills.core.base import SkillContext
from Sophie.desktop.contracts import RequestKind, RouteDecision
from Sophie.desktop.executor import MacOSDesktopExecutor
from Sophie.desktop.router import SophieRequestRouter
from Sophie.observability.runtime_monitor import SophieRuntimeMonitor, runtime_monitor


@dataclass(frozen=True)
class DirectResponse:
    answer: str
    sources: list[dict[str, Any]] = field(default_factory=list)
    skill_runs: list[dict[str, Any]] = field(default_factory=list)
    desktop_action: dict[str, Any] | None = None
    route: str = "local_tool"
    provider: str = "sophie"
    success: bool = True
    error_msg: str | None = None


class SophieRequestOrchestrator:
    def __init__(
        self,
        router: SophieRequestRouter | None = None,
        executor: MacOSDesktopExecutor | None = None,
        weather_skill: WeatherSkill | None = None,
        news_skill: NewsResearchSkill | None = None,
        monitor: SophieRuntimeMonitor | None = None,
    ):
        self.router = router or SophieRequestRouter()
        self.executor = executor or MacOSDesktopExecutor()
        self.weather_skill = weather_skill or WeatherSkill()
        self.news_skill = news_skill or NewsResearchSkill()
        self.monitor = monitor or runtime_monitor

    def route(self, text: str) -> RouteDecision:
        decision = self.router.route(text)
        self.monitor.record(
            "router",
            "route.completed",
            status="success",
            details={"kind": decision.kind.value, "requires_online": decision.requires_online},
        )
        return decision

    def handle(
        self,
        text: str,
        user_id: str,
        session_uuid: str | None,
        decision: RouteDecision | None = None,
        latitude: float | None = None,
        longitude: float | None = None,
    ) -> DirectResponse | None:
        decision = decision or self.route(text)
        if decision.kind is RequestKind.SYSTEM_STATUS:
            return DirectResponse(
                answer=(
                    "Sophie 不需要手动开启“联网开关”。系统会自动判断路线："
                    "普通聊天直接使用云端模型；最近新闻、价格、版本更新等实时问题自动使用实时搜索并显示来源；"
                    "天气使用专业天气工具；实时来源不可用时会明确失败，不会让本地模型用旧知识代替。"
                ),
                route=decision.route.value,
                provider="sophie-router",
            )
        if decision.kind is RequestKind.DESKTOP_ACTION and decision.action:
            try:
                result = self.executor.execute(decision.action)
            except (PermissionError, ValueError) as exc:
                self.monitor.record(
                    "desktop",
                    "action.denied",
                    status="denied",
                    details={"action_type": decision.action.action_type.value, "error_type": type(exc).__name__},
                )
                return DirectResponse(
                    answer=f"这个操作没有执行：{exc}",
                    desktop_action=decision.action.to_dict(),
                    route=decision.route.value,
                    provider="macos",
                )
            self.monitor.record(
                "desktop",
                "action.completed" if result.success else "action.failed",
                status="success" if result.success else "error",
                duration_ms=result.duration_ms,
                details={"action_type": decision.action.action_type.value},
            )
            return DirectResponse(
                answer=result.message,
                desktop_action=result.to_dict()["action"],
                route=decision.route.value,
                provider="macos",
            )

        if decision.kind is RequestKind.WEATHER:
            weather_started = time.monotonic()
            context = SkillContext(
                    user_id=user_id,
                    session_uuid=session_uuid,
                    user_input=text,
                    is_online_search=True,
                )
            if latitude is not None and longitude is not None:
                result = self.weather_skill.run_coordinates(context, latitude, longitude)
            else:
                result = self.weather_skill.run(context)
            self.monitor.record(
                "weather",
                "request.completed" if result.success else "request.failed",
                status="success" if result.success else "error",
                duration_ms=int((time.monotonic() - weather_started) * 1000),
                details={"source_count": len(result.sources)},
            )
            return DirectResponse(
                answer=result.content,
                sources=[source.to_dict() for source in result.sources],
                skill_runs=[result.to_dict()],
                route=decision.route.value,
                provider="open-meteo",
                success=result.success,
                error_msg=result.error_msg,
            )

        if decision.kind is RequestKind.REALTIME_SEARCH and any(
            marker in text.lower() for marker in self.router.NEWS_MARKERS
        ):
            news_started = time.monotonic()
            context = SkillContext(
                user_id=user_id,
                session_uuid=session_uuid,
                user_input=text,
                is_online_search=True,
            )
            result = self.news_skill.run(context)
            self.monitor.record(
                "news",
                "request.completed" if result.success else "request.failed",
                status="success" if result.success else "error",
                duration_ms=int((time.monotonic() - news_started) * 1000),
                details={"source_count": len(result.sources)},
            )
            return DirectResponse(
                answer=result.content,
                sources=[source.to_dict() for source in result.sources],
                skill_runs=[result.to_dict()],
                route=decision.route.value,
                provider="rss-news",
                success=result.success,
                error_msg=result.error_msg,
            )

        return None
