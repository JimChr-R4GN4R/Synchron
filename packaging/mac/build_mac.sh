#!/usr/bin/env bash
# Builds Synchron.app (macOS, Apple Silicon) from this project.
# Runs on Linux or macOS. Needs: python3 (+ pip install macholib pillow), curl, zip.
# Every download is pinned to an exact version and checked against its SHA-256.
# Usage:  packaging/mac/build_mac.sh            -> dist/Synchron-<version>-Mac-AppleSilicon.zip
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
WORK="$ROOT/build/mac"; DIST="$ROOT/dist"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/src/synchron/__init__.py")"
. "$ROOT/packaging/fetch.sh"

# Pinned downloads (version + SHA-256)
PY_TAG="20260718"; PY_VER="3.14.6"   # python-build-standalone; hash = its release's SHA256SUMS
PY_URL="https://github.com/astral-sh/python-build-standalone/releases/download/$PY_TAG/cpython-$PY_VER%2B$PY_TAG-aarch64-apple-darwin-install_only_stripped.tar.gz"
PY_SHA="5e8e0746cb0108d138f510cfbb28c4b031b9ed63bbbe3e43a34c77d4663c4fa1"
# Static FFmpeg 7.1.1 for Apple Silicon (macOS 12+), GPL, by Martin Riedl; the same version as on Windows (8.1.2, 9.0.2
# and 9.1 failed the export matrix: Opus / Vorbis). It must not be a "nonfree" build: those may not be redistributed.
# Changing it? Update FFMPEG-LICENSE.txt and .github/workflows/matrix.yml too.
FF_URL="https://ffmpeg.martin-riedl.de/download/macos/arm64/1741000090_7.1.1"
FFMPEG_SHA="e18c39a330ad783c33d6d7b47784e82a42f8acdbb497a1f73550f1bc0e830d44"
FFPROBE_SHA="4eeb4644703bed221eec72107fbe2cc1e1180a3605c53136866cf43886d0499a"

rm -rf "$WORK"; mkdir -p "$WORK/dl" "$DIST"
cd "$WORK/dl"

# 1) Python 3.14 for macOS arm64 (python-build-standalone)
fetch "$PY_URL" py.tar.gz "$PY_SHA"

# 2) Libraries (macOS wheels): exact versions and hashes from requirements.lock
pip download -q --dest whl --only-binary=:all: --python-version 3.14 --implementation cp --abi cp314 \
  --platform macosx_14_0_universal2 --platform macosx_11_0_arm64 --platform macosx_10_9_universal2 \
  --require-hashes -r "$ROOT/packaging/mac/requirements.lock"
pip install -q --no-index --find-links whl --target sp --only-binary=:all: --python-version 3.14 \
  --implementation cp --abi cp314 --platform macosx_14_0_universal2 --platform macosx_11_0_arm64 --no-deps whl/*.whl
python3 "$ROOT/packaging/tools/prune_pyside.py" sp          # keep only the Qt parts Synchron uses
python3 "$ROOT/packaging/tools/thin_macho.py" sp arm64       # drop the x86_64 halves of universal binaries
rm -rf sp/bin sp/pip sp/pip-*
# make sure every module the app needs is there (the original engine imports ffmpeg-python)
for m in PySide6 shiboken6 numpy soundfile.py cffi ffmpeg future past; do
  [ -e "sp/$m" ] || { echo "MISSING library: $m" >&2; exit 1; }
done

# 3) FFmpeg + ffprobe (static, arm64)
fetch "$FF_URL/ffmpeg.zip" ffmpeg.zip "$FFMPEG_SHA"
fetch "$FF_URL/ffprobe.zip" ffprobe.zip "$FFPROBE_SHA"
unzip -q -o ffmpeg.zip ffmpeg -d ff; unzip -q -o ffprobe.zip ffprobe -d ff
check_redistributable ff/ffmpeg ff/ffprobe

# 4) Assemble the bundle
APP="$WORK/Synchron.app"; C="$APP/Contents"; R="$C/Resources"
mkdir -p "$C/MacOS" "$R/bin"
tar xzf py.tar.gz -C "$R"
L="$R/python/lib/python3.14"
rm -rf "$L/test" "$L/idlelib" "$L/tkinter" "$L/turtledemo" "$L/ensurepip" "$R/python/include" "$R/python/share"
cp -a sp/. "$L/site-packages/"
cp ff/ffmpeg ff/ffprobe "$R/bin/"; chmod 755 "$R/bin/"*
cp "$ROOT/packaging/mac/FFMPEG-LICENSE.txt" "$R/bin/"
mkdir -p "$R/app"; cp -a "$ROOT/src/synchron" "$R/app/synchron"; cp "$ROOT/packaging/launch.py" "$R/app/"
cp -a "$ROOT/config" "$R/config"; cp "$ROOT/logo.png" "$ROOT/logo.ico" "$ROOT/LICENSE.md" "$R/"
find "$R/app" -name __pycache__ -prune -exec rm -rf {} +
find "$R/app" -name __pycache__ -prune -exec rm -rf {} +
cp "$ROOT/packaging/mac/Synchron-launcher.sh" "$C/MacOS/Synchron"; chmod 755 "$C/MacOS/Synchron"
python3 - "$ROOT/packaging/mac/Info.plist" "$C/Info.plist" "$VERSION" <<'PY'
import plistlib, sys
src, dst, ver = sys.argv[1:4]
d = plistlib.load(open(src, "rb")); d["CFBundleVersion"] = d["CFBundleShortVersionString"] = ver
plistlib.dump(d, open(dst, "wb"))
PY
cp "$ROOT/packaging/mac/Synchron.icns" "$R/Synchron.icns"
python3 "$ROOT/packaging/tools/verify_bundle.py" "$APP" "$R/python/bin/python3.14" | tail -1

# 5) Zip
find "$R/python" -name direct_url.json -delete   # pip records local build paths there
cd "$WORK" && rm -f "$DIST/Synchron-$VERSION-Mac-AppleSilicon.zip"
zip -qry -X -9 "$DIST/Synchron-$VERSION-Mac-AppleSilicon.zip" Synchron.app
echo "Done: $DIST/Synchron-$VERSION-Mac-AppleSilicon.zip"
