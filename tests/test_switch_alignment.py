"""The switches line up, also where the system's style gives check boxes a margin of its own (macOS)."""
from __future__ import annotations

from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication, QProxyStyle, QStyle, QVBoxLayout, QWidget

from synchron.ui.widgets import Switch


class MacLike(QProxyStyle):
    def subElementRect(self, element, option, widget=None):  # noqa: N802
        if element == QStyle.SubElement.SE_CheckBoxLayoutItem:
            return option.rect.adjusted(2, 3, -9, -2)
        return super().subElementRect(element, option, widget)


def test_a_switch_fills_its_place():
    QApplication.instance() or QApplication([])
    style, box, switch = MacLike(), QWidget(), Switch("x")
    switch.setStyle(style)
    lay = QVBoxLayout(box)
    lay.setContentsMargins(20, 20, 20, 20)
    lay.addWidget(switch)
    lay.setGeometry(QRect(0, 0, 300, 100))
    assert (switch.x(), switch.width()) == (20, 260)
