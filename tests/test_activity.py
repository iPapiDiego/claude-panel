from claude_panel.core.tools import summarize_tool, verb
from claude_panel.ui.components.activity import ActivityIndicator, QueueBar, elapsed_text


def test_verb():
    assert verb("Bash") == "Ejecutando"
    assert verb("mcp__claude_ai_Gmail__search_threads") == "Gmail: search_threads"
    assert summarize_tool("Bash", {"command": "ls -la"}) == "Ejecutando  ls -la"


def test_elapsed_text():
    assert elapsed_text(42.7) == "42 s"
    assert elapsed_text(82) == "1 min 22 s"


def test_indicator(qapp):
    a = ActivityIndicator()
    a.show_activity("Pensando")
    assert a.activity == "Pensando" and not a.isHidden()
    a.stop()
    assert a.isHidden() and a.activity == ""


def test_queue_bar(qapp):
    q = QueueBar()
    q.show_queue(["hola", "y también revisa esto por favor que es largo de verdad mucho"], 2)
    assert "En cola (2)" in q._text.text() and "+ 2 imágenes" in q._text.text()


def test_composer_queues_while_busy(qapp):
    from claude_panel.ui.components.composer import Composer

    c = Composer("opus", "medium")
    sent = []
    c.submitted.connect(lambda t, imgs: sent.append(t))
    c.set_busy(True)
    assert c._shows_stop()  # nothing written: the button stops Claude
    c.input.setPlainText("otra cosa")
    assert not c._shows_stop()  # with a draft it queues
    c.submit()
    assert sent == ["otra cosa"] and c.input.toPlainText() == ""
