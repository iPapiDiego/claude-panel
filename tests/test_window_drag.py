from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from claude_panel.ui.helpers import no_window_drag


def test_marks_widget_and_children(qapp):
    root = QWidget()
    QVBoxLayout(root).addWidget(QLabel("hola"))
    no_window_drag(root)
    assert root.property("_kde_no_window_grab") is True
    assert all(w.property("_kde_no_window_grab") is True for w in root.findChildren(QWidget))
