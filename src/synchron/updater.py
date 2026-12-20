"""Update check: asks GitHub for the latest published Synchron release (drafts and pre-releases are ignored).

The decisions (parsing the answer, comparing versions, when to check, when to tell the user) are plain
functions; :class:`UpdateChecker` only runs the request in the background.
"""
from __future__ import annotations

import json
import logging
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass

from PySide6.QtCore import QThread, Signal

from synchron import __version__

log = logging.getLogger(__name__)

CURRENT_VERSION = __version__
REPO = "JimChr-R4GN4R/Synchron"
LATEST_API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"
CHECK_EVERY_S = 24 * 3600            # at startup, at most once a day

# the zip of each package, as the release workflow names them
_ASSET_SUFFIX = {"darwin": "-Mac-AppleSilicon.zip", "win32": "-Windows.zip"}


@dataclass(frozen=True)
class Release:
    version: str      # "2.1.0"
    page: str         # the release page (notes and every download)
    download: str     # the zip for this computer, or the release page if there is none


def parse_version(text: str) -> tuple[int, ...]:
    """'v2.1.0' -> (2, 1, 0); '1.0' == '1.0.0'. Stops at the first part that isn't a number ('2.1.0-beta')."""
    parts = []
    for p in str(text).strip().lstrip("vV").split("."):
        m = re.match(r"\d+", p)
        if not m:
            break
        parts.append(int(m.group()))
        if m.end() != len(p):
            break
    while parts and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def is_newer(remote: str, current: str = CURRENT_VERSION) -> bool:
    return parse_version(remote) > parse_version(current)


def parse_release(data: dict, platform: str = sys.platform) -> Release | None:
    """The GitHub 'latest release' answer -> :class:`Release` (None if it isn't a published release)."""
    if not isinstance(data, dict) or data.get("draft") or data.get("prerelease") or not data.get("tag_name"):
        return None
    page = data.get("html_url") or RELEASES_PAGE
    suffix = _ASSET_SUFFIX.get(platform)
    download = next((a.get("browser_download_url") for a in data.get("assets") or []
                     if suffix and str(a.get("name", "")).endswith(suffix) and a.get("browser_download_url")), page)
    return Release(str(data["tag_name"]).lstrip("vV"), page, download)


def fetch_latest(timeout: float = 5.0) -> Release | None:
    """Ask GitHub. None when nothing is published yet (404); raises OSError / ValueError when GitHub can't
    be reached or its answer can't be read."""
    req = urllib.request.Request(LATEST_API, headers={"Accept": "application/vnd.github+json",
                                                      "User-Agent": f"Synchron/{CURRENT_VERSION}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return parse_release(json.loads(resp.read().decode("utf-8", "replace")))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise


def check_due(enabled: bool, last_check: float, now: float) -> bool:
    """Whether to check at startup: when turned on, and not more than once a day."""
    return enabled and not (0 <= now - last_check < CHECK_EVERY_S)


def worth_telling(release: Release | None, skipped: str, current: str = CURRENT_VERSION) -> bool:
    """Tell the user at startup about a newer release, unless they chose to skip that exact version."""
    return bool(release) and is_newer(release.version, current) and \
        parse_version(release.version) != parse_version(skipped or "")


class UpdateChecker(QThread):
    """Runs one check in the background. Exactly one of the signals is emitted."""

    newer = Signal(object)        # Release newer than this version
    up_to_date = Signal(str)      # this version: nothing newer is published
    failed = Signal(str)          # GitHub could not be reached or answered something unreadable

    def run(self) -> None:
        try:
            release = fetch_latest()
        except Exception as exc:          # offline, timeout, GitHub error, unreadable answer
            log.debug("Update check failed: %s", exc)
            self.failed.emit(str(exc))
            return
        if release is not None and is_newer(release.version):
            log.info("Synchron %s is available (this is %s)", release.version, CURRENT_VERSION)
            self.newer.emit(release)
        else:
            self.up_to_date.emit(CURRENT_VERSION)
