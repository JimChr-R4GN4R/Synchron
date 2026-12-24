"""Update check in the window: quietly at startup (at most once a day) and on demand from the Help menu (always
answers). A newer version is remembered: its notice is in the status bar at every start, until the user updates or
skips it. The decisions live in ``synchron.updater``."""
from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import astuple

from PySide6.QtCore import QObject, QSettings, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMainWindow, QMessageBox, QPushButton, QToolButton

from synchron.i18n import tr
from synchron.updater import CURRENT_VERSION, Release, UpdateChecker, check_due, worth_telling

ON_KEY, LAST_KEY, SKIP_KEY = "updates/check_at_startup", "updates/last_check", "updates/skipped"
FOUND_KEY = "updates/found"          # the newer release of the last check, as a list


def _open(url: str) -> None:
    QDesktopServices.openUrl(QUrl(url))


class UpdateNotice(QFrame):
    """'New version: Synchron 2.1.0  [Download] [What's new] [Skip this version] [×]' (status bar)."""

    def __init__(self, release: Release, on_skip: Callable[[], None]) -> None:
        super().__init__()
        self.release = release
        h = QHBoxLayout(self)
        h.setContentsMargins(6, 0, 0, 0)
        h.setSpacing(4)
        label = QLabel(tr("upd.notice", v=release.version))
        label.setStyleSheet("font-weight: bold;")
        h.addWidget(label)
        for key, slot, main in (("upd.download", lambda: _open(release.download), True),
                                ("upd.notes", lambda: _open(release.page), False),
                                ("upd.skip", lambda: (on_skip(), self.hide()), False)):
            b = QPushButton(tr(key))
            b.setFlat(not main)                     # Download looks like a button, the others like links
            b.clicked.connect(slot)
            h.addWidget(b)
        close = QToolButton()
        close.setText("×")
        close.setAutoRaise(True)
        close.clicked.connect(self.hide)
        h.addWidget(close)


class Updates(QObject):
    """Owns the update settings and checks. ``start_worker`` keeps a running thread referenced until it ends
    (``MainWindow._start_worker``, so closing the window waits for it: at most the 5 s request timeout).
    Without one, the threads are kept here."""

    def __init__(self, window: QMainWindow, start_worker: Callable[[UpdateChecker], None] | None = None,
                 settings: QSettings | None = None) -> None:
        super().__init__(window)
        self._win = window
        self._start = start_worker or self._keep_and_start
        self._threads: list[UpdateChecker] = []
        self._settings = settings if settings is not None else QSettings("Synchron", "Synchron")
        self.notice: UpdateNotice | None = None

    def _keep_and_start(self, w: UpdateChecker) -> None:
        w.finished.connect(lambda: self._threads.remove(w) if w in self._threads else None)
        self._threads.append(w)
        w.start()

    # -- settings ------------------------------------------------------------------------------------
    @property
    def enabled(self) -> bool:
        return bool(self._settings.value(ON_KEY, True, type=bool))

    def set_enabled(self, on: bool) -> None:
        self._settings.setValue(ON_KEY, bool(on))

    def _mark_checked(self, found: Release | None = None) -> None:
        self._settings.setValue(LAST_KEY, time.time())
        self._settings.setValue(FOUND_KEY, list(astuple(found)) if found else [])

    def _skip(self, version: str) -> None:
        self._settings.setValue(SKIP_KEY, version)

    # -- at startup: quiet ---------------------------------------------------------------------------
    def check_at_startup(self) -> bool:
        """Show the release found earlier, and start the daily check if it is due; returns whether it started.
        Says nothing if it fails (and tries again at the next start)."""
        found = self._settings.value(FOUND_KEY)
        if self.enabled and found:
            self._tell_quietly(Release(*found))
        last = float(self._settings.value(LAST_KEY, 0.0, type=float) or 0.0)
        if not check_due(self.enabled, last, time.time()):
            return False
        w = UpdateChecker()
        w.newer.connect(self._startup_newer)
        w.up_to_date.connect(lambda _v: self._mark_checked())
        self._start(w)
        return True

    def _startup_newer(self, release: Release) -> None:
        self._mark_checked(release)
        if self.notice is None or self.notice.release != release:     # else it was shown already, maybe closed
            self._tell_quietly(release)

    def _tell_quietly(self, release: Release) -> None:
        if worth_telling(release, str(self._settings.value(SKIP_KEY, "") or "")):
            self.show_notice(release)

    def show_notice(self, release: Release) -> None:
        if self.notice is not None:
            self._win.statusBar().removeWidget(self.notice)
            self.notice.deleteLater()
        self.notice = UpdateNotice(release, lambda: self._skip(release.version))
        self._win.statusBar().addPermanentWidget(self.notice)

    # -- Help menu: always answers -------------------------------------------------------------------
    def check_now(self) -> None:
        w = UpdateChecker()
        w.newer.connect(self._tell_newer)
        w.up_to_date.connect(self._tell_latest)
        w.failed.connect(lambda _err: QMessageBox.warning(self._win, tr("upd.title"), tr("upd.failed")))
        self._win.statusBar().showMessage(tr("upd.checking"), 5000)
        self._start(w)

    def _tell_newer(self, release: Release) -> None:
        self._mark_checked(release)
        box = QMessageBox(QMessageBox.Icon.Information, tr("upd.title"),
                          tr("upd.available", v=release.version, cur=CURRENT_VERSION), parent=self._win)
        download = box.addButton(tr("upd.download"), QMessageBox.ButtonRole.AcceptRole)
        notes = box.addButton(tr("upd.notes"), QMessageBox.ButtonRole.ActionRole)
        box.addButton(tr("upd.close"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is download:
            _open(release.download)
        elif box.clickedButton() is notes:
            _open(release.page)

    def _tell_latest(self, _version: str) -> None:
        self._mark_checked()
        QMessageBox.information(self._win, tr("upd.title"), tr("upd.latest", v=CURRENT_VERSION))
