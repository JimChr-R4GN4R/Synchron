"""Prune a Windows PySide6 install down to what Synchron needs (DLL import closure).

Usage: python prune_pyside_win.py <site-packages>
"""
import os, shutil, sys
import pefile

SP = sys.argv[1]
PS = os.path.join(SP, "PySide6")
KEEP_MODULES = {"QtCore", "QtGui", "QtWidgets", "QtMultimedia", "QtMultimediaWidgets", "QtNetwork"}
KEEP_PLUGIN_DIRS = {"platforms", "multimedia", "styles", "imageformats", "iconengines", "tls",
                    "networkinformation", "generic"}

def imports(path):
    try:
        pe = pefile.PE(path, fast_load=True)
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
                                               pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"]])
    except Exception:
        return set()
    out = set()
    for attr in ("DIRECTORY_ENTRY_IMPORT", "DIRECTORY_ENTRY_DELAY_IMPORT"):
        for e in getattr(pe, attr, []):
            out.add(e.dll.decode(errors="ignore").lower())
    return out

# 1) drop tool executables, unused modules, stubs, qml, translations (keep qtbase/qtmultimedia)
for f in os.listdir(PS):
    p = os.path.join(PS, f)
    low = f.lower()
    if low.endswith(".exe"):
        os.remove(p); continue
    if low.endswith(".pyd") and f.split(".")[0] not in KEEP_MODULES:
        os.remove(p); continue
    if low.endswith(".pyi") or low.startswith("pyside6qml"):   # QML support is not used
        os.remove(p); continue
for d in ("qml", "metatypes", "include", "typesystems", "glue", "scripts", "doc", "resources"):
    shutil.rmtree(os.path.join(PS, d), ignore_errors=True)
plug = os.path.join(PS, "plugins")
for d in os.listdir(plug):
    if d not in KEEP_PLUGIN_DIRS:
        shutil.rmtree(os.path.join(plug, d))
for f in os.listdir(os.path.join(plug, "platforms")):
    if f.lower() not in ("qwindows.dll", "qminimal.dll", "qoffscreen.dll"):
        os.remove(os.path.join(plug, "platforms", f))
pdf = os.path.join(plug, "imageformats", "qpdf.dll")   # needs Qt6Pdf, which is not shipped
if os.path.exists(pdf):
    os.remove(pdf)
tr = os.path.join(PS, "translations")
if os.path.isdir(tr):
    for f in os.listdir(tr):
        if not (f.startswith("qtbase_") or f.startswith("qtmultimedia_")):
            os.remove(os.path.join(tr, f))

# 2) closure over DLLs that live in the PySide6 folder
local = {f.lower(): f for f in os.listdir(PS) if f.lower().endswith(".dll")}
roots = [os.path.join(PS, f) for f in os.listdir(PS) if f.lower().endswith(".pyd")]
roots += [os.path.join(SP, "shiboken6", f) for f in os.listdir(os.path.join(SP, "shiboken6"))
          if f.lower().endswith((".pyd", ".dll"))]
for dp, _, fs in os.walk(plug):
    roots += [os.path.join(dp, f) for f in fs if f.lower().endswith(".dll")]
keep, todo, seen = set(), list(roots), set()
while todo:
    p = todo.pop()
    if p in seen:
        continue
    seen.add(p)
    for dll in imports(p):
        if dll in local and dll not in keep:
            keep.add(dll)
            todo.append(os.path.join(PS, local[dll]))
# runtime DLLs Qt loads dynamically (not via imports)
for f in local:
    if f.startswith(("msvcp", "vcruntime", "concrt", "pyside6.abi3", "opengl32sw", "d3dcompiler")) or \
       f.startswith(("avcodec", "avformat", "avutil", "swresample", "swscale")):
        keep.add(f)
removed = 0
for f_low, f in local.items():
    if f_low not in keep:
        os.remove(os.path.join(PS, f)); removed += 1
print("kept:", sorted(keep))
print("removed", removed, "DLLs")
