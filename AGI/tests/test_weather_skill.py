import unittest

from AGI.skills.builtin.weather_skill import WeatherSkill
from AGI.skills.core.base import SkillContext
from Sophie.providers.weather_provider import WeatherReport


class FakeWeatherProvider:
    def __init__(self):
        self.locations = []

    def get_weather(self, location):
        self.locations.append(location)
        return WeatherReport(
            location=location,
            region="上海市",
            country="中国",
            temperature_c=26.0,
            apparent_temperature_c=27.5,
            condition="多云",
            temperature_max_c=29.0,
            temperature_min_c=21.0,
            precipitation_probability=40,
            wind_speed_kmh=12.0,
        )


class WeatherSkillTest(unittest.TestCase):
    def test_uses_explicit_city_from_user_input(self):
        provider = FakeWeatherProvider()
        skill = WeatherSkill(provider=provider, default_city="北京")

        result = skill.run(
            SkillContext(user_id="u1", session_uuid=None, user_input="今天上海天气怎么样")
        )

        self.assertTrue(result.success)
        self.assertEqual(provider.locations, ["上海"])
        self.assertIn("26", result.content)
        self.assertEqual(result.sources[0].source_type, "weather")

    def test_uses_default_city_when_input_has_no_location(self):
        provider = FakeWeatherProvider()
        skill = WeatherSkill(provider=provider, default_city="深圳")

        result = skill.run(
            SkillContext(user_id="u1", session_uuid=None, user_input="今天天气怎么样")
        )

        self.assertTrue(result.success)
        self.assertEqual(provider.locations, ["深圳"])

    def test_requests_city_when_no_explicit_or_default_location_exists(self):
        skill = WeatherSkill(provider=FakeWeatherProvider(), default_city="")

        result = skill.run(
            SkillContext(user_id="u1", session_uuid=None, user_input="今天天气怎么样")
        )

        self.assertFalse(result.success)
        self.assertIn("哪个城市", result.content)


if __name__ == "__main__":
    unittest.main()
