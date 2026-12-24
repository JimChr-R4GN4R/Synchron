#!/usr/bin/env bash
# Builds the portable Windows version of Synchron from this project.
# Runs on Linux. Needs: python3 (+ pip install pefile pillow), curl, unzip, zip,
# x86_64-w64-mingw32-gcc / windres (apt: gcc-mingw-w64-x86-64-win32 binutils-mingw-w64-x86-64).
# Usage:  packaging/windows/build_windows.sh   -> dist/Synchron-<version>-Windows.zip
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
WORK="$ROOT/build/windows"; DIST="$ROOT/dist"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/src/synchron/__init__.py")"
. "$ROOT/packaging/fetch.sh"

# Pinned downloads (version + SHA-256)
PY_TAG="20260718"; PY_VER="3.14.6"   # python-build-standalone; hash = its release's SHA256SUMS
PY_URL="https://github.com/astral-sh/python-build-standalone/releases/download/$PY_TAG/cpython-$PY_VER%2B$PY_TAG-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"
PY_SHA="0c5c9f231704fb49149bc8f2b9d9dbe43eeaf6c54f362ef0fc2066ce64b4d10f"
# FFmpeg 7.1.1 "essentials" build by gyan.dev (linked from ffmpeg.org), GitHub mirror
FF_VER="7.1.1"
FF_URL="https://github.com/GyanD/codexffmpeg/releases/download/$FF_VER/ffmpeg-$FF_VER-essentials_build.zip"
FF_SHA="04861d3339c5ebe38b56c19a15cf2c0cc97f5de4fa8910e4d47e5e6404e4a2d4"

rm -rf "$WORK"; mkdir -p "$WORK/dl" "$DIST"
cd "$WORK/dl"

# 1) Python 3.14 for Windows x64
fetch "$PY_URL" py.tar.gz "$PY_SHA"

# 2) Libraries (Windows wheels): exact versions and hashes from requirements.lock
pip download -q --dest whl --only-binary=:all: --python-version 3.14 --implementation cp --abi cp314 \
  --platform win_amd64 --require-hashes -r "$ROOT/packaging/windows/requirements.lock"

# 3) FFmpeg + ffprobe for Windows
fetch "$FF_URL" ffmpeg.zip "$FF_SHA"
unzip -q -j -o ffmpeg.zip "ffmpeg-$FF_VER-essentials_build/bin/ffmpeg.exe" "ffmpeg-$FF_VER-essentials_build/bin/ffprobe.exe" \
  "ffmpeg-$FF_VER-essentials_build/LICENSE" -d ff
check_redistributable ff/ffmpeg.exe ff/ffprobe.exe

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
cp ff/ffmpeg.exe ff/ffprobe.exe "$RT/bin/"; cp ff/LICENSE "$RT/bin/FFMPEG-LICENSE.txt"
mkdir -p "$RT/app"; cp -a "$ROOT/src/synchron" "$RT/app/synchron"; cp "$ROOT/packaging/launch.py" "$RT/app/"
cp -a "$ROOT/config" "$RT/config"; cp "$ROOT/logo.png" "$ROOT/logo.ico" "$RT/"
find "$RT/app" -name __pycache__ -prune -exec rm -rf {} +

# 5) Synchron.exe launcher (no console window) + pythonw.exe under Synchron's name, with the same manifest
cd "$ROOT/packaging/windows"
V4="$(echo "$VERSION" | awk -F. '{printf "%d,%d,0,0", $1, $2}')"
sed -E "s/FILEVERSION [0-9,]+/FILEVERSION $V4/; s/PRODUCTVERSION [0-9,]+/PRODUCTVERSION $V4/; s/\"[0-9]+\.[0-9]+\"/\"$VERSION\"/g" \
  launcher.rc > "$WORK/launcher.rc"
cp "$ROOT/logo.ico" "$WORK/logo.ico"   # the .exe icon
sed -n '/<assembly /,/<\/assembly>/p' "$P/pythonw.exe" > "$WORK/pythonw.manifest"
( cd "$WORK" && x86_64-w64-mingw32-windres launcher.rc -O coff -o launcher.res )
x86_64-w64-mingw32-gcc -O2 -municode -mwindows -o "$P/Synchron.exe" pythonw.c "$WORK/launcher.res" "$P/python314.dll" -s
rm "$P/pythonw.exe"
x86_64-w64-mingw32-gcc -O2 -municode -mwindows -o "$D/Synchron.exe" launcher.c "$WORK/launcher.res" -s
sed -e "s/SYNCHRON /SYNCHRON $VERSION /" -e "s/FFmpeg [0-9.]* (GPL)/FFmpeg $FF_VER (GPL)/" README.txt > "$D/README.txt"
cp "$ROOT/LICENSE.md" "$D/LICENSE.txt"

# 6) Zip
find "$RT/python" -name direct_url.json -delete   # pip records local build paths there
cd "$WORK" && Z="$DIST/Synchron-$VERSION-Windows.zip" && rm -f "$Z"
zip -qr -X -9 "$Z" Synchron
echo "Done: $Z"
