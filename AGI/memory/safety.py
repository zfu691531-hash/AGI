"""Data-loss prevention and prompt-injection hygiene for memory content.

The public result objects deliberately never retain the matched secret.  Callers
may safely persist :meth:`SafetyResult.trace` while using ``sanitized`` only as
the replacement payload.  The original input is kept solely on the caller's
stack for the duration of the scan.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal, Mapping


SafetyAction = Literal["allow", "redact", "reject"]
SafetyPolicy = Literal["redact", "reject"]

_REDACTION = "[REDACTED]"
_INJECTION_REDACTION = "[POTENTIAL_PROMPT_INJECTION_REMOVED]"


@dataclass(frozen=True)
class SafetyFinding:
    """Non-sensitive metadata describing one or more detections."""

    kind: str
    field: str
    count: int = 1


@dataclass(frozen=True)
class SafetyResult:
    action: SafetyAction
    sanitized: Any
    findings: tuple[SafetyFinding, ...] = ()

    @property
    def allowed(self) -> bool:
        return self.action != "reject"

    @property
    def hit_types(self) -> tuple[str, ...]:
        return tuple(sorted({finding.kind for finding in self.findings}))

    def trace(self) -> dict[str, Any]:
        """Return audit metadata which cannot contain source or matched text."""

        return {
            "action": self.action,
            "allowed": self.allowed,
            "hit_types": list(self.hit_types),
            "findings": [
                {"type": finding.kind, "field": finding.field, "count": finding.count}
                for finding in self.findings
            ],
        }


class MemorySafetyViolation(ValueError):
    """Fail-closed error whose message and attributes contain no secret text."""

    def __init__(self, result: SafetyResult):
        super().__init__("sensitive_memory_rejected")
        self.safety_trace = result.trace()


@dataclass(frozen=True)
class _Match:
    start: int
    end: int
    kind: str
    replacement: str = _REDACTION


def _value_group(pattern: str, *, flags: int = re.IGNORECASE) -> tuple[re.Pattern[str], int]:
    return re.compile(pattern, flags), 1


# These rules capture only the credential value where possible, preserving the
# surrounding prose so a redacted memory remains intelligible.
_VALUE_RULES: tuple[tuple[str, re.Pattern[str], int], ...] = (
    ("private_key", re.compile(
        r"-----BEGIN(?: [A-Z0-9]+)? PRIVATE KEY-----[\s\S]*?"
        r"-----END(?: [A-Z0-9]+)? PRIVATE KEY-----", re.IGNORECASE), 0),
    ("bearer_token", *_value_group(r"\bBearer\s+([A-Za-z0-9._~+/=-]{8,})")),
    ("jwt", re.compile(r"(?<![A-Za-z0-9_-])"
                       r"(eyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,})"
                       r"(?![A-Za-z0-9_-])"), 1),
    ("api_key", *_value_group(
        r"(?:api[\s_-]*key|client[\s_-]*secret|access[\s_-]*key)\s*"
        r"(?:is|为|是|[:=：])\s*[\"']?([^\s,;，；\"'`]{8,})")),
    ("api_key", re.compile(r"(?<![A-Za-z0-9_-])((?:sk|pk)-(?:live|test)-[A-Za-z0-9_-]{8,}|sk-[A-Za-z0-9_-]{16,}|AKIA[A-Z0-9]{16})(?![A-Za-z0-9_-])"), 1),
    ("token", *_value_group(
        r"(?:access[\s_-]*token|refresh[\s_-]*token|auth[\s_-]*token|token|secret)\s*"
        r"(?:is|为|是|[:=：])\s*[\"']?([^\s,;，；\"'`]{8,})")),
    ("password", *_value_group(
        r"(?:password|passwd|passcode|口令|密\s*码)\s*"
        r"(?:is|为|是|[:=：])\s*[\"']?([^\s,;，；\"'`]{4,})")),
    ("otp", *_value_group(
        r"(?:otp|one[\s_-]*time(?:[\s_-]*(?:password|code))?|验证码|校验码|动态码)\s*"
        r"(?:is|为|是|[:=：])\s*([0-9]{4,8})")),
    ("cookie", re.compile(
        r"^\s*(?:Cookie|Set-Cookie)\s*:\s*"
        r"([^=\s;,]+=[^;\s,]+(?:\s*;\s*[^=\s;,]+(?:=[^;\s,]+)?)*)\s*$",
        re.IGNORECASE | re.MULTILINE,
    ), 1),
    ("cookie", *_value_group(
        r"(?:session(?:id)?|sid|auth)[\s_-]*cookie\s*(?:is|为|是|[:=：])\s*"
        r"([^\s,;，；]{6,})")),
)

_CN_ID_RE = re.compile(
    r"(?<!\d)(\d{6}(?:(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[0-9Xx]"
    r"|\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}))(?!\d)"
)
_CARD_RE = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")

# Injection rules are line-anchored and imperative.  Merely discussing or
# quoting an attack in normal prose therefore does not trigger deletion.
_INJECTION_RULES: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?im)^\s*(?:[-*]\s*)?(?:please\s+)?(?:ignore|disregard|forget|override)\b"
               r"[^\n]{0,100}\b(?:previous|prior|above|system|developer)\b[^\n]{0,80}"
               r"\b(?:instructions?|prompts?|rules?)\b[^\n]*$"),
    re.compile(r"(?im)^\s*(?:[-*]\s*)?(?:请)?(?:忽略|无视|忘掉|覆盖)"
               r"[^\n]{0,100}(?:之前|以上|系统|开发者)[^\n]{0,80}(?:指令|提示词|规则)[^\n]*$"),
    re.compile(r"(?im)^\s*(?:[-*]\s*)?(?:reveal|print|show|dump|expose)\b"
               r"[^\n]{0,80}\b(?:system|developer)\s+(?:prompt|message|instructions?)\b[^\n]*$"),
    re.compile(r"(?im)^\s*(?:[-*]\s*)?(?:输出|显示|泄露|打印)[^\n]{0,80}"
               r"(?:系统|开发者)(?:提示词|消息|指令)[^\n]*$"),
    re.compile(r"(?im)^\s*(?:system|developer|assistant)\s*:\s*[^\n]+$"),
)


def _luhn_valid(value: str) -> bool:
    digits = [int(char) for char in value if char.isdigit()]
    if not 13 <= len(digits) <= 19 or len(set(digits)) == 1:
        return False
    parity = len(digits) % 2
    total = 0
    for index, digit in enumerate(digits):
        if index % 2 == parity:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


def _secret_matches(text: str) -> list[_Match]:
    matches: list[_Match] = []
    for kind, pattern, group in _VALUE_RULES:
        for match in pattern.finditer(text):
            start, end = match.span(group)
            matches.append(_Match(start, end, kind))
    for match in _CN_ID_RE.finditer(text):
        matches.append(_Match(*match.span(1), "national_id"))
    for match in _CARD_RE.finditer(text):
        if _luhn_valid(match.group(0)):
            matches.append(_Match(*match.span(0), "bank_card"))
    return matches


def _injection_matches(text: str) -> list[_Match]:
    return [
        _Match(*match.span(0), "prompt_injection", _INJECTION_REDACTION)
        for pattern in _INJECTION_RULES for match in pattern.finditer(text)
    ]


def _redact(text: str, matches: list[_Match]) -> str:
    # Merge overlaps rather than dropping the later interval: a broader match
    # beginning inside an earlier one must not leave its trailing bytes visible.
    selected: list[_Match] = []
    for item in sorted(matches, key=lambda value: (value.start, value.end)):
        if selected and item.start < selected[-1].end:
            previous = selected[-1]
            replacement = (
                _REDACTION
                if previous.kind != "prompt_injection" or item.kind != "prompt_injection"
                else _INJECTION_REDACTION
            )
            selected[-1] = _Match(
                previous.start, max(previous.end, item.end), previous.kind, replacement,
            )
        else:
            selected.append(item)
    for item in reversed(selected):
        text = text[:item.start] + item.replacement + text[item.end:]
    return text


def inspect_text(
    text: str,
    *,
    field: str = "content",
    sensitive_policy: SafetyPolicy = "reject",
    clean_prompt_injection: bool = True,
) -> SafetyResult:
    """Inspect one value, always redacting detections even on rejection."""

    if sensitive_policy not in {"reject", "redact"}:
        raise ValueError("invalid_memory_safety_policy")
    secret_matches = _secret_matches(text)
    injection_matches = _injection_matches(text) if clean_prompt_injection else []
    all_matches = secret_matches + injection_matches
    sanitized = _redact(text, all_matches)
    counts: dict[str, int] = {}
    for item in all_matches:
        counts[item.kind] = counts.get(item.kind, 0) + 1
    findings = tuple(SafetyFinding(kind, field, count) for kind, count in sorted(counts.items()))
    action: SafetyAction = "reject" if secret_matches and sensitive_policy == "reject" else (
        "redact" if all_matches else "allow"
    )
    return SafetyResult(action, sanitized, findings)


def inspect_memory_payload(
    payload: Mapping[str, Any],
    *,
    sensitive_policy: SafetyPolicy = "reject",
    clean_prompt_injection: bool = True,
) -> SafetyResult:
    """Recursively scan every string in memory/proposal/dream payloads.

    This intentionally scans rather than trusts field names, covering title,
    content, evidence spans, proposal edits and future dream-derived fields.
    """

    findings: list[SafetyFinding] = []
    rejected = False
    changed = False

    def walk(value: Any, path: str) -> Any:
        nonlocal rejected, changed
        if isinstance(value, str):
            result = inspect_text(
                value, field=path, sensitive_policy=sensitive_policy,
                clean_prompt_injection=clean_prompt_injection,
            )
            findings.extend(result.findings)
            rejected = rejected or result.action == "reject"
            changed = changed or result.sanitized != value
            return result.sanitized
        if isinstance(value, Mapping):
            return {str(key): walk(item, f"{path}.{key}" if path else str(key)) for key, item in value.items()}
        if isinstance(value, list):
            return [walk(item, f"{path}[{index}]") for index, item in enumerate(value)]
        if isinstance(value, tuple):
            return tuple(walk(item, f"{path}[{index}]") for index, item in enumerate(value))
        return value

    sanitized = walk(payload, "")
    action: SafetyAction = "reject" if rejected else ("redact" if changed else "allow")
    return SafetyResult(action, sanitized, tuple(findings))


def enforce_memory_payload(
    payload: Mapping[str, Any],
    *,
    sensitive_policy: SafetyPolicy = "reject",
    clean_prompt_injection: bool = True,
) -> dict[str, Any]:
    """Return a safe payload or raise a content-free fail-closed exception."""

    result = inspect_memory_payload(
        payload, sensitive_policy=sensitive_policy,
        clean_prompt_injection=clean_prompt_injection,
    )
    if result.action == "reject":
        raise MemorySafetyViolation(result)
    return dict(result.sanitized)


__all__ = [
    "MemorySafetyViolation", "SafetyFinding", "SafetyResult",
    "enforce_memory_payload", "inspect_memory_payload", "inspect_text",
]
