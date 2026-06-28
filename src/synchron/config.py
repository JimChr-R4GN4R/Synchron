"""Configuration loading and merging (TOML)."""
from __future__ import annotations

import logging
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PySide6.QtCore import QStandardPaths

log = logging.getLogger(__name__)

_DEFAULT_FILE = Path(__file__).resolve().parents[2] / "config" / "default_config.toml"


@dataclass(slots=True)
class AppConfig:
    raw: dict[str, Any] = field(default_factory=dict)

    def section(self, name: str) -> dict[str, Any]:
        return dict(self.raw.get(name, {}))

    # convenience accessors -------------------------------------------------
    @property
    def ffmpeg_path(self) -> str:
        return self.section("ffmpeg").get("ffmpeg_path", "") or ""

    @property
    def ffprobe_path(self) -> str:
        return self.section("ffmpeg").get("ffprobe_path", "") or ""


def _load_toml(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as fh:
            return tomllib.load(fh)
    except FileNotFoundError:
        return {}
    except tomllib.TOMLDecodeError as exc:
        log.error("Invalid TOML in %s: %s", path, exc)
        return {}


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for key, val in override.items():
        if isinstance(val, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], val)
        else:
            out[key] = val
    return out


def user_config_path() -> Path:
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppConfigLocation)
    return Path(base or Path.home() / ".config") / "synchron" / "config.toml"


def load_config() -> AppConfig:
    """Load defaults, overlay user config if present."""
    merged = _load_toml(_DEFAULT_FILE)
    user = user_config_path()
    if user.exists():
        log.info("Loading user config: %s", user)
        merged = _deep_merge(merged, _load_toml(user))
    return AppConfig(raw=merged)
