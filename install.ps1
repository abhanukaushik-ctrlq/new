# link2mp3 installer (Windows PowerShell)
# Usage:
#   irm https://raw.githubusercontent.com/abhanukaushik-ctrlq/link-to-mp3/main/install.ps1 | iex

$ErrorActionPreference = "Stop"
$env:PIP_NO_CACHE_DIR = "1"
$RepoUrl = if ($env:LINK2MP3_REPO) { $env:LINK2MP3_REPO } else { "https://github.com/abhanukaushik-ctrlq/link-to-mp3.git" }
$InstallDir = if ($env:LINK2MP3_HOME) { $env:LINK2MP3_HOME } else { Join-Path $env:LOCALAPPDATA "link2mp3" }
$BinDir = Join-Path $InstallDir "bin"

function Info($msg) { Write-Host "[link2mp3] $msg" -ForegroundColor Green }
function Warn($msg) { Write-Host "[link2mp3] $msg" -ForegroundColor Yellow }
function Err($msg)  { Write-Host "[link2mp3] $msg" -ForegroundColor Red }

Info "Installing link2mp3..."

# Python
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) { $py = Get-Command py -ErrorAction SilentlyContinue }
if (-not $py) {
  Err "Python 3 is required but not found."
  Err "Install it from https://www.python.org/downloads/ or: winget install Python.Python.3.12"
  exit 1
}
$pyExe = $py.Source

# ffmpeg
$ff = Get-Command ffmpeg -ErrorAction SilentlyContinue
if (-not $ff) {
  Warn "ffmpeg not found. MP3 conversion needs ffmpeg."
  Warn "Install with: winget install Gyan.FFmpeg"
  Warn "Or download from https://ffmpeg.org/download.html and add to PATH."
}

# Install
New-Item -ItemType Directory -Force -Path $BinDir | Out-Null

$pipx = Get-Command pipx -ErrorAction SilentlyContinue
if ($pipx) {
  Info "Installing with pipx..."
  pipx install --force --pip-args="--no-cache-dir --force-reinstall" "git+$RepoUrl"
} else {
  Info "Installing into a local virtual environment..."
  $venv = Join-Path $InstallDir "venv"
  if (-not (Test-Path (Join-Path $venv "Scripts\python.exe"))) {
    & $pyExe -m venv $venv
  }
  $venvPy = Join-Path $venv "Scripts\python.exe"
  & $venvPy -m pip install --upgrade pip | Out-Null
  & $venvPy -m pip install --no-cache-dir --force-reinstall --upgrade "git+$RepoUrl"

  # shim
  $shim = Join-Path $BinDir "link2mp3.cmd"
  "@echo off`r`n`"$venv\Scripts\link2mp3.exe`" %*" | Set-Content -Path $shim -Encoding ASCII
  $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
  if ($userPath -notlike "*$BinDir*") {
    [Environment]::SetEnvironmentVariable("Path", "$userPath;$BinDir", "User")
    $env:Path = "$env:Path;$BinDir"
    Info "Added $BinDir to your user PATH."
  }
}

# Desktop integration
$cmd = Get-Command link2mp3 -ErrorAction SilentlyContinue
if ($cmd) {
  Info "Creating Desktop/Start Menu shortcuts..."
  try { & link2mp3 --install-desktop } catch { Warn "Desktop shortcut creation failed. Run: link2mp3 --install-desktop" }
} else {
  Warn "link2mp3 command not on PATH yet. Open a new terminal, then run: link2mp3 --install-desktop"
}

Write-Host ""
Info "Done!"
Info "Run:  link2mp3"
Info "The app will open at http://127.0.0.1:5000"
