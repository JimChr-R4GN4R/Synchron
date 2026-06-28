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

## Rebuilding after code changes

Just run `.\build_exe.ps1` again. PyInstaller will regenerate everything.
