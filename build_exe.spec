# PyInstaller spec file for Synchron
# Build with: pyinstaller build_exe.spec

import os
import sys

block_cipher = None

# SPEC is a special variable PyInstaller sets to the absolute path of this spec file.
# Using it to derive absolute paths ensures the build works from any working directory.
_here = os.path.dirname(os.path.abspath(SPEC))
_ico  = os.path.join(_here, "logo.ico")
_png  = os.path.join(_here, "logo.png")

_datas = [(os.path.join(_here, 'config'), 'config')]
if os.path.exists(_ico):
    _datas.append((_ico, "."))
if os.path.exists(_png):
    _datas.append((_png, "."))

a = Analysis(
    [os.path.join(_here, 'src', 'synchron', 'app.py')],
    pathex=[os.path.join(_here, 'src')],
    binaries=[],
    datas=_datas,
    hiddenimports=[
        "PySide6.QtMultimedia",
        "PySide6.QtMultimediaWidgets",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludedimports=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="Synchron",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=_ico if os.path.exists(_ico) else None,
)
