"""Ajustes > Proveedor: which AI the chat talks to, and the key it needs.

One provider is active at a time. The list picks one to look at (its key, its state); «Usar este proveedor»
makes it the active one. For Claude the user also picks how it is used: by subscription (the login of Claude Code)
or with an API key. The section keeps no key: it hands the one typed to the window (`save_requested`) and clears
the field when it is saved. It talks to nobody else (see ui/provider_flow.py, which tests the key and saves it).
"""

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from claude_panel.core import providers
from claude_panel.theme.icons import provider_icon
from claude_panel.theme.palette import GREEN, MUTED, RED
from claude_panel.ui.components.elided_combo import ElidedCombo
from claude_panel.ui.components.flow_layout import FlowLayout
from claude_panel.ui.helpers import AccentIcon

CONFIRM_MS = 4000  # the second click of «Borrar key» must come within this time
ACTIVE_MARK = "  ·  activo"
CLAUDE_ACCESS = (("Suscripción", providers.CLAUDE.id), ("API key", providers.CLAUDE_API.id))


def groups() -> list[providers.Provider]:
    """What the list shows: Claude once (its two ways of use go in a selector) and the rest."""
    return [provider for provider in providers.PROVIDERS if provider.id != providers.CLAUDE_API.id]


class ProviderSection(QFrame):
    activate_requested = Signal(str)  # provider id: make it the active one
    save_requested = Signal(str, str)  # provider id, key typed: test it and, if it works, save it and use it
    delete_key_requested = Signal(str)  # provider id
    selected_changed = Signal(str)  # provider id: the one the section shows now (to look up its key)

    def __init__(self, active: str = providers.DEFAULT_PROVIDER):
        super().__init__()
        self.setObjectName("section")
        self.active = providers.get(active).id
        self.has_key: dict[str, bool] = {}
        self.keychain = True
        self.busy = False
        col = QVBoxLayout(self)
        col.setContentsMargins(14, 12, 14, 12)
        col.setSpacing(6)
        head = QHBoxLayout()
        pic = AccentIcon("key")
        heading = QLabel("Proveedor")
        heading.setObjectName("sectionTitle")
        head.addWidget(pic)
        head.addWidget(heading, 1)
        col.addLayout(head)
        col.addWidget(
            self._muted(
                "Con qué IA habla el chat. Solo uno a la vez: al cambiar de proveedor empieza un chat nuevo. "
                "Las keys se guardan en el llavero del sistema, nunca en un archivo."
            )
        )

        self.radios: dict[str, QRadioButton] = {}
        self._group = QButtonGroup(self)
        self.rows = QVBoxLayout()
        self.rows.setSpacing(2)
        for provider in groups():
            radio = QRadioButton(provider.name)
            radio.setIcon(provider_icon(provider.id, 16))
            radio.setIconSize(QSize(16, 16))
            radio.setCursor(Qt.PointingHandCursor)
            self._group.addButton(radio)
            self.radios[provider.id] = radio
            if provider.id != providers.CLAUDE.id:
                row = QHBoxLayout()
                row.addWidget(radio)
                row.addStretch()
                self.rows.addLayout(row)
            else:
                # Next to the radio, whole. With a large system font or a narrow window it does not fit there, and the
                # flow puts it on the next line, at the level of the text of the radio (never cut). It is always there,
                # so nothing moves when another provider is picked.
                self.access = ElidedCombo(fit_items=True)
                self.access.setObjectName("setting")
                for label, value in CLAUDE_ACCESS:
                    self.access.addItem(label, value)
                self.access.setCursor(Qt.PointingHandCursor)
                self.access.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
                self.access.currentIndexChanged.connect(self._access_changed)
                self.claude_row = QWidget()
                flow = FlowLayout(self.claude_row, spacing=6, wrap_indent=self._text_indent(radio), center=True)
                flow.addWidget(radio)
                flow.addWidget(self.access)
                self.rows.addWidget(self.claude_row)
            radio.toggled.connect(lambda on, p=provider: on and self._picked(p.id))
        col.addLayout(self.rows)

        self.info = self._muted("")
        col.addWidget(self.info)
        self.key_field = QLineEdit()
        self.key_field.setEchoMode(QLineEdit.Password)  # the key is never on screen
        self.key_field.setClearButtonEnabled(False)
        self.key_field.returnPressed.connect(self._save_clicked)
        self.key_field.textChanged.connect(lambda _text: self._refresh_buttons())
        col.addWidget(self.key_field)
        self.stored = QLabel("")
        col.addWidget(self.stored)
        self.message = self._muted("")
        self.message.hide()  # an empty label would still take its line and its spacing
        col.addWidget(self.message)

        self.buttons_row = QWidget()  # hidden when no button is shown (the subscription): it would leave a gap
        buttons = FlowLayout(self.buttons_row, spacing=8)  # three buttons do not fit in a line with a large font: wrap
        self.delete = QPushButton("Borrar key")
        self.delete.setObjectName("danger")
        self.save = QPushButton("Guardar y probar")
        self.save.setObjectName("allow")
        self.use = QPushButton("Usar este proveedor")
        self.use.setObjectName("secondary")
        for button in (self.delete, self.save, self.use):
            button.setCursor(Qt.PointingHandCursor)
        self.delete.clicked.connect(self._delete_clicked)
        self.save.clicked.connect(self._save_clicked)
        self.use.clicked.connect(lambda: self.activate_requested.emit(self.selected()))
        buttons.addWidget(self.delete)
        buttons.addWidget(self.use)
        buttons.addWidget(self.save)
        col.addWidget(self.buttons_row)

        self._confirming = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(CONFIRM_MS)
        self._timer.timeout.connect(self._cancel_confirm)
        self.set_active(self.active, announce=False)

    @staticmethod
    def _text_indent(radio: QRadioButton) -> int:
        """Where the text of a radio starts (its circle, the gap, the icon and the gap again)."""
        style = radio.style()
        circle = style.pixelMetric(QStyle.PM_ExclusiveIndicatorWidth, None, radio)
        gap = style.pixelMetric(QStyle.PM_RadioButtonLabelSpacing, None, radio)
        return circle + gap + radio.iconSize().width() + gap

    @staticmethod
    def _muted(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("muted")
        label.setWordWrap(True)
        return label

    # ------------------------------------------------------------ what the window tells it
    def selected(self) -> str:
        """The id of the provider shown (Claude: by subscription or by API key, as the selector says)."""
        for provider_id, radio in self.radios.items():
            if radio.isChecked():
                return self.access.currentData() if provider_id == providers.CLAUDE.id else provider_id
        return self.active

    def set_active(self, provider_id: str, announce: bool = True) -> None:
        """Mark the provider that is in use and show it."""
        self.active = providers.get(provider_id).id
        self._show(self.active)
        if announce:
            self.show_message("")

    def set_key_state(self, provider_id: str, has_key: bool) -> None:
        self.has_key[provider_id] = has_key
        self._refresh()

    def set_keychain(self, available: bool) -> None:
        """Without a system keychain no key can be kept: the field is off and says why."""
        self.keychain = available
        self._refresh()

    def set_busy(self, busy: bool) -> None:
        """While a key is tested nothing can be typed, pressed or picked: the result belongs to the provider shown."""
        self.busy = busy
        self.key_field.setEnabled(not busy)
        for widget in (*self.radios.values(), self.access):
            widget.setEnabled(not busy)
        self._refresh_buttons()

    def show_message(self, text: str, ok: bool | None = None) -> None:
        """A result under the field: green if it worked, red if not, plain if neutral (ok is None)."""
        color = MUTED if ok is None else (GREEN if ok else RED)
        self.message.setStyleSheet(f"color:{color};")
        self.message.setText(text)
        self.message.setVisible(bool(text))

    def clear_key_field(self) -> None:
        self.key_field.clear()

    # ------------------------------------------------------------ inside
    def _show(self, provider_id: str) -> None:
        """Pick the radio (and the selector of Claude) of that provider, without telling anybody."""
        group_id = providers.CLAUDE.id if provider_id in (providers.CLAUDE.id, providers.CLAUDE_API.id) else provider_id
        widgets = (*self.radios.values(), self.access)
        for widget in widgets:
            widget.blockSignals(True)
        self.radios[group_id].setChecked(True)
        if group_id == providers.CLAUDE.id:
            self.access.setCurrentIndex(max(0, self.access.findData(provider_id)))
        for widget in widgets:
            widget.blockSignals(False)
        self._refresh()

    def _picked(self, provider_id: str) -> None:
        self.show_message("")
        self.key_field.clear()
        self._cancel_confirm()
        self._refresh()
        self.selected_changed.emit(self.selected())

    def _access_changed(self) -> None:
        if self.radios[providers.CLAUDE.id].isChecked():
            self._picked(self.selected())

    def _refresh(self) -> None:
        """Names (the active one is marked), the explanation, the key field and the buttons."""
        for provider in groups():
            mark = ACTIVE_MARK if self.active in self._ids(provider) else ""
            self.radios[provider.id].setText(provider.name + mark)
            font = self.radios[provider.id].font()
            font.setBold(bool(mark))
            self.radios[provider.id].setFont(font)
        provider = providers.get(self.selected())
        if provider.uses_key:
            self.info.setText(
                f"Usa tu key de {provider.name}: tus mensajes, capturas y notas de memoria van a ese proveedor, "
                "y gasta de su saldo." + (f" {provider.key_note}" if provider.key_note else "")
            )
            self.key_field.setPlaceholderText(
                "Para cambiarla, pega la nueva key"
                if self.has_key.get(provider.id)
                else f"Pega aquí tu key de {provider.name}"
            )
        else:
            self.info.setText("Usa la sesión de Claude Code de esta PC (tu suscripción). No hace falta ninguna key.")
        self.key_field.setVisible(provider.uses_key)
        self.stored.setVisible(provider.uses_key)
        if provider.uses_key:
            if not self.keychain:
                self.stored.setText("Sin llavero del sistema: no se pueden guardar keys.")
                self.stored.setStyleSheet(f"color:{RED};")
            elif self.has_key.get(provider.id):
                self.stored.setText("Key guardada en el llavero.")
                self.stored.setStyleSheet(f"color:{GREEN};")
            else:
                self.stored.setText("Sin key guardada.")
                self.stored.setStyleSheet(f"color:{MUTED};")
        self._refresh_buttons()

    @staticmethod
    def _ids(provider: providers.Provider) -> tuple[str, ...]:
        if provider.id == providers.CLAUDE.id:
            return providers.CLAUDE.id, providers.CLAUDE_API.id
        return (provider.id,)

    def _refresh_buttons(self) -> None:
        provider = providers.get(self.selected())
        uses_key = provider.uses_key
        stored = bool(self.has_key.get(provider.id))
        typing = bool(self.key_field.text().strip())
        self.save.setVisible(uses_key)
        self.save.setEnabled(uses_key and typing and self.keychain and not self.busy)
        self.save.setText("Probando…" if self.busy else "Guardar y probar")
        self.delete.setVisible(uses_key and stored)
        self.delete.setEnabled(not self.busy)
        self.use.setVisible(provider.id != self.active and (not uses_key or stored))
        self.use.setEnabled(not self.busy)
        self.buttons_row.setVisible(any(not b.isHidden() for b in (self.delete, self.save, self.use)))

    def _save_clicked(self) -> None:
        provider_id = self.selected()
        key = self.key_field.text().strip()
        if not providers.get(provider_id).uses_key or not key or not self.keychain or self.busy:
            return
        self.show_message("")
        self.save_requested.emit(provider_id, key)

    def _delete_clicked(self) -> None:
        if not self._confirming:  # two clicks: a key cannot be recovered from here
            self._confirming = True
            self.delete.setText("¿Seguro? Confirmar")
            self._timer.start()
            return
        self._cancel_confirm()
        self.delete_key_requested.emit(self.selected())

    def _cancel_confirm(self) -> None:
        self._timer.stop()
        self._confirming = False
        self.delete.setText("Borrar key")
