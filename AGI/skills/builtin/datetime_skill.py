from datetime import datetime
from typing import Callable, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from AGI.config import agi_settings
from AGI.skills.core.base import BaseSkill, SkillContext, SkillResult


class DateTimeSkill(BaseSkill):
    name = "datetime"
    display_name = "日期时间"
    description = "回答当前日期、时间、星期和时区。"
    risk_level = "low"
    enabled = True
    requires_online = False
    trigger_keywords = ("今天", "几号", "日期", "星期", "几点", "时间", "现在")

    def __init__(self, now_provider: Optional[Callable[[], datetime]] = None):
        self.now_provider = now_provider

    def run(self, context: SkillContext) -> SkillResult:
        now = self._now()
        weekday_names = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
        weekday = weekday_names[now.weekday()]
        content = (
            f"当前日期是 {now.year} 年 {now.month} 月 {now.day} 日，{weekday}。"
            f"当前时间是 {now:%H:%M:%S}，时区 {self._timezone_name(now)}。"
        )
        return SkillResult(
            skill_name=self.name,
            title="当前日期时间",
            content=content,
            data={
                "date": now.strftime("%Y-%m-%d"),
                "time": now.strftime("%H:%M:%S"),
                "weekday": weekday,
                "timezone": self._timezone_name(now),
            },
        )

    def _now(self) -> datetime:
        if self.now_provider:
            return self.now_provider()
        timezone = agi_settings.timezone
        try:
            tzinfo = ZoneInfo(timezone)
        except ZoneInfoNotFoundError:
            tzinfo = ZoneInfo("UTC")
        return datetime.now(tzinfo)

    @staticmethod
    def _timezone_name(now: datetime) -> str:
        return getattr(now.tzinfo, "key", None) or str(now.tzinfo) or agi_settings.timezone
