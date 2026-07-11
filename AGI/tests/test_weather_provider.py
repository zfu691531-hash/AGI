import unittest

from Sophie.providers.weather_provider import OpenMeteoWeatherProvider


class FakeResponse:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        return None

    def json(self):
        return self.data


class WeatherProviderTest(unittest.TestCase):
    def test_queries_forecast_directly_from_browser_coordinates(self):
        calls = []

        def fake_get(url, *, params=None, timeout=None):
            calls.append((url, params, timeout))
            return FakeResponse({"current": {"temperature_2m": 25, "weather_code": 1}, "daily": {}})

        report = OpenMeteoWeatherProvider(http_get=fake_get).get_weather_by_coordinates(31.23, 121.47)

        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], OpenMeteoWeatherProvider.FORECAST_URL)
        self.assertEqual(calls[0][1]["latitude"], 31.23)
        self.assertEqual(report.location, "当前位置")

    def test_calls_requests_compatible_keyword_arguments(self):
        calls = []

        def requests_compatible_get(url, *, params=None, timeout=None):
            calls.append((url, params, timeout))
            if "geocoding" in url:
                return FakeResponse(
                    {
                        "results": [
                            {
                                "name": "上海",
                                "latitude": 31.23,
                                "longitude": 121.47,
                            }
                        ]
                    }
                )
            return FakeResponse({"current": {}, "daily": {}})

        OpenMeteoWeatherProvider(http_get=requests_compatible_get).get_weather("上海")

        self.assertEqual(len(calls), 2)

    def test_resolves_city_and_returns_structured_weather(self):
        calls = []

        def fake_get(url, params, timeout):
            calls.append((url, params, timeout))
            if "geocoding" in url:
                return FakeResponse(
                    {
                        "results": [
                            {
                                "name": "上海",
                                "country": "中国",
                                "admin1": "上海市",
                                "latitude": 31.23,
                                "longitude": 121.47,
                                "timezone": "Asia/Shanghai",
                            }
                        ]
                    }
                )
            return FakeResponse(
                {
                    "current": {
                        "temperature_2m": 26.0,
                        "apparent_temperature": 27.5,
                        "weather_code": 2,
                        "wind_speed_10m": 12.0,
                    },
                    "daily": {
                        "temperature_2m_max": [29.0],
                        "temperature_2m_min": [21.0],
                        "precipitation_probability_max": [40],
                    },
                }
            )

        report = OpenMeteoWeatherProvider(http_get=fake_get, timeout_seconds=3).get_weather("上海")

        self.assertEqual(report.location, "上海")
        self.assertEqual(report.temperature_c, 26.0)
        self.assertEqual(report.apparent_temperature_c, 27.5)
        self.assertEqual(report.condition, "多云")
        self.assertEqual(report.precipitation_probability, 40)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0][1]["language"], "zh")

    def test_raises_clear_error_when_location_is_not_found(self):
        provider = OpenMeteoWeatherProvider(
            http_get=lambda _url, *, params, timeout: FakeResponse({"results": []})
        )

        with self.assertRaisesRegex(ValueError, "没有找到这个城市"):
            provider.get_weather("不存在城市")


if __name__ == "__main__":
    unittest.main()
