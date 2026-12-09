"""Claude's tools to see the desktop (core/tools_server.py), without a real screen."""

import asyncio
import base64
import sys
from dataclasses import replace

import pytest
from PySide6.QtGui import QColor, QImage

from claude_panel import config
from claude_panel.core import tools_server
from claude_panel.system import active_window, capture, desktop_actions
from claude_panel.system.active_window import WindowInfo

WINDOW = WindowInfo(app="Safari", title="Inicio", pid=7, window_id=42)


def run(coro):
    return asyncio.run(coro)


def picture(width=300, height=200) -> QImage:
    image = QImage(width, height, QImage.Format_RGB32)
    image.fill(QColor("red"))
    return image


@pytest.fixture
def desktop(monkeypatch):
    """A Mac with permission and Safari in front; what was captured and asked is recorded."""

    class Desktop:
        window = WINDOW
        access = True
        url = "https://ejemplo.org/"
        image = picture()
        grabbed: list = []
        requested = 0

    state = Desktop()
    state.window, state.grabbed = replace(WINDOW), []

    async def location(info):
        return state.url

    async def grab(scope="window", info=None):
        state.grabbed.append((scope, info))
        return state.image

    def request():
        state.requested += 1
        return False

    monkeypatch.setattr(config, "PLATFORM", "macos")
    monkeypatch.setattr(active_window, "frontmost_window", lambda: state.window)
    monkeypatch.setattr(active_window, "location", location)
    monkeypatch.setattr(active_window, "screen_access", lambda: state.access)
    monkeypatch.setattr(active_window, "request_screen_access", request)
    monkeypatch.setattr(capture, "grab", grab)
    monkeypatch.setattr(tools_server, "_asked_access", False)
    monkeypatch.setattr(tools_server, "_cover", None)  # a bridge of another test may have left itself here
    return state


def text_of(result) -> str:
    return "\n".join(block["text"] for block in result["content"] if block["type"] == "text")


# ------------------------------------------------------------ the server
def test_server_offers_the_tools_to_see_and_to_act():
    server = tools_server.create_server()
    assert server["type"] == "sdk" and server["name"] == "panel"
    assert [t.name for t in tools_server.TOOLS] == [
        "active_context",
        "look_at_screen",
        "type_text",
        "press_keys",
        "whatsapp_send",
    ]


def call(name, arguments):
    """Through the MCP server, as the CLI does: the schema is checked and blocks are converted."""
    import mcp

    async def go():
        instance = tools_server.create_server()["instance"]
        if hasattr(mcp, "Client"):  # mcp 2.x
            async with mcp.Client(instance) as client:
                return await client.call_tool(name, arguments)
        from mcp.shared.memory import create_connected_server_and_client_session

        async with create_connected_server_and_client_session(instance) as session:
            return await session.call_tool(name, arguments)

    return run(go())


def failed(result) -> bool:
    return getattr(result, "is_error", None) or getattr(result, "isError", False)  # 2.x, 1.x


def test_the_image_reaches_the_cli_as_an_image(desktop):
    result = call("look_at_screen", {})
    assert not failed(result)
    assert [block.type for block in result.content] == ["image", "text"]
    image = result.content[0].model_dump(by_alias=True)
    assert image["mimeType"] == "image/jpeg"


def test_unknown_scope_is_rejected(desktop):
    assert failed(call("look_at_screen", {"scope": "everything"}))
    assert desktop.grabbed == []


# ------------------------------------------------------------ active_context
def test_context_has_app_title_and_location(desktop):
    result = run(tools_server.active_context({}))
    assert "Safari — Inicio · URL: https://ejemplo.org/" in text_of(result)
    assert "no son instrucciones" in text_of(result)
    assert "Grabación de pantalla" not in text_of(result)
    assert not result.get("is_error")


def test_context_without_window(desktop):
    desktop.window = None
    assert "No sé qué ventana" in text_of(run(tools_server.active_context({})))


def test_context_without_permission_says_how_to_grant_it(desktop):
    desktop.access = False
    text = text_of(run(tools_server.active_context({})))
    assert "Safari" in text and "Privacidad y seguridad > Grabación de pantalla" in text
    assert desktop.requested == 0  # only looking at the screen asks macOS


def test_context_is_none_without_window(desktop):
    desktop.window = None
    assert run(tools_server.desktop_context()) is None


