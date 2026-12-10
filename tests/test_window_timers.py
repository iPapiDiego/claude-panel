"""Los temporizadores de la ventana: ni un tic en reposo, y el CLI se para a los 5 minutos sin uso."""

from test_memory_window import make_window  # noqa: F401 - the fixture


def test_the_clock_only_ticks_while_an_answer_is_in_progress(make_window):  # noqa: F811 - the fixture of the other module
    win = make_window()
    assert not win._clock.isActive()  # idle: there is no elapsed time to show
    win.set_busy(True)
    assert win._clock.isActive() and win._clock.interval() == 1000
    win.set_busy(False)
    assert not win._clock.isActive()


def test_the_plan_limits_are_only_polled_with_the_subscription(make_window):  # noqa: F811 - the fixture of the other module
    win = make_window()
    assert win._limits_timer.isActive() and win._limits_timer.interval() == 60_000  # Claude by subscription
    win._switch_provider("deepseek")
    assert not win._limits_timer.isActive()  # nothing of claude.ai applies: no cache to read
    win._switch_provider("claude")
    assert win._limits_timer.isActive()


def test_five_minutes_without_use_stop_the_cli(make_window):  # noqa: F811 - the fixture of the other module
    win = make_window()
    bridge = win._ensure_bridge()
    win._on_idle()
    assert bridge.suspended is True and win._status_text == "en reposo"


def test_the_idle_timer_waits_for_the_answer_in_progress(make_window):  # noqa: F811 - the fixture of the other module
    win = make_window()
    bridge = win._ensure_bridge()
    win.set_busy(True)
    win._idle.stop()
    win._on_idle()
    assert bridge.suspended is False and win._idle.isActive()
