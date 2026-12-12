"""The orb of Estrela as a widget.

An orb moves *working* (`set_active(True)`: the AI works, the pace of `period_s`) or *at rest* (`rest_period_s` given
and `set_idle_motion(True)`: a slow, calm turn). Without `rest_period_s` it is still at rest.

It has no timer: while it moves and is visible it is on the common clock of the interface
(`ui/components/animation_clock.py`, at the refresh rate of the monitor) and takes its phase from the time. A
frame is only composed from the layers drawn once (`theme/orb.paint_layers`) and only the rectangle of the orb is
repainted. A big orb (`detail` < 1) is composed in a smaller buffer and scaled up once: its clouds are soft, and the
frame costs a fraction.
"""

import math
import time

from PySide6.QtCore import QRectF, QSize
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QSizePolicy, QWidget

from claude_panel.theme import orb
from claude_panel.ui.components.animation_clock import animation_clock

SMALL = 32  # up to this size the simplified orb is drawn (it reads at 18 px; the full one would blur)


class Orb(QWidget):
    """`Orb(size, animated)`: a square orb of `size` px. `animated=False` never moves. `set_active` is the working
    pace; `rest_period_s` adds a slower one for when nothing is happening (`set_idle_motion` can turn it off).
    `period_s` is how long one loop takes. `detail` (0 to 1) is the share of the screen's pixels its layers have: a big
    orb of soft clouds does not need all of them."""

    def __init__(
        self,
        size: int = 20,
        animated: bool = True,
        period_s: float = orb.LOOP_S,
        parent: QWidget | None = None,
        rest_period_s: float | None = None,
        detail: float = 1.0,
    ):
        super().__init__(parent)
        self._size, self._animated, self._detail = size, animated, detail
        self._period = period_s
        self._rest_period = rest_period_s
        self._simplified = size <= SMALL
        self._active = False
        self._idle_motion = rest_period_s is not None  # on by default where there is a calm pace
        self._phase = orb.REST_PHASE
        self._painted = orb.REST_PHASE  # the phase on screen
        self._started = 0.0
        self._pace = period_s  # the period the phase is computed with now
        # A big orb is composed in a smaller buffer: a move of less than one pixel of it shows nothing, so it is not
        # painted (a flush of the window costs the same whatever the size of what changed: the count is what matters).
        # The clock compares the pixels behind with one threshold: this weighs them for the orb.
        self._weight = min(1.0, detail)
        self._buffer: QImage | None = None  # where a big orb is composed (see `detail`)
        self.setFixedSize(size, size)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def sizeHint(self) -> QSize:
        return QSize(self._size, self._size)

    @property
    def active(self) -> bool:
        """Working pace asked for (`set_active(True)`)."""
        return self._active

    @property
    def idle_motion(self) -> bool:
        return self._idle_motion and self._rest_period is not None

    @property
    def moving(self) -> bool:
        """It should be moving (working, or calm and allowed), shown or not."""
        return self._animated and (self._active or self.idle_motion)

    @property
    def running(self) -> bool:
        """It is on the clock: it only is while the orb moves and is visible."""
        return animation_clock().has(self)

    @property
    def phase(self) -> float:
        return self._phase

    def set_active(self, active: bool) -> None:
        """Working pace (True) or rest (False): the calm pace if there is one and it is allowed, else still."""
        active = bool(active) and self._animated
        if active == self._active:
            return
        self._active = active
        self._settle()

    def set_idle_motion(self, enabled: bool) -> None:
        """Allow or forbid the calm pace (the setting «Animar el icono en reposo» and «Reducir movimiento»)."""
        enabled = bool(enabled)
        if enabled == self._idle_motion:
            return
        self._idle_motion = enabled
        self._settle()

    def _settle(self) -> None:
        if not self.moving:  # nothing to do any more: back to the still picture
            self._phase = self._painted = orb.REST_PHASE
            self.update()
        self._sync()

    def _sync(self) -> None:
        clock = animation_clock()
        if self.moving and self.isVisible():
            period = self._period if self._active else self._rest_period
            if period != self._pace or not clock.has(self):
                self._pace = period
                self._started = time.monotonic() - self._phase * period  # continue from where it was
            clock.add(self)
        else:
            clock.remove(self)

    def advance(self, now: float) -> float:
        """A tick of the clock at `now` (`time.monotonic()`): the phase is where the time puts it. Returns how many
        device pixels the picture on screen is behind (the clouds turn up to 3 times per loop): the clock repaints the
        orb when that is a visible amount, so an orb of 20 px turning slowly is not painted at every tick of a 240 Hz
        screen."""
        self._phase = ((now - self._started) / self._pace) % 1.0
        gap = abs(self._phase - self._painted)
        return min(gap, 1.0 - gap) * self._pixels_per_phase() * self._weight

    def paint(self) -> None:
        """Called by the clock: show the current phase (only the rectangle of the orb is repainted)."""
        self._painted = self._phase
        self.update(self.rect())

    def _pixels_per_phase(self) -> float:
        """How far a point of the orb moves (device px) while the phase goes through 1 (clouds: up to 3 turns)."""
        return 3 * 2 * math.pi * 0.5 * (self._size / 2) * self.devicePixelRatioF()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._sync()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        animation_clock().remove(self)

    def paintEvent(self, _) -> None:
        ratio = round(self.devicePixelRatioF(), 2)
        detail = 1.0 if self._simplified else self._detail
        layers = orb.orb_layers(self._size, ratio, self._simplified, detail)
        phase = self._painted if self.moving else orb.REST_PHASE
        painter = QPainter(self)
        if detail >= 1.0:
            orb.paint_layers(painter, QRectF(self.rect()), layers, phase)
        else:  # compose in the smaller buffer the layers are made for, and scale it up once
            side = layers.clouds[0].width()  # device px of the layers
            if self._buffer is None or self._buffer.width() != side:
                self._buffer = QImage(side, side, QImage.Format_ARGB32_Premultiplied)
                self._buffer.setDevicePixelRatio(side / self._size)
            self._buffer.fill(0)
            inner = QPainter(self._buffer)
            orb.paint_layers(inner, QRectF(0, 0, self._size, self._size), layers, phase)
            inner.end()
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            painter.drawImage(QRectF(self.rect()), self._buffer)
        painter.end()
