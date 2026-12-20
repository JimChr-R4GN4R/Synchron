"""Release notes (Markdown) from the "What's new" list in src/synchron/ui/help.py.

usage: release_notes.py VERSION        e.g. 2.0.0

Uses the entry for VERSION ("2.0.0" or "2.0"), or the "next" entry if the version has none yet. Reads the
file without importing it (no Qt needed). The English text is used.
"""
import ast
import pathlib
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
version = sys.argv[1].lstrip("v")
src = pathlib.Path(__file__).resolve().parents[2] / "src" / "synchron" / "ui" / "help.py"
tree = ast.parse(src.read_text(encoding="utf-8"))
changelog = next(ast.literal_eval(n.value) for n in tree.body
                 if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "CHANGELOG" for t in n.targets))
entries = dict(changelog)
short = ".".join(version.split(".")[:2])
items = entries.get(version) or entries.get(short) or entries.get("next")
if not items:
    sys.exit(f"No 'What's new' entry for {version} (nor 'next') in {src}")


def markdown(html: str) -> str:
    return re.sub(r"<[^>]+>", "", re.sub(r"</?b>", "**", html))


print(f"## What's new in Synchron {version}\n")
print("\n".join(f"- {markdown(english)}" for _greek, english in items))
print("""
## Download
- **Mac** (Apple Silicon): `Synchron-{v}-Mac-AppleSilicon.zip` — unzip and move Synchron.app to Applications.
  The app is not signed: the first time, macOS blocks it. On macOS 15 or newer: System Settings → Privacy & Security →
  Open Anyway; on macOS 14: right-click it → Open.
- **Windows** (64-bit): `Synchron-{v}-Windows.zip` — unzip anywhere and run `Synchron.exe`.
  Windows may warn about an unknown publisher: More info → Run anyway.

Everything is included (Python, Qt, FFmpeg); nothing else to install. `SHA256SUMS.txt` lists the files' checksums.
""".format(v=version))
