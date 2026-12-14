"""Usage gauges: context window, 5-hour and weekly limits."""

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

FIVE_HOUR = "five_hour"
SEVEN_DAY = "seven_day"
_WEEKDAYS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]


@dataclass(frozen=True)
class Gauge:
    percent: float
    detail: str = ""


def reset_text(ts, now: datetime | None = None) -> str:
    """Unix timestamp -> «se reinicia hoy a las 18:00»."""
    if not ts:
        return ""
    try:
        when = datetime.fromtimestamp(float(ts))
    except (TypeError, ValueError, OverflowError, OSError):
        return ""
    now = now or datetime.now()
    if when.date() == now.date():
        return f"se reinicia hoy a las {when:%H:%M}"
    return f"se reinicia el {_WEEKDAYS[when.weekday()]} {when:%d} a las {when:%H:%M}"


def context_gauge(usage: dict) -> Gauge:
    """From ClaudeSDKClient.get_context_usage()."""
    used = f"{usage.get('totalTokens', 0):,} de {usage.get('maxTokens', 0):,} tokens".replace(",", ".")
    return Gauge(float(usage.get("percentage", 0)), used)


def rate_limit_gauges(
    raw: dict | None, limit_type: str | None = None, utilization: float | None = None, resets_at=None
) -> dict[str, Gauge]:
    """From a RateLimitEvent. `raw["unifiedWindows"]` carries both windows at once."""
    out: dict[str, Gauge] = {}
    windows = (raw or {}).get("unifiedWindows") or {}
    for key in (FIVE_HOUR, SEVEN_DAY):
        w = windows.get(key)
        if w and w.get("utilization") is not None:
            out[key] = Gauge(float(w["utilization"]) * 100, reset_text(w.get("resetsAt")))
    if not out and utilization is not None and limit_type in (FIVE_HOUR, SEVEN_DAY):
        out[limit_type] = Gauge(float(utilization) * 100, reset_text(resets_at))
    return out


def codex_rate_limit_gauges(payload: dict, *, read: bool = False) -> dict[str, Gauge] | None:
    """A full snapshot of the Codex bucket. None means the notification belongs to a different bucket."""
    buckets = payload.get("rateLimitsByLimitId") if read else None
    snapshot = payload.get("rateLimits")
    if isinstance(buckets, dict):
        if "codex" in buckets:
            snapshot = buckets["codex"]
        elif not isinstance(snapshot, dict) or snapshot.get("limitId") != "codex":
            return {}
    if not isinstance(snapshot, dict):
        return {}
    if snapshot.get("limitId") not in (None, "codex"):
        return {} if read else None
    keys = {300: FIVE_HOUR, 10080: SEVEN_DAY}
    gauges = {}
    for name in ("primary", "secondary"):
        window = snapshot.get(name)
        if not isinstance(window, dict):
            continue
        duration, percent = window.get("windowDurationMins"), window.get("usedPercent")
        valid_duration = isinstance(duration, int) and duration in keys
        valid_percent = isinstance(percent, int) and not isinstance(percent, bool) and 0 <= percent <= 100
        if valid_duration and valid_percent:
            gauges[keys[duration]] = Gauge(percent, reset_text(window.get("resetsAt")))
    return gauges


def read_cache(path: Path, newer_than: float = 0.0) -> dict[str, Gauge]:
    """Read the statusline cache file; {} if missing, old or broken."""
    try:
        if path.stat().st_mtime <= newer_than:
            return {}
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    out = {}
    for key in (FIVE_HOUR, SEVEN_DAY):
        w = (data or {}).get(key) or {}
        if w.get("used_percentage") is not None:
            out[key] = Gauge(float(w["used_percentage"]), reset_text(w.get("resets_at")))
    return out


@dataclass(frozen=True)
class Tokens:
    """The tokens a chat has used (sum of the `usage` of each answer). Only counts: never money."""

    input: int = 0
    output: int = 0
    cache_read: int = 0
    cache_creation: int = 0

    @classmethod
    def from_usage(cls, usage: dict | None) -> "Tokens":
        """From the `usage` of a ResultMessage or of a message of the API; what is missing or not a number is 0."""

        def count(key: str) -> int:
            value = (usage or {}).get(key)
            return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else 0

        return cls(
            count("input_tokens"),
            count("output_tokens"),
            count("cache_read_input_tokens"),
            count("cache_creation_input_tokens"),
        )

    def __add__(self, other: "Tokens") -> "Tokens":
        return Tokens(
            self.input + other.input,
            self.output + other.output,
            self.cache_read + other.cache_read,
            self.cache_creation + other.cache_creation,
        )

    @property
    def sent(self) -> int:
        """Everything that went in: the new tokens and the ones read or written in the cache."""
        return self.input + self.cache_read + self.cache_creation

    def __bool__(self) -> bool:
        return bool(self.sent or self.output)


def short_count(number: int) -> str:
    """12345 -> «12,3 k»; 1_250_000 -> «1,25 M»; under a thousand, as it is."""
    if number < 1000:
        return str(number)
    if number < 1_000_000:
        return f"{number / 1000:.1f}".replace(".", ",") + " k"
    return f"{number / 1_000_000:.2f}".replace(".", ",") + " M"


def tokens_text(tokens: Tokens) -> str:
    """«Tokens 12,3 k ↑ · 1,4 k ↓» (↑ what was sent, ↓ what came back)."""
    return f"Tokens {short_count(tokens.sent)} ↑ · {short_count(tokens.output)} ↓"


def tokens_detail(tokens: Tokens) -> str:
    """The tooltip: the same numbers in full and where the sent ones come from."""

    def full(number: int) -> str:
        return f"{number:,}".replace(",", ".")

    return (
        f"Enviados: {full(tokens.sent)} (nuevos {full(tokens.input)}, de la caché {full(tokens.cache_read)}, "
        f"a la caché {full(tokens.cache_creation)})\nRecibidos: {full(tokens.output)}\nDe este chat."
    )


def calculated_context(prompt_tokens: int, window: int | None) -> Gauge | None:
    """The context of a chat from what the last request sent and the window the CLI compacts at; None if unknown.

    The CLI cannot be asked for it with a provider other than Claude without it sending many extra requests
    (`get_context_usage` counts tokens one call at a time), so it is worked out from the last request itself.
    """
    if not window or prompt_tokens <= 0:
        return None
    used = f"{prompt_tokens:,} de {window:,} tokens".replace(",", ".")
    return Gauge(min(100.0, prompt_tokens * 100 / window), used)
