<div align="center">

<img src="docs/logo.jpg" width="120" alt="Link2MP3 logo" />

# Link2MP3

**A polished, local-first link-to-MP3 desktop web app.**  
Convert YouTube, YouTube Music, and Spotify track links into clean MP3 files — privately, on your own machine.

**Version:** `0.2.0` (api `4`)  
**Live site:** https://abhanukaushik-ctrlq.github.io/link-to-mp3/  
**Hosted version:** https://link2mp3-free-online.onrender.com

<p>
  <a href="#quick-start-macos"><img src="https://img.shields.io/badge/macOS-supported-111111?style=for-the-badge&logo=apple&logoColor=white" alt="macOS supported" /></a>
  <a href="#quick-start-linux"><img src="https://img.shields.io/badge/Linux-supported-111111?style=for-the-badge&logo=linux&logoColor=white" alt="Linux supported" /></a>
  <a href="#quick-start-windows-powershell"><img src="https://img.shields.io/badge/Windows-supported-111111?style=for-the-badge&logo=windows&logoColor=white" alt="Windows supported" /></a>
  <a href="#license"><img src="https://img.shields.io/badge/license-MIT-2ea44f?style=for-the-badge" alt="MIT license" /></a>
</p>

</div>

---

## Overview

Link2MP3 is a lightweight local application built for a simple workflow: paste a link, choose a filename, and save a high-quality MP3.  
It runs on `127.0.0.1`, keeps the experience fast and private, and avoids the clutter of ad-heavy converter sites.

No account, no login page — launch it and start converting right away.

## Why Link2MP3

Link2MP3 is a **free, open-source, local-first desktop app** for converting **YouTube, YouTube Music, and Spotify track links into clean MP3 files** on your own computer.

- **Private/local:** runs at `http://127.0.0.1:5000` — no cloud uploads, no accounts, no ads.
- **Cross-platform:** macOS (Intel + Apple Silicon), Linux, Windows — one-command install.
- **Works out of the box:** bundles `certifi` (TLS/SSL) and `imageio-ffmpeg` (ffmpeg fallback) so MP3 conversion works even on Macs without Homebrew ffmpeg.
- **Practical:** live progress/speed/ETA, rename before save, save to a folder or USB drive, playlist bulk download with duplicate detection.
- **Reliable conversion:** yt-dlp downloads the audio, Link2MP3 converts it with ffmpeg directly (with encoder fallbacks), so post-processing can't fail at the end.
- **Open source:** MIT license.

**Website:** https://abhanukaushik-ctrlq.github.io/link-to-mp3/  
**Source:** https://github.com/abhanukaushik-ctrlq/link-to-mp3

## Highlights

- **Local-first workflow** — runs on your machine, no hosted converter, no sign-in.
- **Multi-source support** — YouTube, YouTube Music, and Spotify track links.
- **Clean output** — rename before download and keep your library organized.
- **Live progress** — real-time status, speed, ETA, and completion feedback.
- **USB/folder output** — save directly to a selected folder or external drive.
- **Playlist mode** — load a playlist, select tracks, and skip songs already in the destination.
- **Safari-safe downloads** — direct file download from the local server (works in Safari on macOS).
- **Desktop integration** — launcher/shortcut setup for quick access.
- **Resilient networking** — retries partial downloads; automatic retry for hosted cold-starts.
- **Production-ready installer** — one-command setup for macOS, Linux, and Windows; always installs fresh code and stops stale running servers.

## Quick Start (macOS)

```bash
curl -fsSL "https://raw.githubusercontent.com/abhanukaushik-ctrlq/link-to-mp3/main/install.sh?$(date +%s)" | bash
```

The installer automatically:
- detects Homebrew (Apple Silicon + Intel) when available
- installs Python 3 (if missing)
- installs ffmpeg via Homebrew when available (otherwise the app falls back to a bundled ffmpeg)
- installs Link2MP3 in an isolated environment with no pip cache reuse (always fresh code)
- stops any old Link2MP3 server still running
- creates a desktop/app launcher (best effort)
- prints the installed version (`link2mp3 0.2.0 (api 4)`)

Then run:

```bash
link2mp3
```

Open the URL printed in the terminal — usually `http://127.0.0.1:5000`. If port `5000` is taken (common on macOS because of **AirPlay Receiver**), Link2MP3 automatically uses `http://127.0.0.1:5001` (or the next free port).

> **Updating?** Always re-run the install command, then **close old browser tabs** and use the URL printed by the terminal. You can check the installed version with `link2mp3 --version`.

### macOS manual prerequisites (if needed)

