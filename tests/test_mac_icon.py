"""On macOS the app icon comes only from logo.png (Apple's icon grid), never from the full-square .ico."""
from __future__ import annotations

from PySide6.QtWidgets import QApplication

from synchron import app


def test_mac_icon_is_only_the_png(monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(app.sys, "platform", "darwin")
    assert [s.width() for s in app._app_icon().availableSizes()] == [1024]
    monkeypatch.setattr(app.sys, "platform", "win32")
    assert 256 in [s.width() for s in app._app_icon().availableSizes()]
