"""Exporting only the dub's sound: the kinds of file offered, and asking where to save it."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QFileDialog

from synchron.core.codecs import SOUND_FILES
from synchron.i18n import tr


def sound_target(path: str, chosen: str) -> tuple[str, str]:
    """(path, container) for what was typed in the dialog: a known ending wins over the ``chosen`` kind."""
    typed = Path(path).suffix.lower().lstrip(".")
    if typed in SOUND_FILES:
        return path, typed
    return f"{path}.{chosen}", chosen


def ask_sound_file(parent, video_path: str) -> tuple[str, str] | None:
    """Where to save the sound, as (path, container); None if cancelled."""
    kinds = {f"{tr('sound.' + kind)} (*.{kind})": kind for kind in SOUND_FILES}
    video = Path(video_path)
    default = video.with_name(f"{video.stem} [{tr('dlg.export_suffix')}].{next(iter(SOUND_FILES))}")
    path, kind = QFileDialog.getSaveFileName(parent, tr("dlg.sound_title"), str(default), ";;".join(kinds))
    return sound_target(path, kinds.get(kind, next(iter(SOUND_FILES)))) if path else None


def is_same_file(a: str, b: str) -> bool:
    try:
        return Path(a).samefile(b)
    except OSError:             # not there (yet)
        return False
