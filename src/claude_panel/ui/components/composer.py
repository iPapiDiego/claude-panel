"""Message composer: attachments, text box, + menu, model/effort and send button."""

from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QImage, QKeyEvent, QPixmap, QTextOption
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from claude_panel.config import EFFORTS, MODELS
from claude_panel.core.images import PreparedImage, prepare_image
from claude_panel.theme.icons import icon
from claude_panel.theme.palette import TEXT
from claude_panel.ui.helpers import icon_button, rounded


class MessageInput(QTextEdit):
    """Enter sends, Shift+Enter breaks the line; pasted/dropped images go to `image_added`."""

    submit = Signal()
    image_added = Signal(QImage)

    def keyPressEvent(self, e: QKeyEvent):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter) and not (e.modifiers() & Qt.ShiftModifier):
            self.submit.emit()
            return
        super().keyPressEvent(e)

    def canInsertFromMimeData(self, source):
        return source.hasImage() or source.hasUrls() or super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source):
        if source.hasImage():
            self.image_added.emit(QImage(source.imageData()))
            return
        if source.hasUrls():
            found = False
            for url in source.urls():
                if url.isLocalFile():
                    img = QImage(url.toLocalFile())
                    if not img.isNull():
                        self.image_added.emit(img)
                        found = True
            if found:
                return
        if source.hasText():
            self.insertPlainText(source.text())


class AttachmentStrip(QWidget):
    """Thumbnails of images waiting to be sent, each with an ✕."""

    def __init__(self):
        super().__init__()
        self._items: list[tuple[PreparedImage, QWidget]] = []
        self._lay = QHBoxLayout(self)
        self._lay.setContentsMargins(0, 2, 0, 2)
        self._lay.setSpacing(8)
        self._lay.addStretch()
        self.hide()

    def __len__(self):
        return len(self._items)

    def add(self, image: PreparedImage) -> None:
        tile = QWidget()
        tile.setFixedSize(62, 62)
        pic = QLabel(tile)
        thumb = QPixmap.fromImage(image.thumbnail)
        pic.setPixmap(rounded(thumb.scaled(56, 56, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
                              .copy(0, 0, 56, 56), 9))
        pic.setGeometry(0, 6, 56, 56)
        remove = QToolButton(tile)
        remove.setIcon(icon("close", "#ffffff", 10, 2.6))
        remove.setIconSize(QSize(10, 10))
        remove.setGeometry(44, 0, 18, 18)
        remove.setCursor(Qt.PointingHandCursor)
        remove.setStyleSheet("QToolButton{background:#55544e;border:none;border-radius:9px;}"
                             "QToolButton:hover{background:#b3402e;}")
        entry = (image, tile)
        remove.clicked.connect(lambda: self._remove(entry))
        self._items.append(entry)
        self._lay.insertWidget(self._lay.count() - 1, tile)
        self.show()

    def _remove(self, entry) -> None:
        self._items.remove(entry)
        entry[1].deleteLater()
        self.setVisible(bool(self._items))

    def take(self) -> list[PreparedImage]:
        images = [img for img, _ in self._items]
        for _, tile in self._items:
            tile.deleteLater()
        self._items.clear()
        self.hide()
        return images


class CompactCombo(QComboBox):
    """Combo as wide as the selected text (not the longest item)."""

    def __init__(self):
        super().__init__()
        self.currentIndexChanged.connect(lambda _i: self.updateGeometry())

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.currentText()) + 62, super().sizeHint().height())

    def minimumSizeHint(self):
        return self.sizeHint()

    def select_data(self, value, quiet: bool = False) -> None:
        if quiet:
            self.blockSignals(True)
        self.setCurrentIndex(max(0, self.findData(value)))
        if quiet:
            self.blockSignals(False)


