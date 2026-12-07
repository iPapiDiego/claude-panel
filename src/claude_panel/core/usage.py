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
