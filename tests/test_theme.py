"""Tema de Estrela: acento fijo, estilos, logos de los proveedores, el ojo apagado y los textos de quien responde."""

import threading
from datetime import datetime

import pytest
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from claude_panel import config
from claude_panel.core import providers
from claude_panel.core.history import SessionEntry
from claude_panel.theme import icons, palette, style
from claude_panel.ui import window
from claude_panel.ui.components.composer import Composer
from claude_panel.ui.components.header import Header
from claude_panel.ui.views.welcome import Welcome, hint_text
from conftest import wait_for
from test_memory_window import make_window, notes  # noqa: F401 - the fixture

KEY = "sk-test-0123456789"


@pytest.fixture(autouse=True)
def app_style(qapp, tmp_path):
    """The application has the stylesheet of the app (as app.py leaves it)."""
    chevron = tmp_path / "chevron.svg"
    chevron.write_text("<svg/>")
    style.install(qapp, chevron)
    yield
    qapp.setStyleSheet("")


def colors(icon, size=18):
    pixmap = icon if isinstance(icon, QPixmap) else icon.pixmap(size, size)
    image = pixmap.toImage()
    pixels = (image.pixelColor(x, y) for x in range(image.width()) for y in range(image.height()))
    return {color.name() for color in pixels if color.alpha() == 255}


# ------------------------------------------------------------ the accent
def test_the_accent_is_estrelas_violet_and_no_provider_has_its_own():
    assert palette.ACCENT == "#8b5cf6"
    assert (palette.ORB_MAGENTA, palette.ORB_CYAN, palette.ORB_BLUE) == ("#ff2d95", "#22d3ee", "#3b82f6")
    assert not any(hasattr(provider, "accent") for provider in providers.PROVIDERS)
    assert not hasattr(palette, "accent") and not hasattr(palette, "set_provider_theme")


def test_the_orb_colours_are_the_ones_of_the_icon_of_the_app():
    svg = config.APP_ICON.read_text(encoding="utf-8").lower()
    for color in (palette.ACCENT, palette.ORB_MAGENTA, palette.ORB_CYAN, palette.ORB_BLUE, palette.ORB_VIOLET):
        assert color in svg, color


def test_the_accent_reads_on_the_card_and_what_goes_over_it_reads_on_the_accent():
    assert palette.contrast(palette.ACCENT, palette.BG) >= 3  # icons and marks over the card
    assert palette.contrast(palette.ACCENT, palette.FIELD) >= 3
    fill = palette.accent_fill()  # the background of buttons: the accent, a touch darker only where it must be
    assert palette.contrast(palette.on_accent(), fill) >= 4.5  # button text and the arrow of «enviar»
    assert palette.contrast(palette.on_accent(), palette.accent_hover()) >= 4.5  # and on hover
    assert palette.contrast(palette.ACCENT, fill) < 1.4  # and still the same colour, to the eye


def test_the_helpers_of_the_palette():
    assert palette.contrast("#000000", "#ffffff") == pytest.approx(21)
    assert palette.contrast("#777777", "#777777") == pytest.approx(1)
    assert palette.mix("#000000", "#ffffff", 0.5) == "#808080"
    assert palette.mix("#102030", "#102030", 0.7) == "#102030"


def test_the_stylesheet_takes_the_accent_of_estrela(tmp_path):
    chevron = tmp_path / "c.svg"
    chevron.write_text("<svg/>")
    sheet = style.stylesheet(chevron)
    fill = palette.accent_fill()
    assert f"QToolButton#send {{ background: {fill};" in sheet
    assert f"color: {palette.on_accent()}" in sheet  # the text of «Permitir» over the accent
    for old in ("#d97757", "#4d6bfe", "#1783ff", "#2dd4bf", "#e82571"):  # the accents each provider used to have
        assert old not in sheet, old


@pytest.mark.parametrize("provider", ["claude", "deepseek", "kimi", "glm", "minimax"])
def test_the_window_has_the_same_accent_with_every_provider(make_window, keychain, provider):  # noqa: F811
    keychain.put(provider, KEY)
    win = make_window({"provider": provider})
    app = QApplication.instance()
    assert palette.accent_fill() in app.styleSheet() and "#d97757" not in app.styleSheet()
    if win.header.companion.isEnabled():  # a model that cannot see images has the eye off (and dim)
        win.header.companion.setChecked(True)
        assert palette.ACCENT in colors(win.header.companion.icon())  # the eye, on, in the violet of Estrela
    assert win.header._title.text() == "Estrela"
    assert colors(win.composer.send.icon(), 17) <= {palette.on_accent(), "#ffffff"}  # the arrow over the accent


