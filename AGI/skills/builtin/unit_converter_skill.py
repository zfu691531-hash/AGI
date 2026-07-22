import re

from AGI.skills.core.base import BaseSkill, SkillContext, SkillResult


class UnitConverterSkill(BaseSkill):
    name = "unit_converter"
    display_name = "单位换算"
    description = "在本地换算常见长度、重量、温度和数据容量单位。"
    risk_level = "low"
    enabled = True
    requires_online = False
    trigger_keywords = ("换算", "转换成", "convert", "摄氏", "华氏", "公里", "英里")

    _aliases = {
        "米": "m", "m": "m", "千米": "km", "公里": "km", "km": "km",
        "厘米": "cm", "cm": "cm", "毫米": "mm", "mm": "mm",
        "英寸": "in", "inch": "in", "in": "in", "英尺": "ft", "ft": "ft",
        "英里": "mi", "mile": "mi", "mi": "mi",
        "克": "g", "g": "g", "千克": "kg", "公斤": "kg", "kg": "kg",
        "磅": "lb", "lb": "lb", "盎司": "oz", "oz": "oz",
        "字节": "b", "byte": "b", "b": "b", "kb": "kb", "mb": "mb", "gb": "gb", "tb": "tb",
        "摄氏度": "c", "摄氏": "c", "°c": "c", "c": "c",
        "华氏度": "f", "华氏": "f", "°f": "f", "f": "f", "开尔文": "k", "k": "k",
    }
    _groups = {
        "length": {"m": 1, "km": 1000, "cm": .01, "mm": .001, "in": .0254, "ft": .3048, "mi": 1609.344},
        "mass": {"g": 1, "kg": 1000, "lb": 453.59237, "oz": 28.349523125},
        "data": {"b": 1, "kb": 1024, "mb": 1024 ** 2, "gb": 1024 ** 3, "tb": 1024 ** 4},
    }

    def run(self, context: SkillContext) -> SkillResult:
        match = re.search(r"(-?\d+(?:\.\d+)?)\s*([a-zA-Z°]+|[\u4e00-\u9fff]+?)\s*(?:换算|转换|等于|是|to|成)\s*(?:为|多少|成)?\s*([a-zA-Z°]+|[\u4e00-\u9fff]+)", context.user_input, re.I)
        if not match:
            return self._failure("请使用“10 公里换算成英里”这样的格式。")
        value = float(match.group(1))
        source = self._aliases.get(match.group(2).lower())
        target = self._aliases.get(match.group(3).lower())
        if not source or not target:
            return self._failure("暂不支持其中一个单位。支持常见长度、重量、温度和数据容量单位。")
        try:
            result = self._convert(value, source, target)
        except ValueError:
            return self._failure("这两个单位不属于同一类型，不能直接换算。")
        rendered = f"{result:.10g}"
        return SkillResult(skill_name=self.name, title="单位换算结果",
                           content=f"{value:g} {match.group(2)} = {rendered} {match.group(3)}",
                           data={"value": value, "from": source, "to": target, "result": result})

    def _convert(self, value: float, source: str, target: str) -> float:
        if source in {"c", "f", "k"} or target in {"c", "f", "k"}:
            if source not in {"c", "f", "k"} or target not in {"c", "f", "k"}:
                raise ValueError("incompatible_units")
            celsius = value if source == "c" else (value - 32) * 5 / 9 if source == "f" else value - 273.15
            return celsius if target == "c" else celsius * 9 / 5 + 32 if target == "f" else celsius + 273.15
        group = next((items for items in self._groups.values() if source in items and target in items), None)
        if group is None:
            raise ValueError("incompatible_units")
        return value * group[source] / group[target]

    def _failure(self, content: str) -> SkillResult:
        return SkillResult(skill_name=self.name, title=self.display_name, content=content, success=False)
