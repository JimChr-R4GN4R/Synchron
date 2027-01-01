"""Make the pictures of the "New features" window (src/synchron/ui/images/tour) from the real window.

usage: PYTHONPATH=src python packaging/tools/make_tour_images.py [output folder]

Needs ffmpeg on the PATH. Draws a short film, makes a "TV recording" of it as the dub, does each step of
``synchron.ui.tour.TOURS`` with them, in Greek and English, light and dark. Uses no settings of the user.
"""
from __future__ import annotations

import argparse
import math
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time
import wave
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import TYPE_CHECKING

os.environ["QT_SCALE_FACTOR"] = "1.5"       # sharp also on screens with large text (tour.SCALE)
os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "0")

import numpy as np
from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSettings, QSize, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPen, QPixmap, QPolygonF, QRegion
from PySide6.QtWidgets import QApplication, QMenu, QWidget

if TYPE_CHECKING:
    from synchron.ui.batch import BatchDialog

W, H, FPS = 640, 360, 10
VIDEO = [(0, 40), (47, 110)]                # film seconds: what each of the two shows
DUB = [(3, 80), (86, 110)]
LANGS, LOOKS = ("el", "en"), ("light", "dark")
SKIES = [("#5aa9e6", "#fdf0d5"), ("#1d3557", "#457b9d"), ("#f4845f", "#ffe5b4"), ("#4d5382", "#e0aaff"),
         ("#8ecae6", "#e9f5db"), ("#14213d", "#6d597a"), ("#e56b6f", "#fec89a")]
HILLS = ["#6a994e", "#40798c", "#7f5539", "#5e6472", "#2a9d8f", "#386641"]
WALLS = ["#e9c46a", "#e76f51", "#f1faee", "#a8dadc", "#d4a373", "#cdb4db"]


# ------------------------------------------------------------------ the film
def draw_scene(p: QPainter, n: int, age: float) -> None:
    """Scene ``n`` of an endless film: hills, a sun or moon, and a boat or houses."""
    r = random.Random(n * 7919)
    top_colour, low_colour = SKIES[n % len(SKIES)]
    night = QColor(top_colour).lightness() < 100
    sky = QLinearGradient(0, 0, 0, H)
    sky.setColorAt(0, QColor(top_colour))
    sky.setColorAt(1, QColor(low_colour))
    p.fillRect(0, 0, W, H, sky)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#f4f1d8" if night else "#fff3b0"))
    size = r.uniform(26, 52)
    p.drawEllipse(QPointF(r.uniform(80, W - 80) + age * 5, r.uniform(50, 130)), size, size)
    for layer in range(3):
        top, wide, phase = 190 + layer * 45, r.uniform(90, 200), r.uniform(0, 6)
        shape = [QPointF(0, H)] + [QPointF(x, top + 26 * math.sin(x / wide + phase + age * 0.04 * (layer + 1)))
                                   for x in range(0, W + 9, 8)] + [QPointF(W, H)]
        p.setBrush(QColor(HILLS[n % len(HILLS)]).darker((220 if night else 90) + layer * 22))
        p.drawPolygon(QPolygonF(shape))
    x = r.uniform(120, W - 200) + age * 14
    if n % 2:                               # a boat
        p.setBrush(QColor("#7a3b22"))
        p.drawPolygon(QPolygonF([QPointF(x, 290), QPointF(x + 120, 290), QPointF(x + 95, 322), QPointF(x + 22, 322)]))
        p.setBrush(QColor("#fbfbf7"))
        p.drawPolygon(QPolygonF([QPointF(x + 58, 180), QPointF(x + 58, 282), QPointF(x + 118, 282)]))
    else:                                   # houses
        for i in range(3):
            left, tall = x - age * 14 + i * 74, r.uniform(60, 110)
            p.setBrush(QColor(WALLS[(n + i) % len(WALLS)]).darker(190 if night else 100))
            p.drawRect(QRectF(left, 320 - tall, 62, tall))
            p.setBrush(QColor("#ffd86b" if night else "#5b6b80"))
            p.drawRect(QRectF(left + 22, 320 - tall + 18, 18, 18))