def test_a_switch_of_provider_changes_no_colour(make_window, keychain):  # noqa: F811
    keychain.put("deepseek", KEY)
    win = make_window()
    win._ensure_bridge()
    app = QApplication.instance()
    sheet = app.styleSheet()
    orb_before = win.header.orb.grab().toImage()
    section_icons = [w for w in win.findChildren(QLabel) if w.pixmap() is not None]
    before = [colors(w.pixmap(), 16) for w in section_icons]
    win._switch_provider("deepseek")
    assert app.styleSheet() == sheet
    assert win.header.orb.grab().toImage() == orb_before
    assert [colors(w.pixmap(), 16) for w in section_icons] == before


def test_many_switches_do_not_pile_widgets(make_window, keychain):  # noqa: F811
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QWidget

    win = make_window()
    win._ensure_bridge()
    order = ["deepseek", "kimi", "glm", "minimax", "claude-api", "claude"]

    def flush():
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)  # what the event loop does after each switch
        QApplication.processEvents()

    def cycle():
        for provider_id in order:
            win._switch_provider(provider_id)
            QApplication.processEvents()

    cycle()
    flush()
    first = len(win.findChildren(QWidget))
    for _ in range(4):
        cycle()
    win._switch_provider("deepseek")
    flush()
    assert len(win.findChildren(QWidget)) == first  # old welcomes, notes and messages are gone, not piled up


# ------------------------------------------------------------ the icons of the providers
LOGO_IDS = ("deepseek", "kimi", "glm", "minimax")


def test_each_provider_has_its_original_logo_without_currentcolor_or_script():
    for pid in LOGO_IDS:
        path = icons.logo_path(pid)
        assert path == config.ROOT / "assets" / "providers" / f"{pid}.svg" and path.is_file(), pid
        raw = path.read_text(encoding="utf-8")
        assert raw.lstrip().startswith("<svg") and "<script" not in raw.lower() and "onload" not in raw.lower()
        assert "<image" not in raw.lower() and "href=" not in raw.lower()  # nothing it could fetch
        drawn = icons.logo_svg(path).decode()
        assert "currentColor" not in drawn, pid  # what followed the text colour has one now
    assert not any(key.startswith("provider-") for key in icons.PATHS)  # the geometric shapes are gone


def test_the_logos_keep_their_own_colours_and_the_text_ones_take_the_text_colour(qapp):
    assert icons.logo_svg(icons.logo_path("glm")).decode().count(palette.TEXT) == 1  # the Z of Z.ai follows the text
    assert icons.logo_svg(icons.logo_path("glm"), "#101010").decode().count("#101010") == 1  # a light panel's own
    assert "#1783ff" in colors(icons.provider_icon("kimi", 24))  # the blue dot of Kimi, not the accent of the app
    assert len(colors(icons.provider_icon("minimax", 24).pixmap(48, 48))) > 3  # its gradient is kept: many tones
    assert palette.TEXT in colors(icons.provider_icon("glm", 24))
    assert colors(icons.provider_icon("kimi", 24)) == colors(icons.provider_icon("kimi", 24, palette.TEXT))
    assert palette.ACCENT not in colors(icons.provider_icon("kimi", 24))  # a logo is never tinted with the accent


def test_each_logo_is_a_different_picture(qapp):
    images = {pid: icons.provider_icon(pid, 24).pixmap(24, 24).toImage() for pid in LOGO_IDS}
    assert len({image.bits().tobytes() for image in images.values()}) == 4
    for pid, image in images.items():
        assert any(image.pixelColor(x, y).alpha() for x in range(image.width()) for y in range(image.height())), pid


def test_a_logo_is_sharp_at_any_size_and_on_a_hidpi_screen(qapp, monkeypatch):
    for size in (16, 18, 24, 34):
        stored = icons.provider_icon("deepseek", size).availableSizes()[0]
        assert stored.width() >= size * 2  # at least twice the pixels it is shown with
    monkeypatch.setattr(icons, "_ratio", lambda: 3)
    assert icons.provider_icon("deepseek", 20).availableSizes()[0].width() == 60  # as many pixels as the screen has


def test_a_missing_logo_falls_back_to_the_logo_of_claude(qapp, monkeypatch, tmp_path):
    monkeypatch.setattr(icons, "ROOT", tmp_path)  # a packaged app without assets/providers
    assert icons.logo_path("deepseek") is None and not icons.provider_icon("deepseek", 18).isNull()


