"""Domain dataclasses shared across the application."""
from __future__ import annotations

import time
from dataclasses import dataclass, field, asdict
from typing import Any

# Common video frame rates supported for FPS conversion.
STANDARD_FPS: tuple[float, ...] = (23.976, 24.0, 25.0, 29.97, 30.0)


@dataclass(slots=True)
class MediaInfo:
    """Probed properties of a media file."""

    path: str
    duration: float = 0.0          # seconds
    fps: float = 25.0
    width: int = 0
    height: int = 0
    has_audio: bool = False
    has_video: bool = False
    sample_rate: int = 0
    channels: int = 0


@dataclass(slots=True)
class SyncSettings:
    """User-controlled synchronization parameters."""

    offset_ms: float = 0.0             # +: delay dub, -: advance dub
    video_fps: float = 25.0
    audio_fps: float = 25.0
    enable_fps_conversion: bool = False
    enable_time_stretch: bool = False
    stretch_factor: float = 1.0       # extra manual tempo (>1 faster, <1 slower)
    preserve_pitch: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "SyncSettings":
        return cls(**{k: v for k, v in d.items() if k in cls.__slots__})


@dataclass(slots=True)
class ExportSettings:
    """Output/encoding parameters."""

    container: str = "mp4"            # mp4 | mkv
    audio_codec: str = "aac"
    audio_bitrate: str = "192k"
    keep_original_audio: bool = False
    transcode_video: bool = False
    hwaccel: str = "auto"            # auto | none | nvenc | qsv | videotoolbox | amf
    video_quality: str = "20"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ExportSettings":
        return cls(**{k: v for k, v in d.items() if k in cls.__slots__})


@dataclass(slots=True)
class AudioPlan:
    """Resolved processing plan produced by the sync engine."""

    tempo: float                      # overall playback speed multiplier
    offset_ms: float                  # post-tempo offset
    preserve_pitch: bool

    @property
    def needs_stretch(self) -> bool:
        return abs(self.tempo - 1.0) > 1e-6

    @property
    def needs_offset(self) -> bool:
        return abs(self.offset_ms) > 1e-6


@dataclass(slots=True)
class SyncProfile:
    """A persistable project: media references + settings."""

    name: str = "Untitled"
    video_path: str = ""
    audio_path: str = ""
    sync: SyncSettings = field(default_factory=SyncSettings)
    export: ExportSettings = field(default_factory=ExportSettings)
    created: float = field(default_factory=time.time)
    modified: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "video_path": self.video_path,
            "audio_path": self.audio_path,
            "sync": self.sync.to_dict(),
            "export": self.export.to_dict(),
            "created": self.created,
            "modified": self.modified,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "SyncProfile":
        return cls(
            name=d.get("name", "Untitled"),
            video_path=d.get("video_path", ""),
            audio_path=d.get("audio_path", ""),
            sync=SyncSettings.from_dict(d.get("sync", {})),
            export=ExportSettings.from_dict(d.get("export", {})),
            created=d.get("created", time.time()),
            modified=d.get("modified", time.time()),
        )
