# Building Synchron.exe

## Prerequisites

- Python 3.12+
- FFmpeg + FFprobe on PATH (or set in config after first run)
- pip

## Quick build

```powershell
# Install build dependencies
pip install -r requirements-build.txt

# Run the build script
.\build_exe.ps1
```

The executable will be at `dist\Synchron.exe`.

## Manual build

```powershell
pip install pyinstaller
pyinstaller build_exe.spec --noconfirm
```

## Distributing the .exe

The `dist\Synchron` folder contains:

- `Synchron.exe` — the main executable
- All dependencies and the Python runtime

To share: zip the entire `dist\Synchron` folder (not just the .exe). Users can extract and run `Synchron.exe` directly.

**Note:** FFmpeg must still be on the user's PATH. You can either:

1. Ask users to install FFmpeg separately (via `choco install ffmpeg` on Windows, or from ffmpeg.org)
2. Bundle FFmpeg binaries in `dist\Synchron\ffmpeg` and set the path in the app's config — contact me if you want that approach

## Portable packages with FFmpeg included (macOS and Windows)

`packaging/` builds self-contained packages — Python, Qt and FFmpeg inside, nothing to install, FFmpeg
not needed on PATH:

```bash
packaging/mac/build_mac.sh            # -> dist/Synchron-<version>-Mac-AppleSilicon.zip  (Synchron.app)
packaging/windows/build_windows.sh    # -> dist/Synchron-<version>-Windows.zip           (Synchron.exe + runtime)
```

Both run on Linux (the Mac one also on macOS). They need `python3` with `pip install macholib pefile pillow`,
`curl` and `zip` (`unzip` for Windows); the Windows one also MinGW (`x86_64-w64-mingw32-gcc`, `windres`).
Every download is pinned to an exact version and checked against its SHA-256 (the build stops on a
mismatch): python-build-standalone, FFmpeg (Windows: gyan.dev 7.1.1 build, Mac: a static arm64 build — set
`FFMPEG_URL` / `FFMPEG_SHA256` to use another one) and the Python libraries, which are listed with their
hashes in `packaging/<os>/requirements.lock` and installed with `pip --require-hashes`. The scripts keep only
the Qt parts the app uses and write a small `Synchron.exe` launcher (no console window). The version comes
from `src/synchron/__init__.py`.

Check a built package starts with only what it contains:

```bash
python packaging/tools/startup_check.py <package site-packages> <package app folder>
```

The Mac app is not signed: the first time, right-click → Open, or run
`xattr -dr com.apple.quarantine /Applications/Synchron.app`.

## Rebuilding after code changes

Just run `.\build_exe.ps1` again. PyInstaller will regenerate everything.
