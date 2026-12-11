"""Ajustes > Skills: the built-in ones (read-only) and the user's own, which can be turned off, added and deleted."""

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from claude_panel import config
from claude_panel.core import skills
from claude_panel.core.skills import Skill
from claude_panel.theme.icons import icon
from claude_panel.theme.palette import MUTED
from claude_panel.ui.components.wrap_check import WrapCheckBox
from claude_panel.ui.helpers import AccentIcon, clear_layout

CONFIRM_MS = 4000  # the second click of «Borrar» must come within this time


SYSTEM_NAMES = {"linux": "Linux", "macos": "macOS"}


def confirm(parent: QWidget, title: str, text: str) -> bool:
    """A question that comes out above the panel (which stays on top of the other windows), «No» by default."""
    box = QMessageBox(QMessageBox.Question, title, text, QMessageBox.Yes | QMessageBox.No, parent)
    box.setWindowFlag(Qt.WindowStaysOnTopHint)  # as BypassDialog: the chat window would cover it
    box.setDefaultButton(QMessageBox.No)
    return box.exec() == QMessageBox.Yes


class _OwnSkillRow(QWidget):
    """A skill of the user: a checkbox to turn it on, its description and «Borrar» (two clicks).

    One for another system is listed too (so it can be deleted), with the checkbox off and a note."""

    toggled = Signal(str, bool)
    delete_requested = Signal(str)

    def __init__(self, skill: Skill, enabled: bool, here: bool = True):
        super().__init__()
        self.name = skill.name
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(2)
        line = QHBoxLayout()
        self.check = WrapCheckBox(skill.name)  # the name wraps: beside «Borrar» it does not fit with a wide font
        self.check.setChecked(enabled and here)
        self.check.setEnabled(here)
        self.check.toggled.connect(lambda on: self.toggled.emit(self.name, on))
        self.delete = QPushButton("Borrar")
        self.delete.setObjectName("danger")
        self.delete.setCursor(Qt.PointingHandCursor)
        self.delete.clicked.connect(self._delete_clicked)
        line.addWidget(self.check, 1)
        line.addWidget(self.delete)
        col.addLayout(line)
        col.addWidget(_muted(skill.description))
        self.note: QLabel | None = None
        if not here:
            only = " y ".join(SYSTEM_NAMES[system] for system in skill.systems)
            self.note = _muted(f"Solo {only}: aquí no se usa")
            col.addWidget(self.note)
        self._confirming = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(CONFIRM_MS)
        self._timer.timeout.connect(self._cancel_confirm)

    def _delete_clicked(self) -> None:
        if not self._confirming:  # two clicks: it deletes the folder
            self._confirming = True
            self.delete.setText("¿Seguro? Confirmar")
            self._timer.start()
            return
        self._cancel_confirm()
        self.delete_requested.emit(self.name)

    def _cancel_confirm(self) -> None:
        self._timer.stop()
        self._confirming = False
        self.delete.setText("Borrar")


def _muted(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("muted")
    label.setWordWrap(True)
    return label


class SkillsSection(QFrame):
    """The window connects the signals: it turns skills on and off (prefs), imports and deletes them."""

    skill_toggled = Signal(str, bool)  # name, now on
    import_requested = Signal(str)  # folder with a SKILL.md, already warned about
    delete_requested = Signal(str)  # name

    def __init__(self, platform: str):
        super().__init__()
        self.platform = platform
        self.setObjectName("section")
        self.col = QVBoxLayout(self)
        self.col.setContentsMargins(14, 12, 14, 12)
        self.col.setSpacing(6)
        head = QHBoxLayout()
        pic = AccentIcon("book")
        heading = QLabel("Skills")
        heading.setObjectName("sectionTitle")
        self.counter = QLabel("")
        self.counter.setObjectName("muted")
        head.addWidget(pic)
        head.addWidget(heading, 1)
        head.addWidget(self.counter)
        self.col.addLayout(head)
        self.col.addWidget(
            _muted(
                "Instrucciones que el asistente usa cuando hacen falta. Las de serie no se tocan; las tuyas las "
                "agregas aquí o se las pides en el chat. Llegan al siguiente chat."
            )
        )
        self.rows = QVBoxLayout()
        self.rows.setSpacing(6)
        self.col.addLayout(self.rows)
        self.message = _muted("")
        self.message.hide()
        self.col.addWidget(self.message)
        buttons = QHBoxLayout()
        self.add_button = QPushButton("Agregar…")
        self.add_button.setObjectName("secondary")
        self.add_button.setCursor(Qt.PointingHandCursor)
        self.add_button.clicked.connect(self.choose_folder)
        buttons.addStretch()
        buttons.addWidget(self.add_button)
        self.col.addLayout(buttons)
        self.own_rows: dict[str, _OwnSkillRow] = {}

    def set_skills(self, listed: list[Skill], disabled: set[str] | frozenset[str]) -> None:
        """The built-in skills of this system and ALL the user's own (even those of another system)."""
        clear_layout(self.rows)
        self.own_rows = {}
        own = [s for s in listed if not s.builtin]
        for skill in (s for s in listed if s.builtin):
            self.rows.addWidget(self._built_in_row(skill))
        for skill in own:
            row = _OwnSkillRow(skill, skill.name not in disabled, skill.applies_to(self.platform))
            row.toggled.connect(self.skill_toggled.emit)
            row.delete_requested.connect(self.delete_requested.emit)
            self.own_rows[skill.name] = row
            self.rows.addWidget(row)
        self.counter.setText(f"{len(own)}/{config.USER_SKILLS_MAX}")
        self.add_button.setEnabled(len(own) < config.USER_SKILLS_MAX)

    @staticmethod
    def _built_in_row(skill: Skill) -> QWidget:
        """One line: a lock and the name; the description comes as a tooltip."""
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        pic = QLabel()
        pic.setPixmap(icon("lock", MUTED, 12).pixmap(12, 12))
        name = QLabel(skill.name)
        line.addWidget(pic)
        line.addWidget(name, 1)
        for widget in (row, pic, name):
            widget.setToolTip(f"De serie, no se puede cambiar.\n{skill.description}")
        return row

    def show_message(self, text: str) -> None:
        self.message.setText(text)
        self.message.setVisible(bool(text))

    def choose_folder(self) -> None:
        """«Agregar…»: pick a folder with a SKILL.md, warn about scripts and look-alikes, then ask for the import."""
        chosen = QFileDialog.getExistingDirectory(self, "Elige la carpeta de la skill", str(Path.home()))
        if not chosen:
            return
        skill = skills.read_skill(Path(chosen))
        if skill is None:
            self.show_message("Esa carpeta no tiene un SKILL.md.")
            return
        warnings = []
        if skill.has_scripts:
            warnings.append(
                "Trae scripts (archivos que no son texto) que el asistente podría ejecutar. "
                "Agrégala solo si confías en quien la hizo."
            )
        if alike := skills.similar_to(skill.description, self.platform, exclude=skill.name):
            warnings.append(f"Se parece a {', '.join(alike)}: las dos pueden pisarse.")
        if warnings:
            question = f"«{skill.name}»\n\n" + "\n\n".join(warnings) + "\n\n¿Agregarla de todos modos?"
            if not confirm(self, "Agregar una skill", question):
                return
        self.import_requested.emit(chosen)