def test_claudes_two_ways_share_its_logo_and_have_no_provider_file(qapp):
    assert icons.logo_path("claude") is None and icons.logo_path("claude-api") is None
    claude, api = icons.provider_icon("claude", 18), icons.provider_icon("claude-api", 18)
    assert colors(claude) == colors(api) and colors(claude)


def test_claudes_logo_is_not_the_icon_of_estrela(qapp):
    assert config.CLAUDE_LOGO.name == "claude-chat.svg" and config.APP_ICON.name == "estrela-icon.svg"
    claude = icons.provider_icon("claude", 24).pixmap(24, 24).toImage()
    assert claude != QIcon(str(config.APP_ICON)).pixmap(24, 24).toImage()  # Ajustes shows the logo of Claude


def test_an_icon_is_rendered_once_per_shape_colour_and_size(qapp):
    """A change of provider repaints every icon: the SVG must not be parsed (nor the pixmap drawn) again."""
    icons.icon.cache_clear()
    icons.hover_icon.cache_clear()
    first = icons.icon("check", "#123456", 33)
    assert icons.icon("check", "#123456", 33) is first
    info = icons.icon.cache_info()
    assert info.misses == 1 and info.hits == 1
    hover = icons.hover_icon("check", "#123456", "#654321", 33)
    assert icons.hover_icon("check", "#123456", "#654321", 33) is hover
    assert icons.hover_icon.cache_info().hits == 1


def test_the_header_shows_the_orb_of_estrela_with_every_provider(qapp):
    h = Header()
    assert h._title.text() == "Estrela" and h.orb.width() == h.orb.height() and not h.orb.active
    assert not hasattr(h, "set_provider") and not hasattr(h, "_logo")


def test_the_list_of_providers_shows_each_icon(make_window):  # noqa: F811
    win = make_window()
    section = win.provider_section
    seen = {pid: radio.icon() for pid, radio in section.radios.items()}
    assert all(not icon.isNull() for icon in seen.values())
    assert colors(seen["deepseek"], 16) != colors(seen["kimi"], 16)


def test_the_history_shows_the_icon_of_each_chats_provider(make_window, monkeypatch):  # noqa: F811
    from claude_panel.core import chat_providers

    chat_providers.remember("11111111-aaaa", "claude")
    chat_providers.remember("22222222-bbbb", "deepseek")
    recent = datetime.fromtimestamp((chat_providers.since() or 0) + 86400)
    monkeypatch.setattr(
        window.history,
        "list_entries",
        lambda *_: [
            SessionEntry("11111111-aaaa", "a", recent),
            SessionEntry("22222222-bbbb", "b", recent),
            SessionEntry("44444444-dddd", "raro", recent),
        ],
    )
    win = make_window()
    win.toggle_history(True)
    items = [win.history._list.item(i) for i in range(3)]
    claude, deepseek, unknown = (colors(item.icon(), 16) for item in items)
    assert "#4d6bfe" in deepseek and "#4d6bfe" not in claude and claude != deepseek
    mark = items[2].icon()
    assert not mark.isNull() and mark.pixmap(16, 16).toImage() != items[1].icon().pixmap(16, 16).toImage()
    assert unknown != deepseek  # a neutral mark for a chat nobody can place


def test_the_tray_is_the_orb_in_colour_on_linux_and_on_macos(qapp, monkeypatch):
    from claude_panel import config
    from claude_panel.ui.components.tray import Tray

    for platform, popup in (("linux", None), ("macos", lambda entries: None)):
        monkeypatch.setattr(config, "PLATFORM", platform)
        tray = Tray(config.APP_ICON, lambda: False, popup)
        assert tray.icon.toolTip() == "Estrela" and not tray.icon.icon().isMask()
        assert len(colors(tray.icon.icon().pixmap(22, 22), 22)) > 3  # an orb in colour, not a black silhouette
        assert not hasattr(tray, "set_provider")  # the same with every provider


