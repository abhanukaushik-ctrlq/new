#!/usr/bin/env bash
set -euo pipefail

# link2mp3 installer (macOS / Linux)
# One command:
#   curl -fsSL https://raw.githubusercontent.com/abhanukaushik-ctrlq/link-to-mp3/main/install.sh | bash

REPO_URL="${LINK2MP3_REPO:-https://github.com/abhanukaushik-ctrlq/link-to-mp3.git}"
APP_NAME="link2mp3"
APP_LABEL="Link2MP3"
INSTALL_DIR="${LINK2MP3_HOME:-$HOME/.local/share/link2mp3}"
BIN_DIR="$HOME/.local/bin"

# Always install fresh code: never reuse cached wheels from older versions.
export PIP_NO_CACHE_DIR=1
export PIP_DISABLE_PIP_VERSION_CHECK=1

# Stop any old Link2MP3 server still running (otherwise it keeps serving stale code in memory).
stop_running() {
  pkill -f "bin/link2mp3" >/dev/null 2>&1 || true
  pkill -f "venvs/link2mp3" >/dev/null 2>&1 || true
  pkill -f " -m link2mp3" >/dev/null 2>&1 || true
  sleep 0.3
}

# Colors
if [ -t 1 ] && [ "${NO_COLOR:-}" = "" ]; then
  C_RESET=$'\033[0m'
  C_BOLD=$'\033[1m'
  C_DIM=$'\033[2m'
  C_GREEN=$'\033[38;5;42m'
  C_MINT=$'\033[38;5;79m'
  C_AMBER=$'\033[38;5;214m'
  C_RED=$'\033[38;5;203m'
  C_BLUE=$'\033[38;5;75m'
  C_GRAY=$'\033[38;5;245m'
  C_WHITE=$'\033[38;5;255m'
else
  C_RESET=""; C_BOLD=""; C_DIM=""; C_GREEN=""; C_MINT=""; C_AMBER=""; C_RED=""; C_BLUE=""; C_GRAY=""; C_WHITE=""
fi

info()  { printf "%b\n" "${C_MINT}${C_BOLD}  ▸${C_RESET} $*"; }
ok()    { printf "%b\n" "${C_GREEN}${C_BOLD}  ✔${C_RESET} $*"; }
warn()  { printf "%b\n" "${C_AMBER}${C_BOLD}  !${C_RESET} $*"; }
err()   { printf "%b\n" "${C_RED}${C_BOLD}  ✖${C_RESET} $*" >&2; }
dim()   { printf "%b\n" "${C_GRAY}    $*${C_RESET}"; }

need_cmd() { command -v "$1" >/dev/null 2>&1; }

# Spinner
SPIN_PID=""
spin_start() {
  local msg="$1"
  if [ ! -t 1 ]; then
    printf "  ... %s\n" "$msg"
    return
  fi
  local frames=("⠋" "⠙" "⠹" "⠸" "⠼" "⠴" "⠦" "⠧" "⠇" "⠏")
  (
    i=0
    while true; do
      printf "\r${C_BLUE}${C_BOLD}  %s${C_RESET} %s " "${frames[$((i % ${#frames[@]}))]}" "$msg"
      i=$((i+1))
      sleep 0.08
    done
  ) &
  SPIN_PID=$!
  disown "$SPIN_PID" 2>/dev/null || true
}

spin_stop() {
  local status="${1:-0}"
  local msg="${2:-}"
  if [ -n "$SPIN_PID" ]; then
    kill "$SPIN_PID" >/dev/null 2>&1 || true
    wait "$SPIN_PID" 2>/dev/null || true
    SPIN_PID=""
  fi
  if [ -t 1 ]; then
    printf "\r\033[2K"
  fi
  if [ -n "$msg" ]; then
    if [ "$status" -eq 0 ]; then ok "$msg"; else err "$msg"; fi
  fi
}

trap 'spin_stop 1 "Interrupted"; exit 1' INT TERM

banner() {
  printf "\n"
  printf "%b\n" "${C_MINT}${C_BOLD}  ┌──────────────────────────────────────────┐${C_RESET}"
  printf "%b\n" "${C_MINT}${C_BOLD}  │${C_RESET}${C_WHITE}${C_BOLD}        link2mp3  •  installer            ${C_RESET}${C_MINT}${C_BOLD}│${C_RESET}"
  printf "%b\n" "${C_MINT}${C_BOLD}  │${C_RESET}${C_GRAY}    YouTube / Spotify  →  MP3  (local)    ${C_RESET}${C_MINT}${C_BOLD}│${C_RESET}"
  printf "%b\n" "${C_MINT}${C_BOLD}  └──────────────────────────────────────────┘${C_RESET}"
  printf "\n"
}