def write_film(path: Path, parts: list[tuple[int, int]]) -> None:
    lengths = random.Random(5)
    ends = [0.0]
    while ends[-1] < 200:
        ends.append(ends[-1] + lengths.uniform(2.5, 5.0))
    times = np.concatenate([np.arange(a, b, 1 / FPS) for a, b in parts])
    rate = 16000
    at = np.concatenate([np.arange(a, b, 1 / rate) for a, b in parts])
    loud = np.clip(np.sin(at * 2.1) * np.sin(at * 0.7 + 1) + 0.25, 0, 1) ** 2       # looks like speech
    loud[at < 4.5] = 0                      # the first sound: 4.5 s in the video, 1.5 s in the dub
    sound = np.random.default_rng(3).normal(0, 0.22, len(at)) * loud
    with wave.open(str(path) + ".wav", "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((np.clip(sound, -1, 1) * 32000).astype("<i2").tobytes())
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-i", str(path) + ".wav", "-r", "25", "-pix_fmt", "yuv420p",
                           "-c:v", "libx264", "-preset", "veryfast", "-c:a", "ac3", str(path)], stdin=subprocess.PIPE)
    for t in times:
        n = next(i for i, e in enumerate(ends) if e > t)
        image = QImage(W, H, QImage.Format.Format_RGB32)
        p = QPainter(image)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        draw_scene(p, n, t - ends[n - 1])
        p.end()
        ff.stdin.write(image.constBits())
    ff.stdin.close()
    if ff.wait():
        sys.exit("ffmpeg could not make the film")


# ------------------------------------------------------------------ the pictures
def shot(area: QWidget, marked: list[QWidget]) -> QImage:
    """``area`` as it looks, with a ring around the ``marked`` widgets."""
    from synchron.ui.style import color
    edge = 12                               # room for a ring at the border
    k = area.devicePixelRatio()
    image = QPixmap((area.size() + QSize(2 * edge, 2 * edge)) * k)
    image.setDevicePixelRatio(k)
    image.fill(color("bg"))
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    # not grab(): that paints Qt's own grey behind the round corners
    area.render(p, QPoint(edge, edge), QRegion(), QWidget.RenderFlag.DrawChildren)
    p.translate(edge, edge)
    p.setPen(QPen(color("mark"), 3))
    for w in marked:
        p.drawRoundedRect(QRectF(QRect(w.mapTo(area, QPoint()), w.size()).adjusted(-4, -4, 4, 4)), 9, 9)
    p.end()
    return image.toImage().convertToFormat(QImage.Format.Format_RGB888)


