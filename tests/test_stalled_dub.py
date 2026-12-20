"""If the dub's sound stops moving while the picture plays, the preview starts the sound again,
instead of moving the picture back to it over and over (the same spot repeating forever)."""
from __future__ import annotations

import pytest
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import QApplication

from synchron.gui.player_widget import _DRIFT_PERSIST, PreviewPlayer

PLAYING = QMediaPlayer.PlaybackState.PlayingState
PAUSED = QMediaPlayer.PlaybackState.PausedState
STEP = 150                                      # ms between drift checks


class FakePlayer:
    def __init__(self, pos=0, dur=0):
        self.pos, self.dur, self.state = pos, dur, PLAYING
        self.seeks: list[int] = []

    def playbackState(self):
        return self.state

    def position(self):
        return self.pos

    def duration(self):
        return self.dur

    def setPosition(self, ms):
        self.pos = int(ms)
        self.seeks.append(int(ms))

    def play(self):
        self.state = PLAYING

    def pause(self):
        self.state = PAUSED


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def player(video_pos, audio_pos):
    p = PreviewPlayer()
    p._video, p._audio = FakePlayer(video_pos), FakePlayer(audio_pos, dur=3_600_000)
    return p


def test_stuck_sound_is_restarted_and_the_picture_keeps_going(app):
    p = player(5000, 5000)
    for _ in range(12):                         # the picture plays on, the sound stays at 5000
        p._video.pos += STEP
        if not p._audio.seeks:
            p._audio.pos = 5000
        p._correct_drift()
    assert p._video.seeks == []                 # never sent back to where Play was pressed
    assert p._audio.seeks, "the sound was not started again"
    assert 5000 < p._audio.seeks[0] <= p._video.pos  # where the picture is, not where the sound stuck
    assert p._audio.state == PLAYING


def test_sound_that_moves_again_is_left_alone(app):
    p = player(5000, 5000)
    for _ in range(_DRIFT_PERSIST + 1):
        p._video.pos += STEP
        p._correct_drift()                      # stuck at 5000 until restarted
    n = len(p._audio.seeks)
    assert n == 1
    for _ in range(20):                         # from now on both move together
        p._video.pos += STEP
        p._audio.pos += STEP
        p._correct_drift()
    assert len(p._audio.seeks) == n and p._video.seeks == []


def test_real_drift_still_moves_the_picture(app):
    # the sound plays, but 500 ms behind: as before, the picture follows the sound (no stutter)
    p = player(10_000, 9_500)
    for _ in range(_DRIFT_PERSIST):
        p._video.pos += STEP
        p._audio.pos += STEP
        p._correct_drift()
    assert p._video.seeks and abs(p._video.seeks[-1] - p._audio.pos) <= 1
    assert p._audio.seeks == []


def test_small_jitter_does_nothing(app):
    p = player(10_000, 10_000)
    for i in range(20):
        p._video.pos += STEP
        p._audio.pos += STEP + (40 if i % 2 else -40)
        p._correct_drift()
    assert p._video.seeks == [] and p._audio.seeks == []


def test_play_forgets_the_last_position(app):
    p = player(5000, 5000)
    p._last_audio_pos, p._stall_hits = 5000, 2
    p._video.state = PAUSED
    p.play()
    assert p._last_audio_pos is None and p._stall_hits == 0