has_sudo() {
  need_cmd sudo && sudo -n true >/dev/null 2>&1 && return 0
  need_cmd sudo && return 0
  return 1
}

run_sudo() {
  if [ "$(id -u)" -eq 0 ]; then
    "$@"
  elif need_cmd sudo; then
    # If stdin is not a tty (piped install), read password from /dev/tty
    if [ -t 0 ]; then
      sudo "$@"
    elif [ -r /dev/tty ]; then
      sudo "$@" < /dev/tty
    else
      sudo "$@"
    fi
  else
    return 1
  fi
}

install_ffmpeg() {
  if need_cmd ffmpeg; then
    ok "ffmpeg already installed ($(command -v ffmpeg))"
    return 0
  fi

  warn "ffmpeg not found (needed for MP3 conversion)"
  local os="$1"

  if [ "$os" = "Darwin" ]; then
    ensure_brew || true
    if need_cmd brew; then
      info "Installing ffmpeg with Homebrew..."
      if brew install ffmpeg; then ok "ffmpeg installed"; return 0; fi
    fi
    warn "Could not auto-install ffmpeg. Install manually with: brew install ffmpeg"
    return 1
  fi

  # Linux
  if need_cmd apt-get; then
    info "Installing ffmpeg with apt (may ask for your password)..."
    if run_sudo apt-get update -y >/dev/null 2>&1 && run_sudo apt-get install -y ffmpeg; then
      ok "ffmpeg installed"
      return 0
    fi
  elif need_cmd dnf; then
    info "Installing ffmpeg with dnf (may ask for your password)..."
    if run_sudo dnf install -y ffmpeg; then ok "ffmpeg installed"; return 0; fi
  elif need_cmd pacman; then
    info "Installing ffmpeg with pacman (may ask for your password)..."
    if run_sudo pacman -S --noconfirm ffmpeg; then ok "ffmpeg installed"; return 0; fi
  elif need_cmd zypper; then
    info "Installing ffmpeg with zypper..."
    if run_sudo zypper --non-interactive install ffmpeg; then ok "ffmpeg installed"; return 0; fi
  fi

  warn "Couldn't auto-install ffmpeg. Install it manually, then re-run this installer."
  dim "Ubuntu/Debian: sudo apt install -y ffmpeg"
  dim "Fedora:        sudo dnf install -y ffmpeg"
  dim "Arch:          sudo pacman -S ffmpeg"
  return 1
}

ensure_brew() {
  # Make Homebrew available on Apple Silicon / Intel macOS
  if [ "$(uname -s)" != "Darwin" ]; then
    return 0
  fi
  if need_cmd brew; then
    return 0
  fi
  for b in /opt/homebrew/bin/brew /usr/local/bin/brew; do
    if [ -x "$b" ]; then
      eval "$($b shellenv)"
      break
    fi
  done
  if need_cmd brew; then
    return 0
  fi
  warn "Homebrew was not found."
  dim "Install Homebrew first (macOS):"
  dim '  /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"'
  dim "Then re-run this installer."
  return 1
}

ensure_python() {
  local os
  os="$(uname -s || echo unknown)"

  local py=""
  if need_cmd python3; then py="python3"
  elif need_cmd python; then py="python"
  fi

  if [ -z "$py" ] && [ "$os" = "Darwin" ]; then
    if need_cmd brew; then
      info "Python 3 not found. Installing with Homebrew..."
      if brew install python >/tmp/link2mp3-brew-python.log 2>&1; then
        ok "Python installed via Homebrew"
      else
        warn "Could not auto-install Python via Homebrew (see /tmp/link2mp3-brew-python.log)"
      fi
      if need_cmd python3; then py="python3"
      elif need_cmd python; then py="python"
      fi
    fi
  fi

  if [ -z "$py" ]; then
    err "Python 3 is required but was not found."
    if [ "$os" = "Darwin" ]; then
      dim "Install Homebrew, then run: brew install python"
    else
      dim "Install with: sudo apt install -y python3 python3-venv python3-pip python3-full"
    fi
    exit 1
  fi

  # Check venv module
  if ! "$py" -m venv --help >/dev/null 2>&1; then
    warn "python3-venv is missing."
    if need_cmd apt-get; then
      info "Installing python3-venv..."
      run_sudo apt-get install -y python3-venv python3-full >/dev/null 2>&1 || true
    elif [ "$os" = "Darwin" ] && need_cmd brew; then
      info "Reinstalling Python via Homebrew to get venv/pip..."
      brew reinstall python >/tmp/link2mp3-brew-python.log 2>&1 || true
    fi
  fi

  # Ensure pip exists in venv creation context
  echo "$py"
}

