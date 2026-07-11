from dataclasses import asdict, dataclass
from typing import Any, Callable

import requests


HttpGet = Callable[..., Any]


@dataclass(frozen=True)
class WeatherReport:
    location: str
    region: str
    country: str
    temperature_c: float | None
    apparent_temperature_c: float | None
    condition: str
    temperature_max_c: float | None
    temperature_min_c: float | None
    precipitation_probability: int | None
    wind_speed_kmh: float | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class OpenMeteoWeatherProvider:
    GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
    FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
    SOURCE_URL = "https://open-meteo.com/"
    WEATHER_CODES = {
        0: "晴",
        1: "大致晴朗",
        2: "多云",
        3: "阴",
        45: "有雾",
        48: "雾凇",
        51: "小毛毛雨",
        53: "毛毛雨",
        55: "强毛毛雨",
        61: "小雨",
        63: "中雨",
        65: "大雨",
        71: "小雪",
        73: "中雪",
        75: "大雪",
        80: "小阵雨",
        81: "阵雨",
        82: "强阵雨",
        95: "雷暴",
        96: "雷暴伴小冰雹",
        99: "雷暴伴大冰雹",
    }

    def __init__(self, http_get: HttpGet | None = None, timeout_seconds: float = 8.0):
        self.http_get = http_get or requests.get
        self.timeout_seconds = timeout_seconds

    def get_weather(self, location: str) -> WeatherReport:
        query = (location or "").strip()
        if not query:
            raise ValueError("天气查询需要城市或地区")

        place = self._resolve_location(query)
        return self._forecast(place, query)

    def get_weather_by_coordinates(self, latitude: float, longitude: float) -> WeatherReport:
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise ValueError("无效的定位坐标")
        return self._forecast(
            {"name": "当前位置", "latitude": latitude, "longitude": longitude, "timezone": "auto"},
            "当前位置",
        )

    def _forecast(self, place: dict[str, Any], fallback_name: str) -> WeatherReport:
        response = self.http_get(
            self.FORECAST_URL,
            params={
                "latitude": place["latitude"],
                "longitude": place["longitude"],
                "current": "temperature_2m,apparent_temperature,weather_code,wind_speed_10m",
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
                "timezone": place.get("timezone") or "auto",
                "forecast_days": 1,
            },
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        data = response.json()
        current = data.get("current") or {}
        daily = data.get("daily") or {}
        weather_code = current.get("weather_code")
        return WeatherReport(
            location=place.get("name") or fallback_name,
            region=place.get("admin1") or "",
            country=place.get("country") or "",
            temperature_c=self._number(current.get("temperature_2m")),
            apparent_temperature_c=self._number(current.get("apparent_temperature")),
            condition=self.WEATHER_CODES.get(weather_code, "天气状况未知"),
            temperature_max_c=self._first_number(daily.get("temperature_2m_max")),
            temperature_min_c=self._first_number(daily.get("temperature_2m_min")),
            precipitation_probability=self._first_int(daily.get("precipitation_probability_max")),
            wind_speed_kmh=self._number(current.get("wind_speed_10m")),
        )

    def _resolve_location(self, query: str) -> dict[str, Any]:
        response = self.http_get(
            self.GEOCODING_URL,
            params={"name": query, "count": 1, "language": "zh", "format": "json"},
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        results = response.json().get("results") or []
        if not results:
            raise ValueError("没有找到这个城市或地区")
        return results[0]

    @staticmethod
    def _number(value: Any) -> float | None:
        return float(value) if isinstance(value, (int, float)) else None

    @classmethod
    def _first_number(cls, value: Any) -> float | None:
        return cls._number(value[0]) if isinstance(value, list) and value else None

    @staticmethod
    def _first_int(value: Any) -> int | None:
        if not isinstance(value, list) or not value or not isinstance(value[0], (int, float)):
            return None
        return int(value[0])
