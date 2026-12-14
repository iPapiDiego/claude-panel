"""The harness of the tests itself (conftest.py): it must not depend on how fast the machine is."""

import re
import time

from PySide6.QtCore import QCoreApplication, QTimer

import conftest
from claude_panel import config


def count_passes(monkeypatch, seconds_each: float = 0.0) -> list[int]:
    real, passes = QCoreApplication.processEvents, [0]

    def counted(*args):
        passes[0] += 1
        time.sleep(seconds_each)
        real(*args)

    monkeypatch.setattr(QCoreApplication, "processEvents", counted)
    return passes


def test_settle_runs_several_passes_even_when_one_takes_longer_than_the_wait(qapp, monkeypatch):
    passes = count_passes(monkeypatch, seconds_each=0.06)
    conftest.settle(0.05)
    assert passes[0] == conftest.MIN_PASSES


def test_wait_for_gives_a_chain_of_events_its_passes_with_the_time_already_gone(qapp):
    seen = []
    QTimer.singleShot(0, lambda: QTimer.singleShot(0, lambda: QTimer.singleShot(0, lambda: seen.append(True))))
    assert conftest.wait_for(lambda: bool(seen), 0)


def test_wait_for_does_not_pump_when_it_already_holds(qapp, monkeypatch):
    passes = count_passes(monkeypatch)
    assert conftest.wait_for(lambda: True)
    assert passes[0] == 0


def test_the_slow_machine_makes_a_short_timer_run_out_within_one_pass(qapp, monkeypatch):
    monkeypatch.setattr(QCoreApplication, "processEvents", QCoreApplication.processEvents)  # put back afterwards
    conftest.slow_machine()
    fired = []
    QTimer.singleShot(20, lambda: fired.append(True))
    qapp.processEvents()  # the way the tests call it: through the application
    assert fired


# ------------------------------------------------------------ CI
def test_ci_runs_in_parallel_and_cancels_the_run_before():
    text = (config.ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert re.search(r"^concurrency:\n  group: .*github\.ref.*\n  cancel-in-progress: true$", text, re.MULTILINE)
    assert 'pytest -m "" -v -n auto' in text and "pytest-xdist" in text


def test_the_local_ci_run_is_parallel_and_repeats_the_ui_tests_on_a_slow_machine():
    text = (config.ROOT / "scripts" / "ci-local.sh").read_text(encoding="utf-8")
    assert "pytest-xdist" in text and "-n auto" in text
    assert "CLAUDE_PANEL_SLOW_TESTS=1" in text and "-m ui" in text
