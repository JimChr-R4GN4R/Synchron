"""Save/load :class:`SyncProfile` documents and settings presets."""
from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path

from synchron.models import ExportSettings, SyncProfile, SyncSettings

log = logging.getLogger(__name__)

FILE_SUFFIX   = ".synchronproj"
PRESET_SUFFIX = ".synchronpreset"
_SCHEMA = 1


def _write(path: Path, doc: dict) -> None:
    """Replace the file only when the new one is complete: a full disk must not cost the project that was there."""
    new = path.with_name(f"synchron-{os.getpid()}.tmp")
    try:
        with new.open("w", encoding="utf-8") as f:
            json.dump(doc, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(new, path)
    except OSError:
        new.unlink(missing_ok=True)
        raise


def save_profile(profile: SyncProfile, path: str | Path, session: dict | None = None) -> Path:
    """``session``: what only the auto-saved session keeps."""
    p = Path(path)
    if p.suffix != FILE_SUFFIX:
        p = p.with_suffix(FILE_SUFFIX)
    profile.modified = time.time()
    doc = {"schema": _SCHEMA, "profile": profile.to_dict()}
    _write(p, doc | ({"session": session} if session else {}))
    log.info("Saved profile -> %s", p)
    return p


def load_profile(path: str | Path) -> SyncProfile:
    p = Path(path)
    doc = json.loads(p.read_text(encoding="utf-8"))
    if doc.get("schema") != _SCHEMA:
        log.warning("Profile schema %s != %s; attempting best-effort load.",
                    doc.get("schema"), _SCHEMA)
    log.info("Loaded profile <- %s", p)
    profile = SyncProfile.from_dict(doc.get("profile", {}))
    legacy = doc.get("mac") or {}          # files saved by the earlier Mac/Windows builds
    if not profile.sync.cuts and legacy.get("cuts"):
        profile.sync = SyncSettings.from_dict(profile.sync.to_dict() | {"cuts": legacy["cuts"]})
    if "copy_offset_only" in legacy:
        profile.export.copy_offset_only = bool(legacy["copy_offset_only"])
    return profile


def save_preset(sync: SyncSettings, export: ExportSettings,
                path: str | Path, name: str = "") -> Path:
    """Save only sync+export settings (no file paths) as a reusable preset."""
    p = Path(path)
    if p.suffix != PRESET_SUFFIX:
        p = p.with_suffix(PRESET_SUFFIX)
    doc = {
        "schema": _SCHEMA,
        "type": "preset",
        "name": name or p.stem,
        "created": time.time(),
        "sync": sync.to_dict(),
        "export": export.to_dict(),
    }
    _write(p, doc)
    log.info("Saved preset -> %s", p)
    return p


def load_preset(path: str | Path) -> tuple[SyncSettings, ExportSettings, str]:
    """Load a preset file; returns (SyncSettings, ExportSettings, preset_name)."""
    p = Path(path)
    doc = json.loads(p.read_text(encoding="utf-8"))
    if doc.get("type") != "preset":
        raise ValueError(f"{p.name} is not a preset file (missing type=preset).")
    name = doc.get("name", p.stem)
    sync = SyncSettings.from_dict(doc.get("sync", {}))
    export = ExportSettings.from_dict(doc.get("export", {}))
    log.info("Loaded preset '%s' <- %s", name, p)
    return sync, export, name
