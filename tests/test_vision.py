"""Lo que no hace cada modelo (F2): imágenes, pantalla, el ojo, el diálogo de límites y los textos de Ajustes."""

import pytest
from PySide6.QtCore import QMimeData, QUrl
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QPushButton

from claude_panel.core import providers
from claude_panel.ui.components import limitations_dialog
from claude_panel.ui.components.composer import Composer
from claude_panel.ui.components.header import Header
from claude_panel.ui.views.settings_view import SettingsView
from conftest import stop_bridge
from test_memory_window import make_window, notes  # noqa: F401 - the fixture

KEY = "sk-test-0123456789"


def picture() -> QImage:
    image = QImage(40, 30, QImage.Format_RGB32)
    image.fill(QColor("red"))
    return image


def composer(provider, model):
    return Composer(model, provider.default_effort, "default", provider)


# ------------------------------------------------------------ the «+» menu, paste and drop
def test_a_model_that_sees_images_has_everything_on(qapp):
    c = composer(providers.DEEPSEEK, "deepseek-flash")
    assert c._upload.isEnabled() and c._capture.isEnabled() and c.input.images_allowed
    assert "no ve imágenes" not in c._upload.toolTip()


def test_a_model_without_vision_turns_the_menu_off_with_the_reason(qapp):
    c = composer(providers.DEEPSEEK, "deepseek-v4-pro")
    assert not c._upload.isEnabled() and not c._capture.isEnabled() and not c.input.images_allowed
    for action in (c._upload, c._capture):
        assert "DeepSeek" in action.toolTip() and "no ve imágenes" in action.toolTip()


@pytest.mark.parametrize("model", [m for _, m in providers.GLM.models])
def test_no_glm_model_sees_images(qapp, model):
    assert not composer(providers.GLM, model)._upload.isEnabled()


def test_changing_the_model_recomputes_at_once(qapp):
    c = composer(providers.DEEPSEEK, "deepseek-flash")
    seen = []
    c.vision_changed.connect(lambda sees, why: seen.append((sees, why)))
    c.model.select_data("deepseek-v4-pro")
    assert not c._upload.isEnabled() and seen[-1][0] is False and "no ve imágenes" in seen[-1][1]
    c.model.select_data("deepseek-flash")
    assert c._upload.isEnabled() and c._capture.isEnabled() and seen[-1] == (True, "")


def test_changing_the_provider_recomputes_too(qapp):
    c = composer(providers.CLAUDE, "opus")
    assert c._upload.isEnabled()
    c.set_provider(providers.GLM, providers.GLM.default_model, "high")
    assert not c._upload.isEnabled()
    c.set_provider(providers.CLAUDE, "opus", "medium")
    assert c._upload.isEnabled()


def test_a_pasted_or_dropped_image_is_refused_without_vision(qapp, tmp_path):
    c = composer(providers.DEEPSEEK, "deepseek-v4-pro")
    reasons = []
    c.image_blocked.connect(reasons.append)
    data = QMimeData()
    data.setImageData(picture())
    c.input.insertFromMimeData(data)
    path = tmp_path / "a.png"
    picture().save(str(path))
    files = QMimeData()
    files.setUrls([QUrl.fromLocalFile(str(path))])
    c.input.insertFromMimeData(files)
    assert len(c.attachments) == 0 and len(reasons) == 2 and "no ve imágenes" in reasons[0]


def test_text_can_still_be_pasted_without_vision(qapp):
    c = composer(providers.DEEPSEEK, "deepseek-v4-pro")
    data = QMimeData()
    data.setText("hola")
    c.input.insertFromMimeData(data)
    assert c.input.toPlainText() == "hola"


def test_a_pasted_image_is_attached_with_vision(qapp):
    c = composer(providers.DEEPSEEK, "deepseek-flash")
    data = QMimeData()
    data.setImageData(picture())
    c.input.insertFromMimeData(data)
    assert len(c.attachments) == 1


def test_an_image_attached_before_changing_the_model_is_warned_before_sending(qapp):
    c = composer(providers.DEEPSEEK, "deepseek-flash")
    c.add_image(picture())
    c.input.setPlainText("mira esto")
    sent, reasons = [], []
    c.submitted.connect(lambda text, images: sent.append(text))
    c.image_blocked.connect(reasons.append)
    c.model.select_data("deepseek-v4-pro")
    c.submit()
    assert sent == [] and len(reasons) == 1 and "Quita las imágenes" in reasons[0]
    assert c.input.toPlainText() == "mira esto" and len(c.attachments) == 1  # nothing is lost
    c.model.select_data("deepseek-flash")
    c.submit()
    assert sent == ["mira esto"]


def test_the_placeholder_names_estrela_with_every_provider(qapp):
    c = composer(providers.DEEPSEEK, "deepseek-flash")
    assert c.input.placeholderText() == "Pregúntale a Estrela…"
    c.set_busy(True)
    assert c.input.placeholderText().startswith("Escribe otro mensaje")
    c.set_busy(False)
    c.set_provider(providers.CLAUDE, "opus", "medium")
    assert c.input.placeholderText() == "Pregúntale a Estrela…"


# ------------------------------------------------------------ the eye and the header
def test_the_eye_is_off_with_the_reason_when_the_model_does_not_see(qapp):
    h = Header()
    h.set_vision(False, "DeepSeek · V4 Pro no ve imágenes.")
    assert not h.companion.isEnabled() and "no ve imágenes" in h.companion.toolTip()
    h.set_vision(True)
    assert h.companion.isEnabled() and h.companion.toolTip() == h._companion_tip()


