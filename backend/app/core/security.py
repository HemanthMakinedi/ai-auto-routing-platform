"""Secret scrubbing and recursive payload redaction utilities."""

import re
from typing import Any, Mapping

REDACTED_VALUE = "[REDACTED]"

_SENSITIVE_KEY_FRAGMENTS = (
    "api_key",
    "apikey",
    "authorization",
    "secret",
    "password",
    "passwd",
    "credential",
    "access_token",
    "refresh_token",
    "private_key",
    "bearer",
)

_SECRET_PATTERNS = (
    re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE),
    re.compile(r"(sk-[A-Za-z0-9_\-]{10,})"),
    re.compile(
        r"\b(api_key|apikey|secret|password|passwd|access_token|credential)\s*([:=])\s*['\"]?([^\s,'\";]+)['\"]?",
        re.IGNORECASE,
    ),
)


def scrub_secrets(text: str) -> str:
    """Mask common credential tokens and inline secret assignments in free-form strings."""
    cleaned = _SECRET_PATTERNS[0].sub(r"\1[REDACTED]", text)
    cleaned = _SECRET_PATTERNS[1].sub("[REDACTED_KEY]", cleaned)
    cleaned = _SECRET_PATTERNS[2].sub(r"\1\2[REDACTED]", cleaned)
    return cleaned


def _sanitize_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return sanitize_mapping(value)
    if isinstance(value, list):
        return [_sanitize_value(item) for item in value]
    if isinstance(value, str):
        return scrub_secrets(value)
    return value


def sanitize_mapping(data: Mapping[str, Any]) -> dict[str, Any]:
    """Recursively redact sensitive keys and token patterns inside dictionaries and lists."""
    sanitized: dict[str, Any] = {}
    for key, value in data.items():
        lowered = str(key).lower()
        if any(fragment in lowered for fragment in _SENSITIVE_KEY_FRAGMENTS):
            sanitized[key] = REDACTED_VALUE
        else:
            sanitized[key] = _sanitize_value(value)
    return sanitized
