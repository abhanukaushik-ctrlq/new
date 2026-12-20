from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

APP_NAME = "Link2MP3"
APP_ID = "link2mp3"
APP_COMMENT = "Paste a YouTube/Spotify link and download MP3"
APP_EXEC = "link2mp3"


def _is_windows() -> bool:
    return platform.system().lower() == "windows"


def _is_mac() -> bool:
    return platform.system().lower() == "darwin"


def _is_linux() -> bool:
    return platform.system().lower() == "linux"


def _find_command() -> str:
    # Prefer installed command on PATH
    for name in ("link2mp3", "link2mp3.exe"):
        p = shutil.which(name)
        if p:
            return p
    # Fallback to current python -m
    return f'"{sys.executable}" -m link2mp3'


def _write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _linux_icon_svg() -> str:
    return """<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 256 256">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#1f6a54"/>
      <stop offset="100%" stop-color="#2f8a6f"/>
    </linearGradient>
  </defs>
  <rect x="16" y="16" width="224" height="224" rx="56" fill="url(#bg)"/>
  <g fill="none" stroke="#F7FAF8" stroke-width="10" stroke-linecap="round" stroke-linejoin="round">
    <path d="M92 168V78l74-14v90"/>
    <circle cx="74" cy="168" r="18" fill="#F7FAF8" stroke="none"/>
    <circle cx="148" cy="154" r="18" fill="#F7FAF8" stroke="none"/>
    <path d="M188 96v44m0 0 16-16m-16 16-16-16" stroke="#EAF5F1"/>
  </g>
</svg>
"""


