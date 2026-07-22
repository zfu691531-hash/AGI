from AGI.skills.builtin.calculator_skill import CalculatorSkill
from AGI.skills.builtin.json_formatter_skill import JsonFormatterSkill
from AGI.skills.builtin.text_stats_skill import TextStatsSkill
from AGI.skills.builtin.unit_converter_skill import UnitConverterSkill
from AGI.skills.builtin.meeting_actions_skill import MeetingActionsSkill
from AGI.skills.core.base import SkillContext


def context(text: str):
    return SkillContext(user_id="u1", session_uuid="s1", user_input=text)


def test_calculator_uses_a_restricted_arithmetic_ast():
    result = CalculatorSkill().run(context("计算：(2 + 3) * 4"))
    assert result.success is True
    assert result.data["result"] == "20"
    assert CalculatorSkill().run(context("计算：__import__('os').system('id')")).success is False
    assert CalculatorSkill().run(context("计算：2 ** 1000")).success is False


def test_text_stats_runs_locally_on_explicit_text():
    result = TextStatsSkill().run(context("统计字数：你好 Sophie\n第二行"))
    assert result.success is True
    assert result.data["chinese_characters"] == 5
    assert result.data["words"] == 1
    assert result.data["lines"] == 2


def test_json_formatter_validates_without_executing_content():
    result = JsonFormatterSkill().run(context('格式化 JSON：{"name":"Sophie","ok":true}'))
    assert result.success is True
    assert result.data["valid"] is True
    assert '"name": "Sophie"' in result.content
    assert JsonFormatterSkill().run(context("校验 JSON：{bad}")).success is False


def test_unit_converter_handles_physical_temperature_and_data_units():
    assert UnitConverterSkill().run(context("10 公里换算成英里")).data["result"] == 6.2137119223733395
    assert UnitConverterSkill().run(context("32 华氏度换算成摄氏度")).data["result"] == 0
    assert UnitConverterSkill().run(context("1 GB 换算成 MB")).data["result"] == 1024
    assert UnitConverterSkill().run(context("1 公里换算成公斤")).success is False


def test_meeting_actions_extracts_owner_and_deadline_without_external_actions():
    result = MeetingActionsSkill().run(context("会议纪要：由小王负责提交方案，截止明天；小李下周一确认预算"))
    assert result.success is True
    assert len(result.data["actions"]) == 2
    assert result.data["actions"][0]["owner"] == "小王"
    assert result.data["actions"][0]["deadline"] == "明天"