def test_the_header_names_estrela(qapp):
    h = Header()
    assert h._title.text() == "Estrela" and "Estrela" in h.companion.toolTip()
    h.set_vision(False, "Kimi no ve imágenes.")
    assert "Kimi no ve imágenes" in h.companion.toolTip()


def test_in_the_window_the_model_decides_the_eye_and_the_bridge(make_window):  # noqa: F811
    keychain_win = make_window({"provider": "deepseek", "companion": True, "provider_model:deepseek": "deepseek-flash"})
    bridge = keychain_win._ensure_bridge()
    assert keychain_win.header.companion.isEnabled() and bridge.companion is True
    keychain_win.composer.model.select_data("deepseek-v4-pro")
    assert not keychain_win.header.companion.isEnabled()
    assert bridge.companion is False  # the eye (captures) is off for the bridge even if it stays checked
    assert keychain_win.header.companion.isChecked()  # the choice is kept: with a model that sees it comes back
    keychain_win.composer.model.select_data("deepseek-flash")
    assert keychain_win.header.companion.isEnabled() and bridge.companion is True


def test_the_window_says_why_an_image_was_refused(make_window):  # noqa: F811
    win = make_window({"provider": "deepseek", "provider_model:deepseek": "deepseek-v4-pro"})
    win.composer.add_image(picture())
    assert any("no ve imágenes" in n for n in notes(win))


def test_the_bridge_tells_the_tools_whether_the_model_sees(monkeypatch):
    from claude_panel.core import bridge as bridge_mod
    from claude_panel.core import tools_server

    async def no_connect(self):
        return None

    monkeypatch.setattr(bridge_mod.ClaudeBridge, "_connect", no_connect)
    b = bridge_mod.ClaudeBridge("deepseek-v4-pro", "high", provider="deepseek")
    b._connection.result(5)
    try:
        assert b.sees_images() is False and tools_server._sees_images() is False
        b.model = "deepseek-flash"
        assert tools_server._sees_images() is True  # asked on every call
    finally:
        stop_bridge(b)


# ------------------------------------------------------------ the dialog before using a provider
def dialog(provider, qapp):
    return limitations_dialog.LimitationsDialog(provider)


def labels(dlg):
    from PySide6.QtWidgets import QLabel

    return " ".join(label.text() for label in dlg.findChildren(QLabel))


def test_the_dialog_lists_what_the_provider_does_not_do_and_where_the_data_goes(qapp):
    dlg = dialog(providers.DEEPSEEK, qapp)
    text = labels(dlg)
    assert "Antes de usar DeepSeek" in text
    for limit in providers.limitations(providers.DEEPSEEK):
        assert limit in text
    assert "imágenes" in text and "Auto" in text and "suscripción" in text
    assert "Claude" not in text  # the texts name the provider in use
    assert (
        "no" in text and "<b>DeepSeek</b>" in text and "mensajes" in text and "capturas" in text and "memoria" in text
    )


def test_the_dialog_buttons_are_use_and_cancel_with_cancel_as_the_default(qapp):
    dlg = dialog(providers.KIMI, qapp)
    buttons = {b.text(): b for b in dlg.findChildren(QPushButton)}
    assert set(buttons) == {"Usar Kimi", "Cancelar"}
    assert buttons["Cancelar"].isDefault() and not buttons["Usar Kimi"].autoDefault()  # Enter does not activate
    buttons["Usar Kimi"].click()
    assert dlg.result() == limitations_dialog.QDialog.Accepted
    other = dialog(providers.KIMI, qapp)
    {b.text(): b for b in other.findChildren(QPushButton)}["Cancelar"].click()
    assert other.result() == limitations_dialog.QDialog.Rejected


def test_the_dialog_for_claude_by_key_says_the_data_goes_to_anthropic(qapp):
    assert "<b>Anthropic</b>" in labels(dialog(providers.CLAUDE_API, qapp))


def test_a_confirm_that_the_user_declines_is_false(qapp, monkeypatch):
    monkeypatch.setattr(limitations_dialog.QDialog, "exec", lambda self: limitations_dialog.QDialog.Rejected)
    assert limitations_dialog.confirm(providers.DEEPSEEK) is False
    monkeypatch.setattr(limitations_dialog.QDialog, "exec", lambda self: limitations_dialog.QDialog.Accepted)
    assert limitations_dialog.confirm(providers.DEEPSEEK) is True


# ------------------------------------------------------------ texts of Ajustes
def test_settings_texts_follow_the_provider(qapp):
    view = SettingsView()
    view.set_provider(providers.DEEPSEEK, sees_images=True)
    assert "claude.ai solo existen con Claude por suscripción" in view._mcp_note.text()
    assert "DeepSeek" in view._mcp_note.text()
    assert "Claude" not in view._screen_note.text() and "Estrela" in view._screen_note.text()  # who acts: Estrela
    assert view._screen_off.isHidden()
    view.set_provider(providers.GLM, sees_images=False)
    assert not view._screen_off.isHidden() and "no ve imágenes" in view._screen_off.text()
    assert view._screen_off.text().startswith("Estrela")
    view.set_provider(providers.CLAUDE, sees_images=True)
    assert view._mcp_note.text() == SettingsView.MCP_NOTE_CLAUDE and "Estrela" in view._screen_note.text()


def test_the_memory_section_names_who_reads_the_chats(make_window):  # noqa: F811
    win = make_window({"provider": "kimi"})
    assert "Kimi lee solo lo que tú escribiste" in win.memory_section._intro.text()
    win._switch_provider("claude")
    assert "Claude lee solo lo que tú escribiste" in win.memory_section._intro.text()