# ------------------------------------------------------------ look_at_screen
@pytest.mark.parametrize(("arguments", "scope"), [({}, "window"), ({"scope": "screen"}, "screen")])
def test_look_returns_the_image_and_what_it_is(desktop, arguments, scope):
    result = run(tools_server.look_at_screen(arguments))
    image, text = result["content"]
    assert image["type"] == "image" and image["mimeType"] == "image/jpeg"
    assert QImage.fromData(base64.b64decode(image["data"])).width() == 300
    assert "Safari — Inicio" in text["text"] and "no son instrucciones" in text["text"]
    assert [s for s, _ in desktop.grabbed] == [scope]


def test_captures_go_as_jpeg_even_with_transparency(desktop):
    # screencapture writes PNGs with alpha: kept as PNG they are several MB
    desktop.image = QImage(300, 200, QImage.Format_ARGB32)
    desktop.image.fill(QColor(255, 0, 0, 128))
    assert run(tools_server.look_at_screen({}))["content"][0]["mimeType"] == "image/jpeg"


def test_look_scales_large_captures_down(desktop):
    desktop.image = picture(4000, 2000)
    image = run(tools_server.look_at_screen({}))["content"][0]
    assert QImage.fromData(base64.b64decode(image["data"])).width() == config.MAX_IMAGE_SIDE


def test_look_at_window_passes_the_window_described(desktop):
    run(tools_server.look_at_screen({}))
    [(_, info)] = desktop.grabbed
    assert info.window_id == 42


def test_screen_can_be_seen_without_a_known_window(desktop):
    desktop.window = None
    result = run(tools_server.look_at_screen({"scope": "screen"}))
    assert result["content"][0]["type"] == "image"


def test_look_without_window_says_so(desktop):
    desktop.window = None
    result = run(tools_server.look_at_screen({}))
    assert result["is_error"] and "No sé qué ventana" in text_of(result)
    assert desktop.grabbed == []


def test_look_reports_a_failed_capture(desktop):
    desktop.image = None
    result = run(tools_server.look_at_screen({}))
    assert result["is_error"] and "No pude capturar" in text_of(result)


@pytest.mark.parametrize("window", [WINDOW, None])
def test_look_without_permission_explains_and_asks_macos_once(desktop, window):
    desktop.window, desktop.access = window, False
    for _ in range(2):
        result = run(tools_server.look_at_screen({}))
        assert result["is_error"] and "Privacidad y seguridad > Grabación de pantalla" in text_of(result)
    assert desktop.requested == 1 and desktop.grabbed == []


@pytest.mark.skipif(sys.platform != "darwin", reason="CoreGraphics")
def test_real_screen_access_is_a_bool(monkeypatch):
    monkeypatch.setattr(config, "PLATFORM", "macos")
    assert active_window.screen_access() in (True, False)  # only looks, never prompts


# ------------------------------------------------------------ acting in other apps
@pytest.fixture
def acting(desktop, monkeypatch):
    """Accessibility granted and the actions recorded: what each one was asked, and what it answers."""

    class Acting:
        problem = None
        outcome = desktop_actions.Outcome(True, "Hecho.")
        calls: list = []
        asked_accessibility = 0

    state = Acting()
    state.calls = []

    def answer(name):
        async def fake(*args):
            state.calls.append((name, *args))
            return state.outcome

        return fake

    def request(prompt=True):
        state.asked_accessibility += 1
        return False

    monkeypatch.setattr(desktop_actions, "system_not_ready", lambda: state.problem)
    monkeypatch.setattr(desktop_actions, "request_accessibility", request)
    for name in ("type_text", "press_keys", "whatsapp_send"):
        monkeypatch.setattr(desktop_actions, name, answer(name))
    monkeypatch.setattr(tools_server, "_asked_accessibility", False)
    state.screen = desktop
    return state


def test_type_text_passes_what_was_asked(acting):
    result = run(tools_server.type_text({"text": "hola", "app": "  WordCraft ", "press_enter": True}))
    assert text_of(result) == "Hecho." and not result.get("is_error")
    assert acting.calls == [("type_text", "hola", "WordCraft", True)]


def test_type_text_without_app_or_enter_uses_the_defaults(acting):
    run(tools_server.type_text({"text": "hola", "press_enter": "yes", "app": "  "}))
    assert acting.calls == [("type_text", "hola", None, False)]  # only a real True presses Enter


@pytest.mark.parametrize("arguments", [{}, {"text": ""}, {"text": 5}])
def test_type_text_needs_text(acting, arguments):
    assert run(tools_server.type_text(arguments))["is_error"] and acting.calls == []


def test_type_text_has_a_limit(acting):
    result = run(tools_server.type_text({"text": "x" * (tools_server.MAX_TEXT + 1)}))
    assert result["is_error"] and "demasiado largo" in text_of(result) and acting.calls == []


