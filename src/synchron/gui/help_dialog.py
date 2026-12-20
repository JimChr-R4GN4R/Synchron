"""Help dialog: settings guide, keyboard shortcuts, and credits."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QLabel, QScrollArea, QTabWidget,
    QVBoxLayout, QWidget,
)

from synchron import __version__

_SETTINGS_HTML = """
<h3>Manual Offset</h3>
<p>Shifts the dub track forward or backward in time relative to the video.
<b>Positive</b> values delay the dub (it starts later); <b>negative</b> values
advance it (it starts earlier). Use the <b>±100 ms / ±1000 ms</b> nudge buttons
for coarse adjustments and the <b>frame buttons</b> for single-frame precision.</p>

<h3>FPS Conversion</h3>
<p>Corrects timing drift caused by the dub being recorded at a different frame rate
than the video. Common case: a TV broadcast at <b>25 fps</b> dubbed for a film at
<b>23.976 fps</b>.<br>
The engine automatically calculates a <b>tempo multiplier</b>
(<code>video_fps / audio_fps</code>) and applies it so every event in the dub lands
on the correct video frame. Enable this and set the two frame rates — the live
<em>Sync Plan</em> shows the resulting tempo and end-drift.</p>

<h3>Time-Stretch</h3>
<p>Manually speed up or slow down the dub without changing its pitch (when
<em>Preserve pitch</em> is checked). A <b>tempo factor &gt; 1</b> makes the dub
faster/shorter; <b>&lt; 1</b> makes it slower/longer. Use this when the dub was
recorded at a slightly wrong speed or to fine-tune sync after FPS conversion.
On export the app uses Rubberband (if installed) for high-quality pitch-preserving
stretch, or falls back to FFmpeg <code>atempo</code>.</p>

<h3>Export Settings</h3>
<p>
<b>Container</b> — output file format: MP4 or MKV. MKV supports more codecs and
is better for archival; MP4 is more compatible with players and devices.<br>
<b>Keep original audio</b> — when checked the original video audio is kept as a
second (non-default) track, so you can switch tracks in your player.<br>
<b>Transcode video</b> — by default the video stream is <em>copied</em> without
re-encoding (fast and lossless). Enable this only if you need the video re-encoded
(e.g. to change codec). Hardware acceleration is only used when this is on.<br>
<b>HW accel</b> — encoder to use when transcoding: <em>auto</em> probes for
NVENC / QSV / VideoToolbox / AMF and picks the first available one.<br>
<b>Audio bitrate</b> — quality of the output AAC track (default 192k is transparent
for most content).
</p>

<h3>Sync Plan (live panel)</h3>
<p>Shows in real time exactly what will be applied at export: the combined tempo
multiplier, the offset in ms and frames, and how far the dub's tail will drift from
the un-conformed position. If everything is correct this panel should show all the
values you expect before you click Export.</p>

<h3>Profile vs Settings Preset</h3>
<p>
<b>Profile (.synchronproj)</b> — saves <em>everything</em>: the video path, the dub path,
all sync settings, and all export settings. Use this to resume a project later
exactly where you left it.<br>
<b>Settings Preset (.synchronpreset)</b> — saves only the sync and export settings,
<em>without</em> file paths. Use this when you have multiple episodes dubbed with
the same offset/FPS and want to apply the same settings without re-entering them.
</p>
"""

_SHORTCUTS_HTML = """
<table cellspacing="6">
<tr><th align="left">Action</th><th align="left">Shortcut</th></tr>
<tr><td>Open Video</td><td><b>Ctrl+O</b></td></tr>
<tr><td>Open Dub (MP3)</td><td><b>Ctrl+Shift+O</b></td></tr>
<tr><td>Save Profile</td><td><b>Ctrl+S</b></td></tr>
<tr><td>Load Profile</td><td><b>Ctrl+L</b></td></tr>
<tr><td>Export Settings Preset</td><td><b>Ctrl+Shift+E</b></td></tr>
<tr><td>Import Settings Preset</td><td><b>Ctrl+Shift+I</b></td></tr>
<tr><td>Export video</td><td><b>Ctrl+E</b></td></tr>
<tr><td>Play / Pause preview</td><td><b>Space</b></td></tr>
<tr><td>Offset −1000 ms</td><td><b>Ctrl+Left</b></td></tr>
<tr><td>Offset +1000 ms</td><td><b>Ctrl+Right</b></td></tr>
<tr><td>Offset −100 ms</td><td><b>Left</b></td></tr>
<tr><td>Offset +100 ms</td><td><b>Right</b></td></tr>
<tr><td>One frame back</td><td><b>Shift+Left</b></td></tr>
<tr><td>One frame forward</td><td><b>Shift+Right</b></td></tr>
<tr><td>Waveform zoom in</td><td><b>Mouse wheel</b></td></tr>
<tr><td>Waveform pan</td><td><b>Shift + Mouse wheel</b></td></tr>
<tr><td>Waveform zoom reset</td><td><b>Double-click waveform</b></td></tr>
<tr><td>Show this Help</td><td><b>F1</b></td></tr>
<tr><td>Quit</td><td><b>Ctrl+Q</b></td></tr>
</table>
"""

_ABOUT_HTML = f"""
<h2>Synchron &mdash; Video / Voice Sync</h2>
<p>Synchronize an MP4 video with an external MP3 dubbing track and export a
new file using the dubbed audio.</p>

<h3>Created by</h3>
<p style="font-size:14pt;"><b>JimChr-R4GN4R</b></p>

<p style="color:#888; font-size:9pt;">Version {__version__}</p>
"""


def _scroll_tab(html: str) -> QWidget:
    lbl = QLabel(html)
    lbl.setTextFormat(Qt.TextFormat.RichText)
    lbl.setWordWrap(True)
    lbl.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
    lbl.setContentsMargins(8, 8, 8, 8)
    scroll = QScrollArea()
    scroll.setWidget(lbl)
    scroll.setWidgetResizable(True)
    scroll.setFrameShape(scroll.Shape.NoFrame)
    w = QWidget()
    QVBoxLayout(w).addWidget(scroll)
    return w


class HelpDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Synchron Help")
        self.resize(600, 500)

        tabs = QTabWidget()
        tabs.addTab(_scroll_tab(_SETTINGS_HTML), "Settings Guide")
        tabs.addTab(_scroll_tab(_SHORTCUTS_HTML), "Shortcuts")
        tabs.addTab(_scroll_tab(_ABOUT_HTML), "About / Credits")

        btn = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        btn.rejected.connect(self.accept)

        root = QVBoxLayout(self)
        root.addWidget(tabs)
        root.addWidget(btn)
