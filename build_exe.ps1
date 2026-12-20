# PowerShell script to build Synchron.exe
# Run with: .\build_exe.ps1

Write-Host "Building Synchron.exe..."
Write-Host ""

# Install build dependencies
pip install pyinstaller --quiet

# Run PyInstaller — the committed logo.ico (16-256 px) is set inside build_exe.spec
pyinstaller build_exe.spec --noconfirm

if ($LASTEXITCODE -eq 0) {
    Write-Host "[OK] Build complete!"
    Write-Host ""
    Write-Host "Executable: dist\Synchron.exe"
    Write-Host "Run it: .\dist\Synchron.exe"
} else {
    Write-Host "[FAILED] Build failed (exit code: $LASTEXITCODE)"
}