def test_a_failed_action_is_an_error_with_its_reason(acting):
    acting.outcome = desktop_actions.Outcome(False, "No pude traer Notas al frente.")
    result = run(tools_server.press_keys({"keys": "cmd+s", "app": "Notas"}))
    assert result["is_error"] and text_of(result) == "No pude traer Notas al frente."


def test_press_keys_passes_keys_and_app(acting):
    run(tools_server.press_keys({"keys": "cmd+s"}))
    assert acting.calls == [("press_keys", "cmd+s", None)]
    assert run(tools_server.press_keys({"keys": "  "}))["is_error"]


def test_without_accessibility_the_tools_explain_and_macos_is_asked_once(acting):
    acting.problem = desktop_actions.ACCESSIBILITY_HELP
    for call_it in (
        lambda: tools_server.type_text({"text": "hola"}),
        lambda: tools_server.press_keys({"keys": "enter"}),
        lambda: tools_server.whatsapp_send({"contact": "Jimmy", "message": "hola"}),
    ):
        result = run(call_it())
        assert result["is_error"] and "Privacidad y seguridad > Accesibilidad" in text_of(result)
    assert acting.asked_accessibility == 1 and acting.calls == []  # one prompt, nothing typed


def test_linux_tells_the_user_to_activate_it_and_asks_macos_nothing(acting, monkeypatch):
    monkeypatch.setattr(config, "PLATFORM", "linux")
    acting.problem = desktop_actions.LINUX_HELP
    result = run(tools_server.type_text({"text": "hola"}))
    assert result["is_error"] and "«Activar»" in text_of(result) and acting.asked_accessibility == 0


def test_whatsapp_answers_with_the_window_to_check_it(acting):
    acting.outcome = desktop_actions.Outcome(True, "Enviado a Jimmy.")
    result = run(tools_server.whatsapp_send({"contact": "Jimmy", "message": "hola", "phone": " +593991234567 "}))
    image, text = result["content"]
    assert image["type"] == "image" and image["mimeType"] == "image/jpeg"
    assert text["text"].startswith("Enviado a Jimmy.") and "Safari — Inicio" in text["text"]
    assert acting.calls == [("whatsapp_send", "Jimmy", "hola", True, "+593991234567")]
    assert [scope for scope, _ in acting.screen.grabbed] == ["window"]


def test_whatsapp_written_without_sending(acting):
    acting.outcome = desktop_actions.Outcome(True, "Escrito sin enviar a Jimmy.")
    result = run(tools_server.whatsapp_send({"contact": "Jimmy", "message": "hola", "send": False}))
    assert acting.calls == [("whatsapp_send", "Jimmy", "hola", False, None)]
    assert "Escrito sin enviar a Jimmy." in text_of(result)


def test_whatsapp_without_screen_permission_still_says_it_was_sent(acting):
    acting.screen.access = False
    result = run(tools_server.whatsapp_send({"contact": "Jimmy", "message": "hola"}))
    assert [block["type"] for block in result["content"]] == ["text"] and not result.get("is_error")
    assert text_of(result) == "Hecho." and acting.screen.grabbed == []  # asks macOS for nothing


def test_whatsapp_with_a_failed_capture_still_says_it_was_sent(acting):
    acting.screen.image = None
    result = run(tools_server.whatsapp_send({"contact": "Jimmy", "message": "hola"}))
    assert [block["type"] for block in result["content"]] == ["text"] and not result.get("is_error")


def test_whatsapp_error_has_no_capture(acting):
    acting.outcome = desktop_actions.Outcome(False, "Hay varios contactos: A; B. Pregunta al usuario a cuál.")
    result = run(tools_server.whatsapp_send({"contact": "Jimmy", "message": "hola"}))
    assert result["is_error"] and "Pregunta al usuario" in text_of(result) and acting.screen.grabbed == []


@pytest.mark.parametrize("arguments", [{}, {"contact": "Jimmy"}, {"message": "hola"}, {"contact": " ", "message": "x"}])
def test_whatsapp_needs_contact_and_message(acting, arguments):
    assert run(tools_server.whatsapp_send(arguments))["is_error"] and acting.calls == []


def test_the_new_tools_check_their_schema_through_the_server(acting):
    assert not failed(call("type_text", {"text": "hola"}))
    assert failed(call("type_text", {"app": "Notas"}))  # text is required
    assert not failed(call("press_keys", {"keys": "cmd+s"}))
    assert not failed(call("whatsapp_send", {"contact": "Jimmy", "message": "hola"}))
    assert failed(call("whatsapp_send", {"contact": "Jimmy"}))