class Composer(QWidget):
    submitted = Signal(str, list)        # text, [PreparedImage]
    stop_requested = Signal()
    capture_requested = Signal()
    model_changed = Signal(str)
    effort_changed = Signal(str)

    def __init__(self, model: str, effort: str):
        super().__init__()
        self.busy = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 4, 12, 12)
        box = QFrame()
        box.setObjectName("composer")
        col = QVBoxLayout(box)
        col.setContentsMargins(12, 10, 10, 8)
        col.setSpacing(4)

        self.attachments = AttachmentStrip()
        col.addWidget(self.attachments)
        self.input = MessageInput()
        self.input.setObjectName("input")
        self.input.setPlaceholderText("Escribe a Claude…")
        self.input.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.input.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.input.submit.connect(self.submit)
        self.input.image_added.connect(self.add_image)
        self.input.document().contentsChanged.connect(self._fit_height)
        col.addWidget(self.input)

        controls = QHBoxLayout()
        controls.setSpacing(4)
        attach = icon_button("plus", "Adjuntar", "attach", 16)
        menu = QMenu(attach)
        menu.addAction(icon("image", TEXT, 16), "Subir imagen…", self.pick_images)
        menu.addAction(icon("camera", TEXT, 16), "Capturar zona de la pantalla", self.capture_requested.emit)
        menu.addSeparator()
        menu.addAction("También: Ctrl+V o arrastrar").setEnabled(False)
        attach.setMenu(menu)
        attach.setPopupMode(QToolButton.InstantPopup)

        self.model = CompactCombo()
        for label, value in MODELS:
            self.model.addItem(label, value)
        self.model.select_data(model, quiet=True)
        self.model.setToolTip("Modelo")
        self.effort = CompactCombo()
        for label, value in EFFORTS:
            self.effort.addItem(f"Esfuerzo {label.lower()}", value)
        self.effort.select_data(effort, quiet=True)
        self.effort.setToolTip("Esfuerzo: cuánto piensa Claude antes de responder.\n"
                               "Más esfuerzo = mejores respuestas, pero más lento y gasta más cupo.")
        self.model.currentIndexChanged.connect(lambda _i: self.model_changed.emit(self.model.currentData()))
        self.effort.currentIndexChanged.connect(lambda _i: self.effort_changed.emit(self.effort.currentData()))

        self.send = QToolButton()
        self.send.setObjectName("send")
        self.send.setFixedSize(32, 32)
        self.send.setIconSize(QSize(17, 17))
        self.send.setCursor(Qt.PointingHandCursor)
        self.send.clicked.connect(lambda: self.stop_requested.emit() if self.busy else self.submit())

        controls.addWidget(attach)
        controls.addSpacing(2)
        controls.addWidget(self.model)
        controls.addWidget(self.effort)
        controls.addStretch()
        controls.addWidget(self.send)
        col.addLayout(controls)
        outer.addWidget(box)
        self.set_busy(False)
        self._fit_height()

    # ------------------------------------------------------------ public
    def set_busy(self, busy: bool) -> None:
        self.busy = busy
        self.send.setIcon(icon("stop", "#ffffff", 17) if busy else icon("send", "#ffffff", 17, 2.4))
        self.send.setProperty("stop", busy)
        self.send.style().unpolish(self.send)
        self.send.style().polish(self.send)
        self.send.setToolTip("Detener (Esc)" if busy else "Enviar (Enter) · Shift+Enter = salto de línea")
        self.model.setEnabled(not busy)
        self.effort.setEnabled(not busy)

    def add_image(self, img: QImage) -> None:
        prepared = prepare_image(img)
        if prepared:
            self.attachments.add(prepared)
        self.input.setFocus()

    def pick_images(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, "Adjuntar imágenes", str(Path.home() / "Imágenes"),
                                                "Imágenes (*.png *.jpg *.jpeg *.webp *.gif *.bmp)")
        for p in paths:
            self.add_image(QImage(p))

    def submit(self) -> None:
        text = self.input.toPlainText().strip()
        if self.busy or (not text and not len(self.attachments)):
            return
        images = self.attachments.take()
        self.input.clear()
        self.submitted.emit(text, images)

    def focus(self) -> None:
        self.input.setFocus()

    # ------------------------------------------------------------ private
    def _fit_height(self) -> None:
        """Grow with the text up to 7 lines."""
        doc_h = self.input.document().size().height()
        line = self.input.fontMetrics().lineSpacing()
        self.input.setFixedHeight(int(min(max(doc_h + 6, line * 1.6 + 6), line * 7)))
