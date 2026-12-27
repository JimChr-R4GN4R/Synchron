"""The waveform keeps the 16-bit samples as they were read, and still draws them at full height."""
from __future__ import annotations

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from synchron.gui.hdwave import HD
from synchron.gui.waveform_widget import WaveformCanvas


def test_the_samples_are_not_copied_and_the_loudest_is_full_height():
    samples = np.full(32 * 20 + 5, 100, np.int16)
    samples[40] = -32768                                    # abs() of it doesn't fit in 16 bits
    samples[-1] = 16384                                     # in the last, shorter block
    hd = HD(samples, 8000)
    assert hd.raw is samples
    assert hd.l1[1] == 1 and hd.l1[-1] == 0.5 and hd.l1[0] < 0.01
    assert abs(samples[40] * hd.scale) == 1


@pytest.mark.parametrize("zoom", [1, 60, 4000])             # from the envelopes, the samples, and as a line
def test_it_is_as_high_at_every_zoom(zoom):
    QApplication.instance() or QApplication([])
    samples = np.full(8000 * 10, 500, np.int16)
    samples[-1] = 1000                                      # the loudest: all others are half as high
    hd, canvas = HD(samples, 8000), WaveformCanvas()
    canvas.resize(600, 300)
    canvas.set_video_waveform(hd.api_peaks(2000), hd.dur)
    canvas.set_detail("video", hd)
    canvas.set_zoom(zoom)
    image = canvas.grab().toImage()
    middle = image.height() / 4
    top = next(y for y in range(image.height()) if image.pixelColor(image.width() // 2, y).green() > 150)
    assert (middle - top) / (middle * 0.9) == pytest.approx(0.5, abs=0.06)
    canvas.deleteLater()
