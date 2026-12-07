import json
import os
from datetime import datetime

from claude_panel.core.usage import (
    FIVE_HOUR,
    SEVEN_DAY,
    Gauge,
    context_gauge,
    rate_limit_gauges,
    read_cache,
    reset_text,
)


def ts(*args):
    return datetime(*args).timestamp()


def test_reset_text_today_and_other_day():
    now = datetime(2026, 12, 7, 10, 0)  # Monday
    assert reset_text(ts(2026, 12, 7, 18, 30), now) == "se reinicia hoy a las 18:30"
    assert reset_text(ts(2026, 12, 11, 4, 0), now) == "se reinicia el vie 11 a las 04:00"


def test_reset_text_bad_input():
    assert reset_text(None) == ""
    assert reset_text("nope") == ""


def test_context_gauge_formats_tokens():
    g = context_gauge({"percentage": 2.5, "totalTokens": 22108, "maxTokens": 1000000})
    assert g == Gauge(2.5, "22.108 de 1.000.000 tokens")


def test_rate_limits_from_unified_windows():
    raw = {"unifiedWindows": {"five_hour": {"utilization": 0.46, "resetsAt": None}, "seven_day": {"utilization": 0.21}}}
    out = rate_limit_gauges(raw)
    assert round(out[FIVE_HOUR].percent) == 46
    assert round(out[SEVEN_DAY].percent) == 21


def test_rate_limits_fallback_to_single_window():
    out = rate_limit_gauges({}, "seven_day", 0.5, None)
    assert out == {SEVEN_DAY: Gauge(50.0, "")}
    assert rate_limit_gauges({}, "unknown", 0.5) == {}


def test_read_cache(tmp_path):
    f = tmp_path / "uso.json"
    f.write_text(json.dumps({"five_hour": {"used_percentage": 30}, "seven_day": {}}))
    assert read_cache(f) == {FIVE_HOUR: Gauge(30.0, "")}
    os.utime(f, (100, 100))
    assert read_cache(f, newer_than=200) == {}  # older than the last live event


def test_read_cache_missing_or_broken(tmp_path):
    assert read_cache(tmp_path / "none.json") == {}
    bad = tmp_path / "bad.json"
    bad.write_text("{")
    assert read_cache(bad) == {}