# ------------------------------------------------------------ what is turned off looks turned off
def test_the_eye_without_vision_is_crossed_out_dim_and_with_a_plain_cursor(qapp):
    from PySide6.QtCore import Qt

    h = Header()
    on = colors(h.companion.icon())
    h.set_vision(False, "DeepSeek · V4 Pro no ve imágenes.")
    assert not h.companion.isEnabled() and h.companion.cursor().shape() == Qt.ArrowCursor
    assert colors(h.companion.icon()) == {palette.DISABLED} and colors(h.companion.icon()) != on
    assert icons.PATHS["eye-off"] != icons.PATHS["eye"] and "m3 3 18 18" in icons.PATHS["eye-off"]
    h.set_vision(True)
    assert h.companion.isEnabled() and h.companion.cursor().shape() == Qt.PointingHandCursor
    assert colors(h.companion.icon()) == on  # back to the eye that works


def test_the_plus_menu_items_without_vision_are_dim(qapp):
    c = Composer("deepseek-v4-pro", "high", "default", providers.DEEPSEEK)
    for action in (c._upload, c._capture):
        assert not action.isEnabled() and colors(action.icon(), 16) == {palette.DISABLED}
    c.model.select_data("deepseek-flash")
    assert colors(c._upload.icon(), 16) == {palette.TEXT} and colors(c._capture.icon(), 16) == {palette.TEXT}
    assert "QMenu::item:disabled" in style.stylesheet(__import__("pathlib").Path("c.svg"))


# ------------------------------------------------------------ texts that named Claude with another provider
def test_the_welcome_does_not_offer_screenshots_to_a_model_that_cannot_see(qapp):
    seeing = Welcome(True)
    assert "captura de pantalla" in seeing.hint.text() and "ojo" in seeing.hint.text()
    blind = Welcome(False, "DeepSeek · DeepSeek V4 Pro no ve imágenes.")
    text = blind.hint.text()
    assert "captura" not in text and "ojo" not in text and "DeepSeek V4 Pro no ve imágenes" in text
    assert hint_text(False).startswith("Pregúntame lo que quieras o pídeme cambios")


def test_the_welcome_follows_the_model_in_the_window(make_window, keychain):  # noqa: F811
    keychain.put("deepseek", KEY)
    win = make_window({"provider": "deepseek", "provider_model:deepseek": "deepseek-v4-pro"})
    hint = win.chat._welcome.hint
    assert "ojo" not in hint.text() and "no ve imágenes" in hint.text()
    win.composer.model.select_data("deepseek-flash")
    assert "ojo" in win.chat._welcome.hint.text()


def test_no_visible_text_names_claude_with_deepseek(make_window, keychain):  # noqa: F811
    keychain.put("deepseek", KEY)
    win = make_window({"provider": "deepseek"})
    own = [
        win.header._title.text(),
        win.header.companion.toolTip(),
        win.composer.input.placeholderText(),
        win.chat._welcome.hint.text(),
        win.settings._screen_note.text(),
        win.settings._mcp_note.text().split("solo existen con Claude")[0],
        win.memory_section._intro.text(),
        win.skills_section.findChildren(QLabel)[1].text(),
    ]
    for text in own:
        assert "Claude" not in text, text
    for label in win.skills_section.findChildren(QLabel):
        assert "Claude" not in label.text(), label.text()


def test_the_permission_cards_name_the_active_provider():
    from claude_panel.core.tools import permission_title

    assert permission_title("Read", "DeepSeek") == "DeepSeek quiere leer un archivo"
    assert permission_title("mcp__panel__type_text", "Kimi") == "Kimi quiere actuar en tus apps"
    assert permission_title("mcp__panel__look_at_screen", "GLM") == "GLM quiere ver tu escritorio"
    assert permission_title("Bash", "MiniMax") == "MiniMax quiere usar Bash"
    assert permission_title("Read") == "Estrela quiere leer un archivo"  # the default: Estrela, with any provider
    assert permission_title("ExitPlanMode", "Kimi") == "Plan listo: ¿lo apruebo y empiezo?"


def test_the_bypass_warning_names_the_provider(qapp):
    from claude_panel.ui.components.bypass_dialog import BypassDialog

    dialog = BypassDialog(None, "DeepSeek")
    text = " ".join(label.text() for label in dialog.findChildren(QLabel))
    assert "DeepSeek podrá" in text and "Claude podrá" not in text
    plain = BypassDialog(None)
    default = " ".join(label.text() for label in plain.findChildren(QLabel))
    assert "Estrela podrá" in default and "Claude" not in default  # the window always passes Estrela


