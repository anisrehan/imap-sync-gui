$ErrorActionPreference = 'Stop'

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvDir = Join-Path $ScriptDir '.venv'
$VenvPyInstaller = Join-Path $ScriptDir '.venv\Scripts\pyinstaller.exe'

if (-not (Test-Path $VenvPyInstaller) -and -not (Get-Command pyinstaller -ErrorAction SilentlyContinue)) {
    Write-Host "PyInstaller not found. Setting up virtual environment..."
    if (-not (Test-Path $VenvDir)) {
        py -3 -m venv $VenvDir
    }
    & (Join-Path $VenvDir 'Scripts\pip.exe') install -r (Join-Path $ScriptDir 'requirements.txt')
}

$PyInstaller = if (Test-Path $VenvPyInstaller) { $VenvPyInstaller } else { 'pyinstaller' }

& $PyInstaller --noconfirm --clean (Join-Path $ScriptDir 'imap-sync-gui.spec')