install_app() {
  local py="$1"
  mkdir -p "$BIN_DIR"
  mkdir -p "$INSTALL_DIR"

  if need_cmd pipx; then
    spin_start "Installing link2mp3 with pipx"
    if pipx install --force --pip-args="--no-cache-dir --force-reinstall" "git+${REPO_URL}" >/tmp/link2mp3-install.log 2>&1; then
      spin_stop 0 "Installed with pipx"
    elif pipx install --force "git+${REPO_URL}" >/tmp/link2mp3-install.log 2>&1; then
      spin_stop 0 "Installed with pipx"
    else
      spin_stop 1 "pipx install failed (see /tmp/link2mp3-install.log)"
      dim "Falling back to local venv..."
      _install_venv "$py"
    fi
  else
    _install_venv "$py"
  fi
  # Make sure no stale server process survives, and report the installed version.
  stop_running
  local ver=""
  if need_cmd link2mp3; then
    ver="$(link2mp3 --version 2>/dev/null || true)"
  elif [ -x "$BIN_DIR/link2mp3" ]; then
    ver="$("$BIN_DIR/link2mp3" --version 2>/dev/null || true)"
  fi
  if [ -n "$ver" ]; then
    ok "Installed: $ver"
  fi
}

progress_bar() {
  local pid="$1"
  local label="$2"
  local width=28
  local i=0
  local fill=0
  local frames=("⠋" "⠙" "⠹" "⠸" "⠼" "⠴" "⠦" "⠧" "⠇" "⠏")
  if [ ! -t 1 ]; then
    wait "$pid"
    return $?
  fi
  while kill -0 "$pid" 2>/dev/null; do
    i=$((i+1))
    # ease toward 92% while running
    if [ "$fill" -lt 92 ]; then
      fill=$((fill + 2))
      if [ "$fill" -gt 92 ]; then fill=92; fi
    fi
    local filled=$((fill * width / 100))
    local empty=$((width - filled))
    local bar_filled=""
    local bar_empty=""
    local j=0
    while [ $j -lt $filled ]; do bar_filled="${bar_filled}█"; j=$((j+1)); done
    j=0
    while [ $j -lt $empty ]; do bar_empty="${bar_empty}░"; j=$((j+1)); done
    local spin="${frames[$((i % ${#frames[@]}))]}"
    printf "\r${C_BLUE}${C_BOLD}  %s${C_RESET} %s ${C_MINT}%s${C_GRAY}%s${C_RESET} ${C_WHITE}%3s%%${C_RESET} " "$spin" "$label" "$bar_filled" "$bar_empty" "$fill"
    sleep 0.09
  done
  wait "$pid"
  local rc=$?
  local final_fill=100
  local filled=$((final_fill * width / 100))
  local bar_filled=""
  local j=0
  while [ $j -lt $filled ]; do bar_filled="${bar_filled}█"; j=$((j+1)); done
  printf "\r\033[2K"
  if [ $rc -eq 0 ]; then
    printf "%b\n" "${C_GREEN}${C_BOLD}  ✔${C_RESET} ${label} ${C_MINT}${bar_filled}${C_RESET} ${C_WHITE}100%%${C_RESET}"
  else
    printf "%b\n" "${C_RED}${C_BOLD}  ✖${C_RESET} ${label} ${C_RED}failed${C_RESET}"
  fi
  return $rc
}

_install_venv() {
  local py="$1"

  printf "\n"
  printf "%b\n" "${C_GRAY}  ┌─ Install location ──────────────────────────────┐${C_RESET}"
  printf "%b\n" "${C_GRAY}  │${C_RESET} ${C_WHITE}App:${C_RESET}     ${C_MINT}${INSTALL_DIR}${C_RESET}"
  printf "%b\n" "${C_GRAY}  │${C_RESET} ${C_WHITE}Command:${C_RESET} ${C_MINT}${BIN_DIR}/link2mp3${C_RESET}"
  printf "%b\n" "${C_GRAY}  └─────────────────────────────────────────────────┘${C_RESET}"
  printf "\n"

  spin_start "Preparing local app environment"
  if [ ! -x "$INSTALL_DIR/venv/bin/python" ]; then
    "$py" -m venv "$INSTALL_DIR/venv" >/tmp/link2mp3-install.log 2>&1 || {
      spin_stop 1 "Failed to create virtual environment"
      err "Try: sudo apt install -y python3-venv python3-full"
      exit 1
    }
  fi
  spin_stop 0 "Environment ready"

  "$INSTALL_DIR/venv/bin/python" -m pip install --upgrade pip >/tmp/link2mp3-install.log 2>&1 &
  local pip_pid=$!
  progress_bar "$pip_pid" "Setting up installer" || true

  "$INSTALL_DIR/venv/bin/python" -m pip install --no-cache-dir --force-reinstall --upgrade "git+${REPO_URL}" >>/tmp/link2mp3-install.log 2>&1 &
  local install_pid=$!
  if ! progress_bar "$install_pid" "Downloading & installing Link2MP3"; then
    err "Installation failed"
    err "See log: /tmp/link2mp3-install.log"
    tail -n 20 /tmp/link2mp3-install.log >&2 || true
    exit 1
  fi

  ln -sf "$INSTALL_DIR/venv/bin/link2mp3" "$BIN_DIR/link2mp3"
  export PATH="$BIN_DIR:$PATH"
}

