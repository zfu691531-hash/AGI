from AGI.config import agi_settings
from AGI.skills.core.base import BaseSkill, SkillContext, SkillResult, SkillSource
from Sophie.desktop.router import SophieRequestRouter
from Sophie.providers.weather_provider import OpenMeteoWeatherProvider, WeatherReport


class WeatherSkill(BaseSkill):
    name = "weather"
    display_name = "天气查询"
    description = "通过 Open-Meteo 查询当前天气和今日预报。"
    risk_level = "low"
    enabled = True
    requires_online = True
    trigger_keywords = ("天气", "气温", "下雨", "降温", "weather")

    def __init__(
        self,
        provider: OpenMeteoWeatherProvider | None = None,
        default_city: str | None = None,
    ):
        self.provider = provider or OpenMeteoWeatherProvider(
            timeout_seconds=agi_settings.weather_timeout_seconds
        )
        self.default_city = agi_settings.sophie_default_city if default_city is None else default_city

    def run(self, context: SkillContext) -> SkillResult:
        decision = SophieRequestRouter().route(context.user_input)
        location = (decision.location or self.default_city or "").strip()
        if not location:
            return SkillResult(
                skill_name=self.name,
                title=self.display_name,
                content="我没有获得本次定位，请告诉我想查询哪个城市。",
                success=False,
            )
        try:
            report = self.provider.get_weather(location)
        except Exception as exc:
            return SkillResult(
                skill_name=self.name,
                title=self.display_name,
                content=f"暂时无法获取 {location} 的实时天气，请稍后再试。",
                success=False,
                error_msg=str(exc),
            )
        return SkillResult(
            skill_name=self.name,
            title=self.display_name,
            content=self._format_report(report),
            sources=[
                SkillSource(
                    title=f"{report.location} 实时天气 - Open-Meteo",
                    url=OpenMeteoWeatherProvider.SOURCE_URL,
                    source_type="weather",
                    metadata={"provider": "open-meteo", "location": report.location},
                )
            ],
            data={"report": report.to_dict()},
        )

    def run_coordinates(self, context: SkillContext, latitude: float, longitude: float) -> SkillResult:
        try:
            report = self.provider.get_weather_by_coordinates(latitude, longitude)
        except Exception as exc:
            return SkillResult(
                skill_name=self.name,
                title=self.display_name,
                content="暂时无法根据当前位置获取实时天气，请告诉我城市名称。",
                success=False,
                error_msg=str(exc),
            )
        return SkillResult(
            skill_name=self.name,
            title=self.display_name,
            content=self._format_report(report),
            sources=[
                SkillSource(
                    title="当前位置实时天气 - Open-Meteo",
                    url=OpenMeteoWeatherProvider.SOURCE_URL,
                    source_type="weather",
                    metadata={"provider": "open-meteo", "location": "browser-geolocation"},
                )
            ],
            data={"report": report.to_dict()},
        )

    @staticmethod
    def _format_report(report: WeatherReport) -> str:
        place = " ".join(filter(None, [report.country, report.region, report.location]))
        parts = [f"{place}当前{report.condition}"]
        if report.temperature_c is not None:
            parts.append(f"气温 {report.temperature_c:g}°C")
        if report.apparent_temperature_c is not None:
            parts.append(f"体感 {report.apparent_temperature_c:g}°C")
        if report.temperature_min_c is not None and report.temperature_max_c is not None:
            parts.append(f"今日 {report.temperature_min_c:g}～{report.temperature_max_c:g}°C")
        if report.precipitation_probability is not None:
            parts.append(f"最高降水概率 {report.precipitation_probability}%")
        if report.wind_speed_kmh is not None:
            parts.append(f"风速 {report.wind_speed_kmh:g} km/h")
        return "，".join(parts) + "。"
