#!/usr/bin/env bash
# Builds the portable Windows version of Synchron from this project.
# Runs on Linux. Needs: python3 (+ pip install pefile pillow), curl, npm, zip,
# x86_64-w64-mingw32-gcc / windres (apt: gcc-mingw-w64-x86-64-win32 binutils-mingw-w64-x86-64).
# Usage:  packaging/windows/build_windows.sh   -> dist/Synchron-<version>-Windows.zip
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
WORK="$ROOT/build/windows"; DIST="$ROOT/dist"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/src/synchron/__init__.py")"
PY_TAG="20260718"; PY_VER="3.14.6"
rm -rf "$WORK"; mkdir -p "$WORK/dl" "$DIST"
cd "$WORK/dl"

# 1) Python 3.14 for Windows x64
curl -sSfL -o py.tar.gz \
  "https://github.com/astral-sh/python-build-standalone/releases/download/$PY_TAG/cpython-$PY_VER%2B$PY_TAG-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"

# 2) Libraries (Windows wheels)
pip download -q --dest whl --only-binary=:all: --python-version 3.14 --implementation cp --abi cp314 \
  --platform win_amd64 PySide6_Essentials PySide6_Addons shiboken6 numpy soundfile cffi pycparser ffmpeg-python future

# 3) FFmpeg + ffprobe for Windows
curl -sSfL -o ffmpeg.exe.gz "https://github.com/eugeneware/ffmpeg-static/releases/download/b6.1.1/ffmpeg-win32-x64.gz"
gunzip -f ffmpeg.exe.gz
npm pack -q @ffprobe-installer/win32-x64 >/dev/null && tar xzf ffprobe-installer-win32-x64-*.tgz

# 4) Assemble the portable folder
D="$WORK/Synchron"; RT="$D/runtime"
mkdir -p "$RT/bin"
tar xzf py.tar.gz -C "$RT"
SP="$RT/python/Lib/site-packages"
pip install -q --no-index --find-links whl --target "$SP" --only-binary=:all: --python-version 3.14 \
  --implementation cp --abi cp314 --platform win_amd64 --no-deps whl/*.whl
rm -rf "$SP/bin" "$SP/pip" "$SP"/pip-*
# make sure every module the app needs is there (the original engine imports ffmpeg-python)
for m in PySide6 shiboken6 numpy soundfile.py cffi ffmpeg future past; do
  [ -e "$SP/$m" ] || { echo "MISSING library: $m" >&2; exit 1; }
done
python3 "$ROOT/packaging/tools/prune_pyside_win.py" "$SP"
P="$RT/python"
rm -rf "$P/Lib/test" "$P/Lib/idlelib" "$P/Lib/tkinter" "$P/Lib/turtledemo" "$P/Lib/ensurepip" "$P/tcl" \
       "$P/include" "$P/libs" "$P/Scripts" "$P"/DLLs/_tkinter* "$P"/DLLs/tcl* "$P"/DLLs/tk*
cp ffmpeg.exe "$RT/bin/ffmpeg.exe"; cp package/ffprobe.exe "$RT/bin/ffprobe.exe"
mkdir -p "$RT/app"; cp -a "$ROOT/src/synchron" "$RT/app/synchron"; cp "$ROOT/packaging/launch.py" "$RT/app/"
cp -a "$ROOT/config" "$RT/config"; cp "$ROOT/logo.png" "$ROOT/logo.ico" "$RT/"
find "$RT/app" -name __pycache__ -prune -exec rm -rf {} +

# 5) Synchron.exe launcher (no console window)
cd "$ROOT/packaging/windows"
V4="$(echo "$VERSION" | awk -F. '{printf "%d,%d,0,0", $1, $2}')"
sed -E "s/FILEVERSION [0-9,]+/FILEVERSION $V4/; s/PRODUCTVERSION [0-9,]+/PRODUCTVERSION $V4/; s/\"[0-9]+\.[0-9]+\"/\"$VERSION\"/g" \
  launcher.rc > "$WORK/launcher.rc"
cp "$ROOT/packaging/windows/logo.ico" "$WORK/logo.ico"   # 16-256 px, sharper than the root icon
( cd "$WORK" && x86_64-w64-mingw32-windres launcher.rc -O coff -o launcher.res )
x86_64-w64-mingw32-gcc -O2 -municode -mwindows -o "$D/Synchron.exe" launcher.c "$WORK/launcher.res" -s
sed "s/SYNCHRON [0-9.]*/SYNCHRON $VERSION/g" README.txt > "$D/README.txt"

# 6) Zip
find "$RT/python" -name direct_url.json -delete   # pip records local build paths there
cd "$WORK" && Z="$DIST/Synchron-$VERSION-Windows.zip" && rm -f "$Z"
zip -qr -X -9 "$Z" Synchron
echo "Done: $Z"