install_desktop_shortcuts() {
  local cmd_path=""
  if need_cmd link2mp3; then
    cmd_path="$(command -v link2mp3)"
  elif [ -x "$BIN_DIR/link2mp3" ]; then
    cmd_path="$BIN_DIR/link2mp3"
    export PATH="$BIN_DIR:$PATH"
  fi

  if [ -z "$cmd_path" ]; then
    warn "link2mp3 command not found on PATH yet."
    dim "Open a new terminal, then run: link2mp3 --install-desktop"
    return 0
  fi

  spin_start "Creating Desktop / Start Menu shortcuts"
  if "$cmd_path" --install-desktop >/tmp/link2mp3-desktop.log 2>&1; then
    spin_stop 0 "Desktop shortcut created (Start Menu/Applications ready)"
    ok "Quick access: Link2MP3 is available from Desktop/Start Menu (and taskbar/Dock where supported)"
    # Show what was created
    while IFS= read -r line; do
      [ -n "$line" ] && dim "$line"
    done < /tmp/link2mp3-desktop.log || true
  else
    spin_stop 1 "Could not auto-create shortcuts"
    dim "Run manually: link2mp3 --install-desktop"
  fi
}

ensure_path_hint() {
  case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *)
      warn "$BIN_DIR is not in your PATH in this shell."
      dim "Add it (bash/zsh):"
      dim "  echo 'export PATH=\"\$HOME/.local/bin:\$PATH\"' >> ~/.bashrc"
      dim "  source ~/.bashrc"
      ;;
  esac
}

main() {
  banner
  stop_running
  local os
  os="$(uname -s || echo unknown)"

  printf "%b\n" "${C_GRAY}  OS: ${os}   •   Install dir: ${INSTALL_DIR}${C_RESET}"
  printf "\n"

  if [ "$os" = "Darwin" ]; then
    ensure_brew || true
  fi

  local py
  py="$(ensure_python)"
  ok "Python ready ($($py --version 2>&1 | head -1))"

  install_ffmpeg "$os" || true
  install_app "$py"
  install_desktop_shortcuts
  ensure_path_hint

  printf "\n"
  printf "%b\n" "${C_GREEN}${C_BOLD}  ╭──────────────────────────────────────────╮${C_RESET}"
  printf "%b\n" "${C_GREEN}${C_BOLD}  │${C_RESET}${C_WHITE}${C_BOLD}   ✓  Link2MP3 installed successfully!    ${C_RESET}${C_GREEN}${C_BOLD}│${C_RESET}"
  printf "%b\n" "${C_GREEN}${C_BOLD}  ╰──────────────────────────────────────────╯${C_RESET}"
  printf "\n"
  printf "%b\n" "${C_WHITE}${C_BOLD}  Launch:${C_RESET}   ${C_MINT}link2mp3${C_RESET}"
  printf "%b\n" "${C_WHITE}${C_BOLD}  Browser:${C_RESET}  ${C_GRAY}http://127.0.0.1:5000${C_RESET}"
  printf "%b\n" "${C_WHITE}${C_BOLD}  Shortcut:${C_RESET} ${C_GRAY}Desktop / Start Menu / taskbar-Dock quick access${C_RESET}"
  printf "%b\n" "${C_WHITE}${C_BOLD}  Update:${C_RESET}   ${C_GRAY}re-run this same install command${C_RESET}"
  printf "\n"
  printf "%b\n" "${C_GRAY}  Tip: paste a YouTube / Spotify link, rename it, download MP3.${C_RESET}"
  printf "%b\n" "${C_AMBER}  ♥ Support:${C_RESET} ${C_GRAY}Keeping this tool free takes real cost. Please donate via the QR in the app.${C_RESET}"
  printf "\n"
}

main "$@"