class Photographer:
    def __init__(self, code: str, look: str, films: Path, out: Path) -> None:
        self.app = QApplication(["tour"])
        self.code, self.look, self.out, self.films = code, look, out, films
        self.tmp = tmp = Path(tempfile.mkdtemp(prefix="synchron_tour_"))
        ini = QSettings(str(tmp / "s.ini"), QSettings.Format.IniFormat)
        ini.setValue("theme", look)
        self.ini = ini
        import synchron.i18n as i18n
        from synchron.ui import widgets, window
        i18n.QSettings = window.QSettings = lambda *_: ini          # not the user's
        widgets._settings = ini
        window.app_data_dir = lambda: tmp
        from synchron.config import load_config
        i18n.lang.set(code)
        self.w = w = window.MainWindow(load_config())
        w._autosave.timeout.disconnect()
        w._error = lambda msg: sys.exit(f"Synchron said: {msg}")
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.resize(1240, 860)
        w.show()
        w.player._audio.audioOutput().setVolume(0)
        w.set_video((films / "Film.mkv").as_posix())         # "/", as from the file dialog
        w.set_dub((films / "TV recording.mkv").as_posix())

    def wait(self, ready, what: str, seconds: float = 40) -> None:
        end = time.monotonic() + seconds
        while not ready():
            if time.monotonic() > end:
                sys.exit(f"Took too long: {what}")
            self.app.processEvents()
            time.sleep(0.01)

    def rest(self, seconds: float) -> None:
        end = time.monotonic() + seconds
        self.wait(lambda: time.monotonic() > end, "", seconds + 5)

    def move_part(self, index: int, seconds: float) -> None:
        """As with the mouse."""
        dub = self.w._dub()
        self.w.parts.press(dub.at(dub.parts()[index].start + 1), with_rest=False)
        self.w.parts.drag(seconds, 0.0)
        self.rest(0.6)

    def save(self, name: str, image: QImage) -> None:
        image.save(str(self.out / f"{name}_{self.code}_{self.look}.png"))

    def submenu(self, menu: QMenu, sub: QMenu) -> QImage:
        """An open menu with one of its submenus: they are windows of their own."""
        for m in (menu, sub):
            m.resize(m.sizeHint())
        menu.setActiveAction(sub.menuAction())
        left, right = shot(menu, []), shot(sub, [])
        k = left.devicePixelRatio()
        top = round(menu.actionGeometry(sub.menuAction()).top() * k)
        room = round(12 * k)                # what shot() leaves around each
        right = right.copy(room, 0, right.width() - room, right.height())
        beside = left.width() - room
        image = QImage(beside + right.width(), max(left.height(), top + right.height()), left.format())
        image.fill(left.pixelColor(0, 0))
        p = QPainter(image)
        for part, at in ((left, QPoint(0, 0)), (right, QPoint(beside, top))):
            part.setDevicePixelRatio(1)
            p.drawImage(at, part)
        p.end()
        return image

    def batch(self, name: str, dialog: BatchDialog, files: list[str], marked: list[QWidget]) -> None:
        """A window that works through a list: with its files, and when it is done."""
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        dialog.resize(760, dialog.minimumSizeHint().height() + 50)          # three files fit
        dialog.show()
        dialog._add(files)
        self.rest(0.3)
        self.save(f"{name}_1", shot(dialog, marked))
        done = []
        dialog._all_done = lambda: (dialog._idle(), done.append(True))       # no message box
        dialog._start()
        self.wait(lambda: done, name)
        self.rest(0.3)
        self.save(f"{name}_2", shot(dialog, []))
        dialog.close()

    def batches(self) -> None:
        from synchron.i18n import tr
        from synchron.models import ExportSettings, SyncProfile, SyncSettings
        from synchron.persistence import project_store
        from synchron.ui import window
        from synchron.ui.convert_dialog import ConvertDialog
        from synchron.ui.queue_dialog import QueueDialog
        from synchron.ui.widgets import Button
        w = self.w
        episodes, projects = [], []
        for i in (1, 2, 3):
            video = self.tmp / f"Episode {i}.mkv"
            shutil.copy(self.films / "Episode.mkv", video)
            p = SyncProfile(video_path=str(video), audio_path=str(self.films / "TV recording.mkv"),
                            sync=SyncSettings(offset_ms=(1200, -350, 800)[i - 1]),
                            export=ExportSettings(container=("mkv", "mkv", "mp4")[i - 1], copy_offset_only=i == 1,
                                                  audio_codec=("auto", "flac", "eac3")[i - 1]))
            projects.append(str(project_store.save_profile(p, self.tmp / f"Episode {i}")))
            episodes.append(str(video))
        convert = ConvertDialog(w, w.tools, window.DUB_LANGS, window.DUB_EXT, self.ini)
        convert.language.setCurrentIndex(convert.language.findData("gre"))
        self.batch("convert", convert, episodes, [convert.codec])
        queue = QueueDialog(w, w.tools, w.exporter._backend, lambda: ("", w.collect_profile()), lambda: False)
        add_open = next(b for b in queue.findChildren(Button) if b.text() == tr("queue.add_open"))
        self.batch("queue", queue, projects, [add_open])

    def run(self) -> None:
        w = self.w
        found = w.starts.found
        self.wait(lambda: found.get("video") is not None and found.get("dub") is not None, "the first sounds")
        self.rest(1.5)
        # the starts
        self.save("starts_1", shot(w.offset_section, [w.starts.match_btn]))
        w.starts.match_btn.click()          # turns the lock on too
        self.rest(0.6)
        self.save("starts_2", shot(w.offset_section, [w.starts.lock]))
        w.starts.lock.click()
        w.offset_spin.setValue(0)
        # the scenes
        w.cuts_section.set_expanded(True)
        self.rest(0.6)
        self.save("scenes_1", shot(w.cuts_section, [w.scenes_btn]))
        w.scenes_btn.click()
        self.wait(lambda: w.scene_box.match is not None, "comparing the scenes")
        self.rest(0.6)
        self.save("scenes_2", shot(w.cuts_section, [w.scene_box.list]))
        apply = shot(w.cuts_section, [w.scene_box.apply_btn])
        box = w.scene_box.list
        box.itemActivated.emit(box.item(0))
        self.wait(lambda: w.player.view._dub is not None and not w.player.view.waiting, "the dub's picture")
        self.rest(1.0)
        picture = w.player.parentWidget()
        self.save("scenes_3", shot(picture, []))
        self.save("scenes_4", apply)
        w.scene_box.apply_btn.click()
        # the dub's picture
        w.seek_to(20.0)
        self.rest(2.5)
        self.save("dubpic_1", shot(picture, [w.dub_bar.switch]))
        # the window
        for section in w.sections:
            section.set_expanded(section is w.files_section)
        w.statusBar().clearMessage()
        self.rest(0.8)
        self.save("look_1", shot(w, []))
        bar = shot(w.theme_btn.parentWidget(), [w.theme_btn])
        self.save("theme_1", bar.copy(bar.width() // 2, 0, bar.width() // 2, bar.height()))
        # the dub's picture, over the original
        w.player.view.set_over(True)
        w.offset_spin.setValue(w.offset_spin.value() + 1500)        # a little wrong: two boats
        self.rest(1.5)
        self.save("dubpic_2", shot(picture, [w.dub_bar.slider]))
        # the parts
        w._clear_cuts()
        w.player.view.set_over(False)
        w.offset_spin.setValue(0)
        # the volumes
        area = w.waveform
        area.setFixedSize(760, 330)
        area.canvas.set_zoom(3)
        self.rest(0.6)
        self.save("volume_1", shot(area, [area.gains["dub"]]))
        area.gains["dub"].setValue(8)
        self.rest(0.6)
        self.save("volume_2", shot(area, [area.gains["dub"]]))
        area.gains["dub"].setValue(0)
        area.canvas.reset_zoom()
        wave = w.waveform.canvas
        wave.setFixedSize(760, 260)
        for second in (25.0, 50.0, 75.0):
            w.seek_to(second)
            w.cut_here()
        self.rest(0.6)
        self.save("parts_1", shot(wave, []))
        self.move_part(3, 6.0)
        self.save("parts_2", shot(wave, []))
        self.move_part(3, -6.0)
        self.move_part(1, 11.0)
        self.save("parts_3", shot(wave, []))
        self.move_part(1, -11.0)
        w.parts.choose(2)
        w.parts.delete()
        self.rest(0.6)
        self.save("parts_4", shot(wave, []))
        # the export
        from synchron.core import sync_engine
        from synchron.ui.export_dialog import ExportDialog, outcome
        p = w.collect_profile()
        plan = sync_engine.build_plan(p.sync)
        dialog = ExportDialog(p.export, False, lambda ex: outcome(ex, plan, p, bool(p.sync.cuts), w.tools.ffprobe), w)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        dialog.show()
        self.rest(0.3)
        self.save("export_1", shot(dialog, []))
        dialog.close()
        area, menu = w.export_btn.parentWidget(), w.export_arrow.menu_
        menu.resize(menu.sizeHint())
        image = shot(area, [w.export_arrow])
        k = image.devicePixelRatio()
        p = QPainter(image)                 # the menu is a window of its own
        p.drawPixmap(QPoint(round(image.width() / k) - menu.width() - 26,
                            round(image.height() / k) - menu.height() - 76), menu.grab())
        p.end()
        self.save("sound_1", image.copy(0, image.height() - round(170 * k), image.width(), round(170 * k)))
        # the updates
        from synchron.updater import Release
        w.statusBar().clearMessage()
        w.updates.show_notice(Release("3.0.0", "", ""))
        self.rest(0.3)
        self.save("notice_1", shot(w.updates.notice, []))
        w.m_help.resize(w.m_help.sizeHint())
        w.m_help.setActiveAction(w.a_tour)
        self.save("tour_1", shot(w.m_help, []))
        w.m_help.setActiveAction(w.a_log)
        self.save("log_1", shot(w.m_help, []))
        self.batches()
        from synchron.ui.widgets import Section
        # the reader of Compare scenes
        self.save("reader_1", self.submenu(w.m_edit, w.m_reader))
        # the speed
        for section in w.sections:
            section.set_expanded(section in (w.files_section, w.speed_section))
        w.fps_enable.setChecked(True)
        w.audio_fps.setCurrentText("25")
        w.video_fps.setCurrentText("23.976")
        self.rest(0.8)
        self.save("fps_1", shot(w.speed_section, [w.audio_fps, w.video_fps]))
        w.fps_enable.setChecked(False)
        w.str_enable.setChecked(True)
        w.str_factor.setValue(1.0427)
        w.speed_section.findChild(Section).set_expanded(True)
        self.rest(0.8)
        self.save("speed_1", shot(w.speed_section, [w.str_factor]))
        # the audio tracks
        w.set_dub((self.films / "Two languages.mkv").as_posix())
        self.rest(0.8)
        self.save("track_1", shot(w.files_section, [w.dub_card]))
        w.set_dub((self.films / "TV recording.mkv").as_posix())
        w.set_video((self.films / "Two languages.mkv").as_posix())
        self.rest(0.8)
        self.save("vtrack_1", shot(w.files_section, [w.video_card]))
        os._exit(0)                         # nothing to save, and no waiting for the players


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    root = Path(__file__).resolve().parents[2]
    parser.add_argument("out", nargs="?", type=Path, default=root / "src/synchron/ui/images/tour")
    parser.add_argument("--one", nargs=3, metavar=("LANGUAGE", "LOOK", "FILMS"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.one:
        photographer = Photographer(args.one[0], args.one[1], Path(args.one[2]), args.out)
        sys.exit(photographer.run())
    with tempfile.TemporaryDirectory(prefix="synchron_films_") as films:
        with ProcessPoolExecutor(2) as pool:
            list(pool.map(write_film, [Path(films) / "Film.mkv", Path(films) / "TV recording.mkv"], [VIDEO, DUB]))
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(Path(films) / "TV recording.mkv"),
                        "-map", "0:v", "-map", "0:a", "-map", "0:a", "-c", "copy",
                        "-metadata:s:a:0", "language=eng", "-metadata:s:a:1", "language=gre",
                        str(Path(films) / "Two languages.mkv")], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-t", "20", "-i", str(Path(films) / "Film.mkv"),
                        "-map", "0:v", "-map", "0:a", "-map", "0:a", "-c:v", "copy", "-c:a", "dca", "-strict", "-2",
                        "-ac", "6", "-b:a", "1509k", "-metadata:s:a:0", "language=eng",
                        "-metadata:s:a:1", "language=gre", str(Path(films) / "Episode.mkv")], check=True)
        jobs = [subprocess.Popen([sys.executable, __file__, str(args.out), "--one", code, look, films])
                for code in LANGS for look in LOOKS]
        if any([j.wait() for j in jobs]):
            sys.exit("Some pictures could not be made")
    files = sorted(args.out.glob("*.png"))
    print(len(files), "pictures,", sum(f.stat().st_size for f in files) // 1024, "KB")


if __name__ == "__main__":
    main()
