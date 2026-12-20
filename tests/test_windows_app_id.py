"""The Windows taskbar shows Synchron's icon only if the process has its own app ID (see app._set_windows_app_id)."""
from __future__ import annotations

import sys

import pytest

from synchron import app


@pytest.mark.skipif(sys.platform != "win32", reason="Windows taskbar only")
def test_sets_the_process_app_id():
    import ctypes

    app._set_windows_app_id()
    got = ctypes.c_wchar_p()
    assert ctypes.windll.shell32.GetCurrentProcessExplicitAppUserModelID(ctypes.byref(got)) == 0
    assert got.value == app.WINDOWS_APP_ID
    ctypes.windll.ole32.CoTaskMemFree(got)


def test_does_nothing_off_windows(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    app._set_windows_app_id()       # must not touch ctypes.windll, which only exists on Windows


def test_main_sets_it_before_any_window(monkeypatch):
    calls = []
    monkeypatch.setattr(app, "_set_windows_app_id", lambda: calls.append("app id"))
    monkeypatch.setattr(app, "_classic_main", lambda: calls.append("window") or 0)
    monkeypatch.setattr(sys, "argv", ["synchron", "--classic"])
    assert app.main() == 0
    assert calls == ["app id", "window"]
