param([string]$Python = "python")
$ErrorActionPreference='Stop'
Push-Location $PSScriptRoot
try {
    & $Python -m PyInstaller --clean --noconfirm --windowed --onefile --noupx --name CodexBridge --icon bridge.ico --add-data "bridge.ico:." --add-data "NOTICES.txt:." --add-data "deepseek.json:." --hidden-import win32timezone --collect-all truststore --copy-metadata aiohttp main.py
    if ($LASTEXITCODE -ne 0) {throw "Build failed"}
} finally {
    Pop-Location
}
