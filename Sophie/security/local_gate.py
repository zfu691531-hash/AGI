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
        ("private_key", re.compile(
            r"-----BEGIN(?: [A-Z0-9]+)? PRIVATE KEY-----.*?"
            r"-----END(?: [A-Z0-9]+)? PRIVATE KEY-----",
            re.IGNORECASE | re.DOTALL,
        ), "私钥"),
        ("password", re.compile(r"(?i)(?:(?:密码|口令|password|passwd|pwd)\s*(?:[:：=]|是)\s*)([^\s,，;；]+)"), "密码"),
        ("token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{8,}"), "Token"),
        ("token", re.compile(
            r"(?i)(?:(?:api[_ -]?key|client[_ -]?secret|access[_ -]?key|"
            r"access[_ -]?token|refresh[_ -]?token|auth[_ -]?token|token)"
            r"\s*(?:[:：=]|是)\s*)([^\s,，;；]+)"
        ), "Token"),
        ("token", re.compile(r"(?i)(?:Authorization\s*[:：=]\s*Basic\s+)[A-Za-z0-9+/=]{8,}"), "Token"),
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
