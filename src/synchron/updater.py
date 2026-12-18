"""Background update checker — fetches latest version from remote and notifies the UI."""
from __future__ import annotations

import logging
import urllib.request
from urllib.error import URLError

from PySide6.QtCore import QThread, Signal

from synchron import __version__ as CURRENT_VERSION

log = logging.getLogger(__name__)

VERSION_URL = (
    "https://gist.githubusercontent.com/JimChr-R4GN4R"
    "/e3b4cd4e4b27abe302c9c6248ae85d8e/raw/README.md"
)
DOWNLOAD_URL = "https://dimitris.chrysoheris.gr/"


def _parse_version(text: str) -> tuple[int, ...]:
    """'1.2.3' → (1, 2, 3)"""
    try:
        return tuple(int(x) for x in text.strip().split("."))
    except ValueError:
        return (0,)


def is_newer(remote: str, current: str = CURRENT_VERSION) -> bool:
    return _parse_version(remote) > _parse_version(current)


class UpdateChecker(QThread):
    """Runs once at startup; emits ``update_available`` if a newer version exists."""

    update_available = Signal(str)   # remote version string

    def run(self) -> None:
        try:
            with urllib.request.urlopen(VERSION_URL, timeout=5) as resp:
                remote = resp.read().decode("utf-8", "replace").strip()
            log.debug("Remote version: %s  Current: %s", remote, CURRENT_VERSION)
            if is_newer(remote):
                self.update_available.emit(remote)
        except URLError as exc:
            log.debug("Update check failed (network): %s", exc)
        except Exception as exc:
            log.debug("Update check failed: %s", exc)
