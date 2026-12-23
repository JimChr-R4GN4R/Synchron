"""Small reusable widgets for the Mac UI."""
from __future__ import annotations

from PySide6.QtCore import QSettings, Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QApplication, QDoubleSpinBox, QFrame, QHBoxLayout, QLabel, QPushButton,
                               QSizePolicy, QToolButton, QVBoxLayout, QWidget)

_settings = QSettings("Synchron", "Synchron")


class Section(QFrame):
    """A collapsible section: a clickable header with an arrow and a body."""

    toggled = Signal(bool)

    def __init__(self, key: str, title: str = "", expanded: bool = True, parent=None, nested: bool = False):
        super().__init__(parent)
        self._key = f"section/{key}"
        self.setObjectName("Section" if not nested else "SubSection")
        self.header = QToolButton()
        self.header.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.header.setCheckable(True)
        self.header.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.header.setCursor(Qt.CursorShape.PointingHandCursor)
        f = QFont(self.header.font())
        f.setBold(True)
        if not nested:
            f.setPointSizeF(f.pointSizeF() + 1.5)
        self.header.setFont(f)
        self.header.setObjectName("SectionHeader" if not nested else "SubSectionHeader")
        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(12 if not nested else 4, 2, 6, 10)
        self.body_layout.setSpacing(8)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.header)
        lay.addWidget(self.body)
        saved = _settings.value(self._key)
        open_ = expanded if saved is None else str(saved).lower() == "true"
        self.header.setChecked(open_)
        self.header.toggled.connect(self._on_toggle)
        self._apply(open_)
        self.set_title(title)

    def set_title(self, title: str) -> None:
        self._title = title
        self._apply(self.header.isChecked())

    def _apply(self, open_: bool) -> None:
        self.header.setArrowType(Qt.ArrowType.DownArrow if open_ else Qt.ArrowType.RightArrow)
        self.header.setText("  " + getattr(self, "_title", ""))
        self.body.setVisible(open_)

    def _on_toggle(self, open_: bool) -> None:
        _settings.setValue(self._key, "true" if open_ else "false")
        self._apply(open_)
        self.toggled.emit(open_)

    def set_expanded(self, open_: bool) -> None:
        self.header.setChecked(open_)

    def add(self, w) -> None:
        if isinstance(w, QWidget):
            self.body_layout.addWidget(w)
        else:
            self.body_layout.addLayout(w)


class FileCard(QFrame):
    """Shows one chosen file (video or dub) with a button to choose/change it."""

    chooseRequested = Signal()

    def __init__(self, icon: str, parent=None):
        super().__init__(parent)
        self.setObjectName("FileCard")
        self.icon = QLabel(icon)
        f = self.icon.font()
        f.setPointSizeF(f.pointSizeF() + 8)
        self.icon.setFont(f)
        self.icon.setFixedWidth(34)
        self.title = QLabel()
        tf = self.title.font()
        tf.setBold(True)
        self.title.setFont(tf)
        self.name = QLabel()
        self.name.setWordWrap(True)
        self.name.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.detail = QLabel()
        self.detail.setObjectName("Hint")
        self.detail.setWordWrap(True)
        self.button = QPushButton()
        self.button.clicked.connect(self.chooseRequested)
        text = QVBoxLayout()
        text.setSpacing(1)
        text.addWidget(self.title)
        text.addWidget(self.name)
        text.addWidget(self.detail)
        row = QHBoxLayout(self)
        row.setContentsMargins(8, 8, 8, 8)
        row.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignTop)
        row.addLayout(text, 1)
        row.addWidget(self.button, 0, Qt.AlignmentFlag.AlignVCenter)


def hint(text: str = "") -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("Hint")
    lab.setWordWrap(True)
    return lab


# Texts whose colour must change to stay readable on a dark window: (light, dark)
TEXT_COLORS = {"@info": ("#6e6e73", "#a1a1a6"), "@warn": ("#b9770e", "#f0a63a"), "@error": ("#c0392b", "#ff7b6e")}


def style(dark: bool) -> str:
    """The window's stylesheet for a light or dark window (the rest follows the system palette)."""
    out = STYLE
    for name, colors in TEXT_COLORS.items():
        out = out.replace(name, colors[dark])
    return out


STYLE = """
QFrame#Section { border-bottom: 1px solid palette(mid); }
QToolButton#SectionHeader { border: none; padding: 9px 4px; text-align: left; }
QToolButton#SectionHeader:hover { background: palette(midlight); border-radius: 6px; }
QToolButton#SubSectionHeader { border: none; padding: 4px 2px; text-align: left; color: palette(text); }
QFrame#FileCard { border: 1px solid palette(mid); border-radius: 8px; background: palette(base); }
QLabel#Hint { color: #8a8a8e; font-size: 11px; }
QLabel#Info { color: @info; font-size: 11px; padding: 6px; border-radius: 6px;
              background: rgba(127,127,127,0.10); }
QLabel#Warn { color: @warn; font-size: 11px; }
QLabel#Error { color: @error; font-size: 11px; }
QFrame#Suggest { background: rgba(10,132,255,0.10); border: 1px solid rgba(10,132,255,0.35);
                 border-radius: 8px; }
QPushButton#Primary { background: #0a84ff; color: white; font-weight: bold; font-size: 14px;
                      padding: 10px 18px; border-radius: 8px; border: none; }
QPushButton#Primary:hover { background: #0071e3; }
QPushButton#Primary:disabled { background: #7fb8f5; }
QPushButton#Nudge { padding: 4px 2px; }
QDoubleSpinBox#Big { font-size: 20px; font-weight: bold; padding: 4px; min-height: 30px; }
QFrame#Welcome { border: 2px dashed palette(mid); border-radius: 16px; }
QLabel#WelcomeTitle { font-size: 22px; font-weight: bold; }
QLabel#SumValue { font-weight: bold; }
"""


class SpeedSpin(QDoubleSpinBox):
    """Spin box whose arrows (keys, buttons, wheel) step 10 times more with Shift held."""

    def stepBy(self, steps: int) -> None:  # noqa: N802
        if QApplication.keyboardModifiers() & Qt.KeyboardModifier.ShiftModifier:
            steps *= 10
        super().stepBy(steps)


class CutRow(QFrame):
    """A row of the cut list that says when the mouse is over it (to light up its flag)."""
    hovered = Signal(bool)

    def enterEvent(self, e) -> None:  # noqa: N802
        self.hovered.emit(True)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:  # noqa: N802
        self.hovered.emit(False)
        super().leaveEvent(e)
