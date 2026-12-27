"""The look of the window: its colours in light and dark, and the Qt stylesheet that uses them."""
from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtGui import QColor

from synchron.gui.waveform_widget import WaveColors

# name: (light, dark)
COLORS = {
    "bg": ("#f5f6f8", "#15171b"),
    "card": ("#ffffff", "#1d2025"),
    "field": ("#f5f6f8", "#15171b"),
    "line": ("#e2e5ea", "#2d3138"),
    "edge": ("#c9ced7", "#3d434d"),         # outline of fields and buttons
    "text": ("#171a20", "#eceef2"),
    "muted": ("#5f6876", "#9aa3b1"),
    "faint": ("#a3aab6", "#5d6572"),        # disabled
    "hover": ("#eceef2", "#272b32"),
    "press": ("#dfe3e9", "#323741"),
    "accent": ("#0a6fdc", "#1470d2"),
    "soft": ("#e6f1fe", "#17304d"),         # background of suggestions and notes
    "off": ("#8d96a5", "#59616e"),          # a switch that is off
    "video": ("#0c786f", "#30d5c8"),
    "dub": ("#0a6bd4", "#4aa3ff"),
    "wave": ("#fbfcfd", "#181b1f"),
    "tick": ("#7b8493", "#7d8694"),
    "mark": ("#d0432a", "#ff7f66"),
    "cross": ("#8a6a00", "#dcdc50"),
    "overlap": ("#e07b00", "#ffa53a"),      # a part of the dub over the next one
    "warn": ("#96600a", "#f0a63a"),
    "error": ("#c0392b", "#ff7b6e"),
}
_IMAGES = Path(__file__).with_name("images").as_posix()
_scheme = {"dark": False}


def use(dark: bool) -> str:
    """Make ``color()`` give the light or dark colours; returns the stylesheet that goes with them."""
    _scheme["dark"] = dark
    return style(dark)


def color(name: str) -> QColor:
    return QColor(COLORS[name][_scheme["dark"]])


def wave_colors() -> WaveColors:
    return WaveColors(bg=color("wave"), grid=color("line"), tick=color("tick"), video=color("video"),
                      dub=color("dub"), offset=color("mark"), playhead=color("text"), hover=color("cross"),
                      overlap=color("overlap"), around=color("bg"))


def style(dark: bool) -> str:
    """The window's stylesheet for a light or dark window."""
    out = re.sub(r"@(\w+)", lambda m: COLORS[m[1]][dark], STYLE)
    return out.replace("IMAGES", _IMAGES)


