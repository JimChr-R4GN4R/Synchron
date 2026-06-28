#!/usr/bin/env python3
"""Convert logo.png to logo.ico for the Windows executable.

Usage:
  python prepare_icon.py

Requires: Pillow (pip install pillow)
Creates: logo.ico from logo.png
"""
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    print("Pillow not installed. Install with: pip install pillow")
    exit(1)

logo_path = Path("logo.png")
ico_path = Path("logo.ico")

if logo_path.exists():
    print(f"Converting {logo_path} → {ico_path}...")
    img = Image.open(logo_path).convert("RGBA")
    # ICO format: create multiple sizes (16, 32, 64, 128, 256)
    sizes = [(16, 16), (32, 32), (64, 64), (128, 128), (256, 256)]
    resized = [img.resize(size, Image.Resampling.LANCZOS) for size in sizes]
    resized[0].save(ico_path, format="ICO", sizes=sizes)
    print(f"✓ Created {ico_path}")
else:
    print(f"logo.png not found. To add a custom icon:")
    print(f"  1. Place a PNG file at: {logo_path}")
    print(f"  2. Run: python prepare_icon.py")
    print(f"  3. Run: .\\build_exe.ps1")
    print()
    print(f"For now, the exe will use the default Python icon.")