def install_linux() -> list[str]:
    created: list[str] = []
    home = Path.home()
    # Prefer bundled icon.png, fall back to generated SVG
    icon_dir = home / ".local" / "share" / "icons" / "hicolor" / "256x256" / "apps"
    icon_dir.mkdir(parents=True, exist_ok=True)
    icon_path = icon_dir / f"{APP_ID}.png"
    bundled = Path(__file__).resolve().parent / "static" / "icon.png"
    if bundled.exists():
        shutil.copy2(bundled, icon_path)
    else:
        # fallback svg
        icon_path = home / ".local" / "share" / "icons" / "hicolor" / "scalable" / "apps" / f"{APP_ID}.svg"
        _write_text(icon_path, _linux_icon_svg())
    created.append(str(icon_path))

    exec_cmd = _find_command()
    # Wrapper script for reliable GUI launching (sets PATH, logs errors)
    bin_dir = home / ".local" / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    launcher = bin_dir / "link2mp3-desktop"
    log_dir = home / ".local" / "share" / "link2mp3"
    log_dir.mkdir(parents=True, exist_ok=True)
    launcher_script = "#!/usr/bin/env bash\n"
    launcher_script += "export PATH=\"$HOME/.local/bin:$HOME/.nvm/versions/node/*/bin:/usr/local/bin:/usr/bin:/bin:$PATH\"\n"
    launcher_script += f'LOG="{log_dir}/launcher.log"\n'
    launcher_script += f'mkdir -p "{log_dir}"\n'
    launcher_script += 'echo "---- $(date) ----" >> "$LOG"\n'
    launcher_script += f'exec {exec_cmd} >>"$LOG" 2>&1\n'
    _write_text(launcher, launcher_script)
    os.chmod(launcher, 0o755)
    created.append(str(launcher))

    desktop_entry = f"""[Desktop Entry]
Type=Application
Version=1.0
Name={APP_NAME}
Comment={APP_COMMENT}
Exec={launcher}
Icon={icon_path}
Terminal=false
Categories=AudioVideo;Audio;Utility;
Keywords=mp3;youtube;spotify;download;music;
StartupNotify=true
"""
    apps_dir = home / ".local" / "share" / "applications"
    desktop_path = apps_dir / f"{APP_ID}.desktop"
    _write_text(desktop_path, desktop_entry)
    os.chmod(desktop_path, 0o755)
    created.append(str(desktop_path))

    # Desktop shortcut (common Desktop dirs)
    for desk_name in ("Desktop", "Desktop"):
        desk = home / desk_name
        if desk.exists() and desk.is_dir():
            desk_file = desk / f"{APP_ID}.desktop"
            try:
                shutil.copy2(desktop_path, desk_file)
                os.chmod(desk_file, 0o755)
                created.append(str(desk_file))
                break
            except Exception:
                pass

    # Try to update desktop database (optional)
    for cmd in (["update-desktop-database", str(apps_dir)], ["xdg-desktop-menu", "forceupdate"]):
        try:
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        except Exception:
            pass

    # Try to pin to GNOME favorites (best-effort)
    try:
        if shutil.which("gsettings"):
            schema = "org.gnome.shell"
            key = "favorite-apps"
            r = subprocess.run(
                ["gsettings", "get", schema, key],
                capture_output=True, text=True, check=False
            )
            if r.returncode == 0:
                raw = r.stdout.strip()
                # raw like ['firefox.desktop', ...]
                if raw.startswith("[") and raw.endswith("]"):
                    import ast
                    favs = ast.literal_eval(raw)
                    desktop_id = f"{APP_ID}.desktop"
                    if desktop_id not in favs:
                        favs.append(desktop_id)
                        subprocess.run(
                            ["gsettings", "set", schema, key, str(favs)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False
                        )
                        created.append("gnome-favorites:pinned")
    except Exception:
        pass

    # KDE taskbar pin is not reliably scriptable; .desktop in applications is the key part.
    return created


def install_mac() -> list[str]:
    created: list[str] = []
    home = Path.home()
    app_dir = Path("/Applications") / f"{APP_NAME}.app"
    # Fall back to ~/Applications if /Applications not writable
    if not os.access("/Applications", os.W_OK):
        app_dir = home / "Applications" / f"{APP_NAME}.app"

    contents = app_dir / "Contents"
    macos_dir = contents / "MacOS"
    resources = contents / "Resources"
    macos_dir.mkdir(parents=True, exist_ok=True)
    resources.mkdir(parents=True, exist_ok=True)

    exec_cmd = _find_command()
    # Launcher script
    launcher = macos_dir / APP_ID
    script = f"""#!/bin/bash
exec "{exec_cmd}" "$@"
"""
    # If exec_cmd contains spaces/args, handle simply
    if exec_cmd.startswith('"') and exec_cmd.endswith('"'):
        script = f"""#!/bin/bash
exec {exec_cmd} "$@"
"""
    else:
        script = f"""#!/bin/bash
exec {exec_cmd} "$@"
"""
    _write_text(launcher, script)
    os.chmod(launcher, 0o755)
    created.append(str(launcher))

    info_plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>{APP_NAME}</string>
  <key>CFBundleDisplayName</key><string>{APP_NAME}</string>
  <key>CFBundleIdentifier</key><string>com.link2mp3.app</string>
  <key>CFBundleVersion</key><string>0.1.0</string>
  <key>CFBundleShortVersionString</key><string>0.1.0</string>
  <key>CFBundleExecutable</key><string>{APP_ID}</string>
  <key>CFBundlePackageType</key><string>APPL</string>
</dict>
</plist>
"""
    _write_text(contents / "Info.plist", info_plist)
    created.append(str(contents / "Info.plist"))

    # Try to add to Dock (best-effort)
    try:
        subprocess.run([
            "osascript", "-e",
            f'tell application "System Events" to make login item at end with properties {{path:"{app_dir}", hidden:false}}'
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        # Dock persistent-apps is fiddly; use dockutil if present
        if shutil.which("dockutil"):
            subprocess.run(["dockutil", "--add", str(app_dir), "--no-restart"], check=False)
            subprocess.run(["killall", "Dock"], check=False)
            created.append("dock:pinned")
    except Exception:
        pass

    return created


def install_windows() -> list[str]:
    created: list[str] = []
    # Use PowerShell to create shortcuts on Desktop and Start Menu
    exec_cmd = _find_command()
    # Resolve to a command we can run from a shortcut. Prefer link2mp3.exe on PATH.
    target = shutil.which("link2mp3.exe") or shutil.which("link2mp3") or exec_cmd

    ps = r'''
$ErrorActionPreference = "SilentlyContinue"
$WshShell = New-Object -ComObject WScript.Shell
$target = "''' + target.replace("'", "''") + r'''"
$desktop = [Environment]::GetFolderPath("Desktop")
$startMenu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"

# Desktop shortcut
$lnk1 = $WshShell.CreateShortcut((Join-Path $desktop "Link2MP3.lnk"))
$lnk1.TargetPath = $target
$lnk1.WorkingDirectory = $env:USERPROFILE
$lnk1.Description = "Link2MP3 - YouTube/Spotify to MP3"
$lnk1.Save()
Write-Output ("CREATED:" + $lnk1.FullName)

# Start Menu shortcut
$lnk2 = $WshShell.CreateShortcut((Join-Path $startMenu "Link2MP3.lnk"))
$lnk2.TargetPath = $target
$lnk2.WorkingDirectory = $env:USERPROFILE
$lnk2.Description = "Link2MP3 - YouTube/Spotify to MP3"
$lnk2.Save()
Write-Output ("CREATED:" + $lnk2.FullName)

# Best-effort taskbar pin (works on some Windows configs)
try {
  $shell = New-Object -ComObject Shell.Application
  $folder = $shell.Namespace((Split-Path $lnk2.FullName))
  $item = $folder.ParseName((Split-Path $lnk2.FullName -Leaf))
  $verb = $item.Verbs() | Where-Object { $_.Name -match 'Pin to taskbar|Pin to Tas&kbar' }
  if ($verb) { $verb.DoIt(); Write-Output "CREATED:taskbar-pinned" }
} catch {}
'''
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                           capture_output=True, text=True, check=False)
        for line in (r.stdout or "").splitlines():
            line = line.strip()
            if line.startswith("CREATED:"):
                created.append(line[len("CREATED:"):])
    except Exception:
        # Try pwsh (PowerShell 7)
        try:
            r = subprocess.run(["pwsh", "-NoProfile", "-Command", ps],
                               capture_output=True, text=True, check=False)
            for line in (r.stdout or "").splitlines():
                line = line.strip()
                if line.startswith("CREATED:"):
                    created.append(line[len("CREATED:"):])
        except Exception:
            pass
    return created


def install_desktop() -> list[str]:
    if _is_windows():
        return install_windows()
    if _is_mac():
        return install_mac()
    return install_linux()
