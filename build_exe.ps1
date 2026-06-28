# PowerShell script to build Synchron.exe
# Run with: .\build_exe.ps1

Write-Host "Building Synchron.exe..."

# Install PyInstaller if not present
pip install pyinstaller --quiet

# Run PyInstaller
pyinstaller build_exe.spec --noconfirm

if ($LASTEXITCODE -eq 0) {
    Write-Host "[OK] Build complete!"
    Write-Host ""
    Write-Host "Executable: dist\Synchron.exe"
    Write-Host "Run it: .\dist\Synchron.exe"
} else {
    Write-Host "[FAILED] Build failed (exit code: $LASTEXITCODE)"
}