STYLE = """
QMainWindow, QDialog { background: @bg; }
QWidget { color: @text; }
QWidget:disabled { color: @faint; }
QToolTip { background: @card; color: @text; border: 1px solid @edge; padding: 4px; }
QScrollArea, QWidget#Panel, QWidget#Page { background: transparent; border: none; }
QSplitter::handle { background: transparent; }
QStatusBar { background: @bg; color: @muted; border-top: 1px solid @line; }
QStatusBar::item { border: none; }

QMenuBar { background: @card; padding: 2px 8px; }
QMenuBar::item { background: transparent; padding: 5px 10px; border-radius: 6px; }
QMenuBar::item:selected { background: @hover; }
QMenu { background: @card; border: 1px solid @edge; padding: 5px; }
QMenu::item { padding: 6px 26px 6px 12px; border-radius: 6px; }
QMenu::item:selected { background: @hover; }
QMenu::item:disabled { color: @faint; }
QMenu::icon { padding-left: 8px; }
QMenu::separator { height: 1px; background: @line; margin: 5px 8px; }

QToolBar { background: @card; border: none; border-bottom: 1px solid @line; padding: 6px 10px; spacing: 2px; }
QToolBar::separator { width: 1px; background: @line; margin: 7px 8px; }
QToolButton { background: transparent; border: 1px solid transparent; border-radius: 8px; padding: 7px 9px; }
QToolButton:pressed { background: @press; }
QToolButton:focus { border-color: @accent; }
QLabel#Project { font-weight: 600; }

QPushButton { background: @card; border: 1px solid @edge; border-radius: 8px; padding: 6px 12px; }
QPushButton:pressed, QPushButton:checked { background: @press; }
QPushButton:focus { border-color: @accent; }
QPushButton:disabled { border-color: @line; }
QPushButton:flat { background: transparent; border-color: transparent; }
QPushButton#Nudge { padding: 6px 2px; }
QPushButton#Play { background: @accent; border: 2px solid @accent; border-radius: 21px; padding: 0; }
QPushButton#Play:focus { border-color: @text; }

QLineEdit, QComboBox, QAbstractSpinBox { background: @field; border: 1px solid @edge; border-radius: 8px;
    padding: 5px 9px; min-height: 20px; selection-background-color: @accent; selection-color: white; }
QLineEdit:focus, QComboBox:focus, QAbstractSpinBox:focus { border-color: @accent; }
QLineEdit:disabled, QComboBox:disabled, QAbstractSpinBox:disabled { border-color: @line; }
QComboBox QLineEdit, QAbstractSpinBox QLineEdit { border: none; padding: 0; background: transparent; }
QComboBox::drop-down { border: none; width: 26px; }
QComboBox::down-arrow { image: url("IMAGES/down.png"); width: 12px; height: 12px; }
QComboBox QAbstractItemView { background: @card; border: 1px solid @edge; padding: 4px; outline: none;
    selection-background-color: @hover; selection-color: @text; }
QComboBox#Language { background: transparent; border-color: transparent; }
QComboBox#Language:hover { background: @hover; }
QComboBox#Language:focus { border-color: @accent; }
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button { subcontrol-origin: border; width: 22px;
    border: none; background: transparent; }
QAbstractSpinBox::up-button { subcontrol-position: top right; margin-top: 2px; }
QAbstractSpinBox::down-button { subcontrol-position: bottom right; margin-bottom: 2px; }
QAbstractSpinBox::up-arrow { image: url("IMAGES/up.png"); width: 10px; height: 10px; }
QAbstractSpinBox::down-arrow { image: url("IMAGES/down.png"); width: 10px; height: 10px; }
QDoubleSpinBox#Big { font-size: 24px; font-weight: 600; min-height: 38px; border-radius: 10px; }

QSlider::groove:horizontal { height: 4px; border-radius: 2px; background: @edge; }
QSlider::sub-page:horizontal { height: 4px; border-radius: 2px; background: @accent; }
QSlider::handle:horizontal { width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; background: @accent; }
QScrollBar { background: transparent; border: none; }
QScrollBar:vertical { width: 10px; }
QScrollBar:horizontal { height: 10px; }
QScrollBar::handle { background: @edge; border-radius: 3px; margin: 2px; }
QScrollBar::handle:hover { background: @off; }
QScrollBar::handle:vertical { min-height: 30px; }
QScrollBar::handle:horizontal { min-width: 30px; }
QScrollBar::handle:disabled { background: transparent; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QProgressBar { background: @edge; border: none; border-radius: 3px; min-height: 6px; max-height: 6px; color: transparent; }
QProgressBar::chunk { background: @accent; border-radius: 3px; }

QListWidget, QTreeWidget, QTextBrowser, QTextEdit { background: @card; border: 1px solid @line; border-radius: 10px;
    padding: 4px; selection-background-color: @soft; selection-color: @text; outline: none; }
QListWidget::item, QTreeWidget::item { padding: 5px 7px; border-radius: 6px; }
QListWidget::item:hover { background: @hover; }
QListWidget::item:selected, QTreeWidget::item:selected { background: @soft; color: @text; }
QHeaderView { background: @card; border: none; }
QHeaderView::section { background: @card; color: @muted; border: none; padding: 5px 7px; }
QListWidget::indicator, QCheckBox::indicator { width: 14px; height: 14px; border: 1px solid @off; border-radius: 4px;
    background: @field; }
QListWidget::indicator:checked, QCheckBox::indicator:checked { image: url("IMAGES/check.png"); background: @accent;
    border-color: @accent; }
QCheckBox::indicator:indeterminate { image: url("IMAGES/minus.png"); background: @accent; border-color: @accent; }
QTabWidget::pane { border: none; }
QTabBar::tab { background: transparent; color: @muted; padding: 8px 14px; border-bottom: 2px solid transparent; }
QTabBar::tab:hover { color: @text; }
QTabBar::tab:selected { color: @text; border-bottom-color: @accent; }

QFrame#Section { background: @card; border: 1px solid @line; border-radius: 12px; }
QFrame#CutRow { background: @field; border: 1px solid @line; border-radius: 8px; }
QFrame#Suggest { background: @soft; border: none; border-radius: 8px; }
QFrame#Welcome { background: @card; border: 2px dashed @edge; border-radius: 16px; }
QLabel#WelcomeTitle { font-size: 22px; font-weight: 600; }
QLabel#Hint, QLabel#Time { color: @muted; }
QLabel#Hint { font-size: 12px; }
QLabel#Info { font-size: 12px; padding: 8px 10px; border-radius: 8px; background: @soft; }
QLabel#Warn { color: @warn; font-size: 12px; }
QLabel#Error { color: @error; font-size: 12px; }
QLabel#SumValue { font-weight: 600; }
"""
