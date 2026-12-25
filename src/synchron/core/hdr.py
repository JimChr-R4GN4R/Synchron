"""HDR video in the colours of a normal screen."""
from __future__ import annotations

HDR_CURVES = ("smpte2084", "arib-std-b67")      # as ffprobe calls them: HDR10 / Dolby Vision, HLG

# Without this, HDR looks washed out. (setparams: some files name only the brightness curve, and zscale stops without
# the rest)
HDR_COLOURS = ("setparams=color_primaries=bt2020:colorspace=bt2020nc,"
               "zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=709,tonemap=mobius:desat=0,zscale=t=709:m=709:r=tv,")
HDR_FILTER = "format=yuv420p10," + HDR_COLOURS          # for the pictures of a video
