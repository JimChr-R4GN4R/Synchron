"""Update check: reading GitHub's answer, comparing versions, when to check and when to tell (no network)."""
from __future__ import annotations

import io
import json
import time
import urllib.error

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QMainWindow

import synchron
from synchron import updater as U
from synchron.i18n import T
from synchron.ui import updates as UI

RELEASE = {
    "tag_name": "v2.1.0", "draft": False, "prerelease": False,
    "html_url": "https://github.com/JimChr-R4GN4R/Synchron/releases/tag/v2.1.0",
    "assets": [
        {"name": "Synchron-2.1.0-Mac-AppleSilicon.zip", "browser_download_url": "https://dl/mac.zip"},
        {"name": "Synchron-2.1.0-Windows.zip", "browser_download_url": "https://dl/win.zip"},
        {"name": "SHA256SUMS.txt", "browser_download_url": "https://dl/sums.txt"},
    ],
}


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


# ------------------------------------------------------------------ versions
def test_one_version_number():
    assert U.CURRENT_VERSION == synchron.__version__


@pytest.mark.parametrize("text,expected", [
    ("2.1.0", (2, 1)), ("v2.1.0", (2, 1)), ("1.0", (1,)), ("1.0.0", (1,)), ("2.10.1", (2, 10, 1)),
    ("2.1.0-beta", (2, 1)), ("", ()), ("garbage", ()),
])
def test_parse_version(text, expected):
    assert U.parse_version(text) == expected


@pytest.mark.parametrize("remote,current,newer", [
    ("2.0.0", "1.0.0", True), ("v2.0.0", "1.0", True), ("1.0.0", "1.0", False), ("2.9.0", "2.10.0", False),
    ("2.10.0", "2.9.0", True), ("1.0.0", "2.0.0", False), ("garbage", "1.0.0", False),
])
def test_is_newer(remote, current, newer):
    assert U.is_newer(remote, current) is newer


# ------------------------------------------------------------------ GitHub's answer
@pytest.mark.parametrize("platform,download", [
    ("darwin", "https://dl/mac.zip"), ("win32", "https://dl/win.zip"), ("linux", RELEASE["html_url"]),
])
def test_parse_release_picks_this_computers_zip(platform, download):
    r = U.parse_release(RELEASE, platform)
    assert r == U.Release("2.1.0", RELEASE["html_url"], download)


def test_parse_release_without_the_zip_points_to_the_page():
    r = U.parse_release({**RELEASE, "assets": []}, "darwin")
    assert r.download == r.page == RELEASE["html_url"]


@pytest.mark.parametrize("data", [
    {**RELEASE, "draft": True}, {**RELEASE, "prerelease": True}, {**RELEASE, "tag_name": ""}, {}, [], None,
])
def test_parse_release_ignores_unpublished_or_unreadable(data):
    assert U.parse_release(data, "darwin") is None


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_fetch_latest_asks_github_without_personal_data(monkeypatch):
    seen = {}

    def urlopen(req, timeout):
        seen["url"], seen["headers"], seen["timeout"] = req.full_url, dict(req.header_items()), timeout
        return FakeResponse(json.dumps(RELEASE).encode())
    monkeypatch.setattr(U.urllib.request, "urlopen", urlopen)
    assert U.fetch_latest().version == "2.1.0"
    assert seen["url"] == U.LATEST_API and seen["timeout"] <= 10
    assert seen["headers"]["User-agent"] == f"Synchron/{synchron.__version__}"


def test_nothing_published_yet_is_not_an_error(monkeypatch):
    def urlopen(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)
    monkeypatch.setattr(U.urllib.request, "urlopen", urlopen)
    assert U.fetch_latest() is None


# ------------------------------------------------------------------ when to check / tell
def test_check_due_once_a_day():
    now = 1_000_000.0
    assert U.check_due(True, 0.0, now)                                   # never checked
    assert not U.check_due(True, now - 3600, now)                        # an hour ago
    assert U.check_due(True, now - U.CHECK_EVERY_S - 1, now)             # over a day ago
    assert U.check_due(True, now + 3600, now)                            # clock went back: check
    assert not U.check_due(False, 0.0, now)                              # turned off


