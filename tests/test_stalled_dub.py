"""A dub sound that stops moving is started again, instead of the picture jumping back to it forever."""
from __future__ import annotations

import pytest
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import QApplication

from synchron.gui.player_widget import PreviewPlayer

PLAYING = QMediaPlayer.PlaybackState.PlayingState


class Fake:
    def __init__(self, pos):
        self.pos, self.seeks = pos, []

    def playbackState(self):
        return PLAYING

    def position(self):
        return self.pos

    def duration(self):
        return 3_600_000

    def setPosition(self, ms):
        self.pos = int(ms)
        self.seeks.append(int(ms))

    def play(self):
        pass

    def pause(self):
        pass


def checks(audio_moves, n=6):
    QApplication.instance() or QApplication([])
    p = PreviewPlayer()
    p._video, p._audio = Fake(10_000), Fake(9_500 if audio_moves else 10_000)
    for _ in range(n):
        p._video.pos += 150
        if audio_moves:
            p._audio.pos += 150
        p._correct_drift()
    return p._video.seeks, p._audio.seeks


def test_stopped_sound_is_restarted_and_the_picture_keeps_going():
    video, audio = checks(audio_moves=False)
    assert video == [] and audio and audio[0] > 10_000


def test_sound_that_plays_late_still_moves_the_picture():
    video, audio = checks(audio_moves=True)
    assert video and audio == []


@pytest.mark.parametrize("start", [lambda p: p.play(), lambda p: p.swap_audio("new.wav")])
def test_play_and_a_new_dub_forget_the_old_position(start):
    QApplication.instance() or QApplication([])
    p = PreviewPlayer()
    p._last_audio_pos, p._drift_hits = 10_000, 2
    start(p)
    assert (p._last_audio_pos, p._drift_hits) == (-1, 0)