Homebrew makes setup easier, but is not strictly required — the app bundles a fallback ffmpeg and CA certificates.

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
brew install python ffmpeg
```

## Quick Start (Linux)

```bash
curl -fsSL "https://raw.githubusercontent.com/abhanukaushik-ctrlq/link-to-mp3/main/install.sh?$(date +%s)" | bash
```

The installer automatically:
- checks Python 3 and venv support
- installs **ffmpeg** via your package manager when possible (`apt`/`dnf`/`pacman`/`zypper`)
- installs Link2MP3 in an isolated local environment (fresh, no pip cache reuse)
- stops any old Link2MP3 server still running
- creates a desktop/application launcher (best effort)

### Linux manual prerequisites (if needed)

**Ubuntu/Debian**
```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip python3-full ffmpeg curl git
```

**Fedora**
```bash
sudo dnf install -y python3 python3-pip ffmpeg curl git
```

**Arch**
```bash
sudo pacman --needed -S python python-pip ffmpeg curl git
```

Then re-run the installer command above.

## Quick Start (Windows PowerShell)

```powershell
irm https://raw.githubusercontent.com/abhanukaushik-ctrlq/link-to-mp3/main/install.ps1 | iex
```

Then run:

```powershell
link2mp3
```

## How It Works

1. Launch `link2mp3` — no signup or login.
2. Paste a YouTube / YouTube Music / Spotify track URL.
3. (Optional) Fetch the title and rename the output file.
4. (Optional) Choose a destination folder (e.g., USB drive).
5. Convert and download your MP3.

Under the hood: yt-dlp downloads the best raw audio, then Link2MP3 converts it to MP3 with ffmpeg (using `libmp3lame`, with `libshine`/other fallbacks). Thumbnail/metadata post-processing is not required, so a finished download can't fail during the final step.

## Requirements

- **Python 3.9+**
- **ffmpeg** — required for MP3 conversion; installed automatically when possible, with a bundled `imageio-ffmpeg` fallback
- **yt-dlp** — installed automatically by the project
- **CA certificates** — bundled via `certifi` (fixes macOS SSL `CERTIFICATE_VERIFY_FAILED` errors)
- **macOS:** Homebrew recommended for automatic dependency setup

## Hosted Version (Render / Docker)

A free hosted instance runs in Docker at:

**https://link2mp3-free-online.onrender.com**

- Built with `Dockerfile` (ffmpeg + Node + latest yt-dlp).
- Free tier may sleep; the frontend retries while the server wakes up.
- Hosted downloads from YouTube can hit datacenter IP bot checks. For reliable downloads, use the local app; optional `YTDLP_COOKIES`, `YTDLP_COOKIES_FILE`, and `YTDLP_PROXY` env vars are supported.
- Local app supports extra env vars: `LINK2MP3_HOME`, `PORT`, `YTDLP_COOKIES`, `YTDLP_COOKIES_FILE`, `YTDLP_PROXY`.

## Manual Developer Setup

```bash
git clone https://github.com/abhanukaushik-ctrlq/link-to-mp3.git
cd link-to-mp3
python3 -m venv .venv
source .venv/bin/activate   # macOS/Linux
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -U pip
pip install --no-cache-dir -e .
link2mp3
```

Useful commands:

```bash
link2mp3 --version          # show installed version and API version
link2mp3 --no-open          # start without opening the browser
link2mp3 --port 5050        # prefer a specific port
link2mp3 --install-desktop  # (re)create desktop/start menu shortcuts
```

## Troubleshooting

- **Update didn't seem to apply / "Could not start download"** — an old server or cached browser JS was running. Re-run the install command (it stops old instances and installs fresh code), close old `127.0.0.1:5000`/`5001` tabs, then run `link2mp3` and use the printed URL. Check `link2mp3 --version` shows `0.2.0 (api 4)`; `curl -s http://127.0.0.1:5001/api/health` should show `"api_version":4`.
- **`SSL: CERTIFICATE_VERIFY_FAILED` (macOS)** — fixed in 0.2.0 by bundling `certifi` and passing the CA bundle to yt-dlp. Re-run the installer if you still see it.
- **Download reaches ~95% then fails** — fixed in 0.2.0: conversion now runs directly via ffmpeg with bundled fallbacks instead of yt-dlp post-processing.
- **`ffmpeg not found`** — the app will still try a bundled ffmpeg; for system ffmpeg install it (`brew install ffmpeg` on macOS, `sudo apt install ffmpeg` on Ubuntu/Debian) and relaunch.
- **Port 5000 busy on macOS** — that's usually AirPlay Receiver. Link2MP3 automatically switches to `5001`; use the URL the terminal prints.
- **`python3: command not found`** — install Python 3 (macOS: `brew install python`, Ubuntu/Debian: `sudo apt install python3`).
- **Homebrew not found (macOS)** — install Homebrew, then rerun the installer (or use the bundled ffmpeg fallback).
- **Apple Silicon PATH issue (macOS)** — run `eval "$(/opt/homebrew/bin/brew shellenv)"` and reopen Terminal.
- **Linux venv/pip errors** — install `python3-venv python3-full` (Ubuntu/Debian) and rerun the installer.
- **Still failing** — the UI now shows the actual HTTP error; detailed tracebacks are written to `/tmp/link2mp3-server.log`.
- **Spotify result mismatch** — use a direct YouTube/YouTube Music link for exact matching.
- **Desktop shortcut not opening** — run `link2mp3 --install-desktop`.

## Project Structure

```text
src/link2mp3/          Core application
  server.py            Flask server, jobs, yt-dlp + ffmpeg pipeline
  static/              Frontend (index.html, app.js, style.css, assets)
  desktop.py           Desktop/app shortcuts for Windows/macOS/Linux
docs/                  GitHub Pages landing site and media
Dockerfile             Hosted deployment (Render)
install.sh             macOS/Linux installer
install.ps1            Windows installer
pyproject.toml         Package metadata and dependencies
```

## Notes

- Designed for personal/local use.
- No accounts or login; everything stays on your machine.
- Please respect copyright and platform terms when downloading content.

## License

MIT © A. Bhanu Kaushik
