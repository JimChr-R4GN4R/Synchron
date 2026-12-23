"""Short transitions for the widgets."""
from __future__ import annotations

import sys

from PySide6.QtCore import QEasingCurve, QVariantAnimation

_SPI_GETCLIENTAREAANIMATION = 0x1042


def animations_on() -> bool:
    """False when the user turned off "Animation effects" in Windows."""
    if not sys.platform.startswith("win"):
        return True
    import ctypes
    on = ctypes.c_int(1)
    ctypes.windll.user32.SystemParametersInfoW(_SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(on), 0)
    return bool(on.value)


class Transition(QVariantAnimation):
    """A number that moves smoothly to its target. ``on_change()`` runs at every step (usually an update)."""

    def __init__(self, widget, on_change, ms: int = 160, value: float = 0.0):
        super().__init__(widget)
        self._widget, self._on_change = widget, on_change
        self.value = self.target = self._from = float(value)
        self.setDuration(ms)
        self.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setStartValue(0.0)
        self.setEndValue(1.0)
        self.valueChanged.connect(self._step)

    def go(self, target: float, animate: bool = True) -> None:
        """Move to ``target``; at once if the widget isn't on screen or animations are off."""
        target = float(target)
        if target == self.target and (animate or self.value == target):
            return
        self.stop()
        self._from, self.target = self.value, target
        if animate and self._widget.isVisible() and animations_on():
            self.start()
        else:
            self._step(1.0)

    def _step(self, t: float) -> None:
        self.value = self._from + (self.target - self._from) * t
        self._on_change()
