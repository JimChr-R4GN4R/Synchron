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
mismatch): python-build-standalone, FFmpeg (Windows: gyan.dev 7.1.1 build, Mac: Martin Riedl's static
arm64 7.1.1 build; both GPL, and the build stops if FFmpeg is a "nonfree" one, which may not be redistributed) and the Python libraries, which are listed with their
hashes in `packaging/<os>/requirements.lock` and installed with `pip --require-hashes`. The scripts keep only
the Qt parts the app uses and write a small `Synchron.exe` launcher (no console window). The version comes
from `src/synchron/__init__.py`.

Check a built package starts with only what it contains:

```bash
python packaging/tools/startup_check.py <package site-packages> <package app folder>
```

The Mac app is not signed: the first time, System Settings → Privacy & Security → Open Anyway (macOS 15+;
right-click → Open on macOS 14), or run `xattr -dr com.apple.quarantine /Applications/Synchron.app`.
The user-facing steps are in the README (*Download*).

## Making a release (GitHub Actions)

`.github/workflows/release.yml` builds both portable packages on GitHub, starts each one on a real Mac and a
real Windows machine (`packaging/tools/smoke_test.py`), and on a version tag puts them in a **draft** release.

1. Set `__version__` in `src/synchron/__init__.py` (e.g. `2.0.0`) and, in `src/synchron/ui/help.py`, rename the
   `"next"` list of "What's new" to that version; the same for `"next"` in `src/synchron/ui/tour.py` (the pictures
   shown once after an update; `python packaging/tools/make_tour_images.py` makes them again). Merge to `main`.
2. Tag and push: `git tag v2.0.0 && git push origin v2.0.0` (the tag must match `__version__`).
3. When the workflow is done, open the draft under **Releases**, check the notes (made from "What's new") and the
   two zips, and press **Publish**. Published releases are what the app's update check sees.

A test build without a release: Actions → **Release builds** → Run workflow (the zips are under the run's
artifacts). Pull requests that change `packaging/` are built and started the same way.

## Rebuilding after code changes

Just run `.\build_exe.ps1` again. PyInstaller will regenerate everything.
