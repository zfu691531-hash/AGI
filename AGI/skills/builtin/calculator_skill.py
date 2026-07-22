import ast
import operator
import re

from AGI.skills.core.base import BaseSkill, SkillContext, SkillResult


class CalculatorSkill(BaseSkill):
    name = "calculator"
    display_name = "安全计算器"
    description = "计算基础算术表达式，不使用 eval，也不执行任何代码。"
    risk_level = "low"
    enabled = True
    requires_online = False
    trigger_keywords = ("计算", "算一下", "等于多少", "calculator")

    _binary = {
        ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
        ast.Mod: operator.mod, ast.Pow: operator.pow,
    }
    _unary = {ast.UAdd: operator.pos, ast.USub: operator.neg}

    def run(self, context: SkillContext) -> SkillResult:
        expression = self._extract(context.user_input)
        try:
            value = self._evaluate(ast.parse(expression, mode="eval").body, depth=0)
            if isinstance(value, float):
                rendered = f"{value:.12g}"
            else:
                rendered = str(value)
            return SkillResult(
                skill_name=self.name,
                title="计算结果",
                content=f"{expression} = {rendered}",
                data={"expression": expression, "result": rendered},
            )
        except (SyntaxError, TypeError, ValueError, ZeroDivisionError, OverflowError):
            return SkillResult(
                skill_name=self.name,
                title="安全计算器",
                content="没有识别到可安全计算的基础算术表达式。支持 +、-、*、/、//、%、** 和括号。",
                success=False,
            )

    @staticmethod
    def _extract(text: str) -> str:
        cleaned = re.sub(r"^(?:请)?(?:帮我)?(?:计算|算一下)[:：]?\s*", "", (text or "").strip(), flags=re.I)
        cleaned = re.sub(r"(?:等于多少|是多少)[？?]?\s*$", "", cleaned).strip()
        if len(cleaned) > 120:
            raise ValueError("expression_too_long")
        return cleaned

    @classmethod
    def _evaluate(cls, node: ast.AST, depth: int):
        if depth > 12:
            raise ValueError("expression_too_deep")
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            if abs(node.value) > 10 ** 100:
                raise ValueError("number_too_large")
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in cls._binary:
            left = cls._evaluate(node.left, depth + 1)
            right = cls._evaluate(node.right, depth + 1)
            if isinstance(node.op, ast.Pow) and abs(right) > 12:
                raise ValueError("exponent_too_large")
            value = cls._binary[type(node.op)](left, right)
            if abs(value) > 10 ** 100:
                raise ValueError("result_too_large")
            return value
        if isinstance(node, ast.UnaryOp) and type(node.op) in cls._unary:
            return cls._unary[type(node.op)](cls._evaluate(node.operand, depth + 1))
        raise ValueError("unsupported_expression")
