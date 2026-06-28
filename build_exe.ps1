# PowerShell script to build Synchron.exe
# Run with: .\build_exe.ps1

Write-Host "Building Synchron.exe..."
Write-Host ""

# Install build dependencies
pip install pyinstaller pillow --quiet

# Prepare icon if logo.png exists
if (Test-Path "logo.png") {
    Write-Host "Converting logo.png to logo.ico..."
    python prepare_icon.py
} else {
    Write-Host "[INFO] No logo.png found - exe will use default Python icon"
    Write-Host "[INFO] To add a custom icon, place logo.png in the project root"
    Write-Host ""
}

# Run PyInstaller — icon is set via absolute path inside build_exe.spec
pyinstaller build_exe.spec --noconfirm

if ($LASTEXITCODE -eq 0) {
    Write-Host "[OK] Build complete!"
    Write-Host ""
    Write-Host "Executable: dist\Synchron.exe"
    Write-Host "Run it: .\dist\Synchron.exe"
} else {
    Write-Host "[FAILED] Build failed (exit code: $LASTEXITCODE)"
}
