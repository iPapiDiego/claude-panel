"""Claude's tools to see the desktop (core/tools_server.py), without a real screen."""

import asyncio
import base64
import sys
from dataclasses import replace

import pytest
from PySide6.QtGui import QColor, QImage

from claude_panel import config
from claude_panel.core import tools_server
from claude_panel.system import active_window, capture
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
    return state


def text_of(result) -> str:
    return "\n".join(block["text"] for block in result["content"] if block["type"] == "text")


# ------------------------------------------------------------ the server
def test_server_offers_the_two_tools():
    server = tools_server.create_server()
    assert server["type"] == "sdk" and server["name"] == "panel"
    assert [t.name for t in tools_server.TOOLS] == ["active_context", "look_at_screen"]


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