def test_worth_telling():
    r = U.Release("2.1.0", "page", "dl")
    assert U.worth_telling(r, "", "2.0.0")
    assert not U.worth_telling(r, "2.1.0", "2.0.0")                      # the user skipped this one
    assert not U.worth_telling(r, "v2.1", "2.0.0")                       # same version, other spelling
    assert U.worth_telling(r, "2.0.5", "2.0.0")                          # skipped an older one
    assert not U.worth_telling(r, "", "2.1.0")                           # not newer
    assert not U.worth_telling(None, "", "2.0.0")


@pytest.mark.parametrize("result,signal,arg", [
    (U.Release("99.0.0", "p", "d"), "newer", U.Release("99.0.0", "p", "d")),
    (U.Release("0.1.0", "p", "d"), "up_to_date", U.CURRENT_VERSION),
    (None, "up_to_date", U.CURRENT_VERSION),
    (OSError("offline"), "failed", "offline"),
])
def test_checker_emits_one_answer(qapp, monkeypatch, result, signal, arg):
    def fetch():
        if isinstance(result, Exception):
            raise result
        return result
    monkeypatch.setattr(U, "fetch_latest", fetch)
    c, got = U.UpdateChecker(), []
    for name in ("newer", "up_to_date", "failed"):
        getattr(c, name).connect(lambda v, n=name: got.append((n, v)))
    c.run()                                                              # in this thread: no event loop needed
    assert got == [(signal, arg)]


# ------------------------------------------------------------------ the window side
@pytest.fixture
def updates(qapp, tmp_path):
    started = []
    win = QMainWindow()
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    up = UI.Updates(win, started.append, settings)
    yield up, started, settings, win
    win.deleteLater()


def test_startup_check_is_quiet_and_daily(updates):
    up, started, settings, _win = updates
    assert up.enabled and up.check_at_startup() and len(started) == 1
    settings.setValue(UI.LAST_KEY, time.time())                          # checked just now
    assert not up.check_at_startup() and len(started) == 1
    settings.setValue(UI.LAST_KEY, 0.0)
    up.set_enabled(False)                                                # Help → turned off
    assert not up.enabled and not up.check_at_startup() and len(started) == 1


def test_startup_shows_a_notice_and_skip_remembers_the_version(updates):
    up, _started, settings, _win = updates
    r = U.Release("99.0.0", "page", "dl")
    up._startup_newer(r)
    assert up.notice is not None and up.notice.release == r
    assert float(settings.value(UI.LAST_KEY, 0.0, type=float)) > 0      # counted as today's check
    up._skip(r.version)
    up.notice = None
    up._startup_newer(r)                                                 # skipped: no notice this time
    assert up.notice is None
    up._startup_newer(U.Release("99.1.0", "page", "dl"))                 # but a later version is shown
    assert up.notice is not None and up.notice.release.version == "99.1.0"


def test_the_notice_comes_back_at_every_start_until_skipped(updates):
    up, started, settings, win = updates

    def start_again():
        settings.sync()
        again = UI.Updates(win, started.append, QSettings(settings.fileName(), QSettings.Format.IniFormat))
        again.check_at_startup()
        return again

    r = U.Release("99.0.0", "page", "dl")
    up._startup_newer(r)
    again = start_again()
    assert again.notice.release == r and not started                     # without asking GitHub again today
    shown = again.notice
    shown.hide()                                                         # closed with x
    again._startup_newer(r)                                              # the daily check finds the same one
    assert again.notice is shown and shown.isHidden()
    up._skip(r.version)
    assert start_again().notice is None


def test_a_release_that_was_withdrawn_is_forgotten(updates):
    up, _started, _settings, _win = updates
    up._startup_newer(U.Release("99.0.0", "page", "dl"))
    up.notice = None
    up._mark_checked()                                                   # now nothing newer is published
    up.check_at_startup()
    assert up.notice is None


def test_help_menu_check_starts_even_when_turned_off_or_done_today(updates):
    up, started, settings, _win = updates
    up.set_enabled(False)
    settings.setValue(UI.LAST_KEY, time.time())
    up.check_now()
    assert len(started) == 1 and isinstance(started[0], U.UpdateChecker)


def test_every_update_text_is_in_both_languages():
    keys = [k for k in T if k.startswith(("upd.", "menu.updates"))]
    assert len(keys) >= 12
    assert all(T[k][0] and T[k][1] for k in keys)