def test_the_skill_card_of_the_panels_own_tool_names_the_provider(monkeypatch):
    import asyncio

    from claude_panel.core import tools_server

    class Host:
        asked = []

        async def confirm(self, title, detail):
            self.asked.append(title)
            return False

        def relink_skills(self):
            pass

        def assistant_name(self):
            return "DeepSeek"

    host = Host()
    monkeypatch.setattr(tools_server, "_host", host)
    skill = {"nombre": "ordenar-fotos", "descripcion": "Ordenar las fotos", "instrucciones": "Ordena."}
    asyncio.run(tools_server.crear_skill(skill))
    assert host.asked == ["DeepSeek quiere crear una skill"]


# ------------------------------------------------------------ the keychain is asked one thread at a time
def test_the_keychain_serializes_its_calls(keychain):
    from claude_panel.system import secrets

    state = {"inside": 0, "most": 0}
    real = keychain.get_password

    def slow(service, username):
        state["inside"] += 1
        state["most"] = max(state["most"], state["inside"])
        threading.Event().wait(0.01)
        state["inside"] -= 1
        return real(service, username)

    keychain.get_password = slow
    keychain.put("deepseek", KEY)
    threads = [threading.Thread(target=secrets.get_key, args=("deepseek",)) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)
    assert state["most"] == 1  # never two operations of the backend at once


# ------------------------------------------------------------ sending before the keychain has answered
def test_a_message_sent_before_the_key_is_known_waits_and_keeps_the_draft(make_window, keychain):  # noqa: F811
    from claude_panel.ui.components.composer import PreparedImage  # noqa: F401

    keychain.put("deepseek", KEY)
    win = make_window({"provider": "deepseek"})
    bridge = win._ensure_bridge()
    win._key_state = None  # the keychain has not answered yet
    win._key_problem = ""
    sent = []
    bridge.send = lambda *args: sent.append(args)
    win.send("hola", [])
    assert sent == [] and win.composer.input.toPlainText() == "hola"
    assert window.CHECKING_KEY in notes(win)
    assert wait_for(lambda: win._key_state is True)
    win.composer.input.clear()
    win.send("hola otra vez", [])
    assert sent and sent[0][0] == "hola otra vez"


def test_a_draft_with_images_comes_back_whole(qapp):
    from PySide6.QtGui import QColor, QImage

    from claude_panel.core.images import prepare_image

    image = QImage(40, 30, QImage.Format_RGB32)
    image.fill(QColor("red"))
    c = Composer("opus", "medium")
    c.add_image(image)
    c.input.setPlainText("mira")
    images = c.attachments.take()
    c.input.clear()
    assert len(c.attachments) == 0
    c.restore("mira", images)
    assert c.input.toPlainText() == "mira" and len(c.attachments) == 1
    assert prepare_image is not None


def test_the_buttons_of_the_dialog_use_the_accent_style(qapp):
    from claude_panel.ui.components.limitations_dialog import LimitationsDialog

    dialog = LimitationsDialog(providers.DEEPSEEK)
    use = [b for b in dialog.findChildren(QPushButton) if b.text().startswith("Usar")]
    assert use and use[0].objectName() == "allow"  # painted by the stylesheet with the accent


# ------------------------------------------------------------ Ajustes stays where it is when the provider changes
def settle():
    for _ in range(5):
        QApplication.processEvents()


def settings_state(win):
    bar = win.settings._scroll.verticalScrollBar()
    section = win.provider_section
    return bar.value(), section.mapTo(win.settings._scroll.viewport(), section.rect().topLeft()).y()


@pytest.mark.parametrize("fraction", [0, 0.1, 0.5])
def test_switching_provider_in_settings_keeps_the_page_and_the_scroll(make_window, keychain, fraction):  # noqa: F811
    keychain.put("deepseek", KEY)
    win = make_window()
    win.resize(430, 560)
    win.show()
    win.header.settings.setChecked(True)
    settle()
    bar = win.settings._scroll.verticalScrollBar()
    bar.setValue(int(bar.maximum() * fraction))
    settle()
    before = settings_state(win)
    for provider_id in ("deepseek", "claude"):
        win._switch_provider(provider_id)
        settle()
        assert win.pages.currentIndex() == window.SETTINGS_PAGE  # it did not drop the user to the chat
        assert win.header.settings.isChecked()
        assert settings_state(win) == before  # and the section did not move under the pointer
    assert win.chat.is_empty  # the new chat is there, behind


def test_switching_provider_from_the_chat_still_shows_the_chat(make_window, keychain):  # noqa: F811
    keychain.put("deepseek", KEY)
    win = make_window()
    win.show()
    win._switch_provider("deepseek")
    settle()
    assert win.pages.currentIndex() == window.CHAT_PAGE
