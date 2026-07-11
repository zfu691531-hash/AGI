from dataclasses import dataclass
import re


@dataclass(frozen=True)
class SafetyResult:
    safe_text: str
    sensitive_fields: tuple[str, ...] = ()


class LocalSafetyGate:
    """Millisecond local-only redaction before any cloud request."""

    PATTERNS = (
        ("identity_number", re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)"), "身份证号"),
        ("verification_code", re.compile(r"(?i)(?:(?:验证码|verification\s*code|otp)\s*[:：=]?\s*)(\d{4,8})"), "验证码"),
        ("password", re.compile(r"(?i)(?:(?:密码|password|passwd|pwd)\s*[:：=]\s*)([^\s,，;；]+)"), "密码"),
        ("token", re.compile(r"(?i)(?:(?:api[_ -]?key|access[_ -]?token|token)\s*[:：=]\s*)([^\s,，;；]+)"), "Token"),
        ("cookie", re.compile(r"(?i)(?:(?:cookie)\s*[:：=]\s*)([^\n]+)"), "Cookie"),
    )

    def inspect(self, text: str) -> SafetyResult:
        safe_text = text or ""
        found: list[str] = []
        counters: dict[str, int] = {}
        for field_name, pattern, label in self.PATTERNS:
            def replace(_match, *, name=field_name, display=label):
                counters[name] = counters.get(name, 0) + 1
                if name not in found:
                    found.append(name)
                return f"[{display}_{counters[name]}]"

            safe_text = pattern.sub(replace, safe_text)
        return SafetyResult(safe_text=safe_text, sensitive_fields=tuple(found))
