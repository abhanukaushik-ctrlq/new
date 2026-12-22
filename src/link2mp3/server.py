#!/usr/bin/env python3
"""
link2mp3 local server.

- Serves the static frontend
- Fetches metadata for YouTube / YouTube Music / Spotify track links
- Downloads best audio via yt-dlp and converts to MP3 via ffmpeg
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.parse
import urllib.request
import uuid
import webbrowser
from pathlib import Path
from typing import Any, Dict, Optional

from flask import Flask, Response, jsonify, request, send_file, send_from_directory

PKG_DIR = Path(__file__).resolve().parent
STATIC_DIR = PKG_DIR / "static"
DOWNLOAD_DIR = Path(tempfile.gettempdir()) / "link2mp3-downloads"
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Static files are served by explicit routes below (so we control caching headers).
app = Flask(__name__, static_folder=None)

# Bump when server API/frontend contract changes. Used to detect stale running instances.
API_VERSION = 4
try:
    from . import __version__ as APP_VERSION
except Exception:
    APP_VERSION = "0.2.0"

# In-memory job store (simple, single-user local app)
JOBS: Dict[str, Dict[str, Any]] = {}
JOBS_LOCK = threading.Lock()


def _job_update(job_id: str, **fields: Any) -> None:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return
        job.update(fields)
        job["updated_at"] = time.time()


def _job_get(job_id: str) -> Optional[Dict[str, Any]]:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        return dict(job) if job else None


def _human_bytes(n: Any) -> str:
    try:
        n = float(n)
    except Exception:
        return "0 B"
    units = ["B", "KB", "MB", "GB"]
    for u in units:
        if n < 1024 or u == units[-1]:
            if u == "B":
                return f"{int(n)} {u}"
            return f"{n:.2f} {u}"
        n /= 1024
    return f"{n:.2f} GB"


def _parse_yt_dlp_progress(line: str) -> Dict[str, Any]:
    # Examples:
    # [download]  35.0% of ~  12.34MiB at    2.34MiB/s ETA 00:05
    # [download] 100% of   12.34MiB in 00:00:05 at 2.34MiB/s
    out: Dict[str, Any] = {}
    m = re.search(r"\[download\]\s+([0-9.]+)%\s+of\s+~?\s*([0-9.]+\s*[KMGTP]?i?B)", line)
    if m:
        out["percent"] = float(m.group(1))
        out["total_text"] = m.group(2).replace(" ", "")
    else:
        m2 = re.search(r"\[download\]\s+([0-9.]+)%", line)
        if m2:
            out["percent"] = float(m2.group(1))
    m = re.search(r"at\s+([0-9.]+\s*[KMGTP]?i?B/s|Unknown B/s)", line)
    if m:
        out["speed"] = m.group(1).replace(" ", "")
    m = re.search(r"ETA\s+([0-9:]+)", line)
    if m:
        out["eta"] = m.group(1)
    if "Destination:" in line:
        out["status_text"] = "Downloading audio..."
    if "[ExtractAudio]" in line:
        out["status_text"] = "Converting to MP3..."
        out["percent"] = max(out.get("percent", 0), 99.0)
    if "has already been downloaded" in line:
        out["percent"] = 100.0
    return out


# ----------------------------
# Helpers
# ----------------------------

def _clean_filename(name: str, max_len: int = 180) -> str:
    name = (name or "").strip()
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name)
    name = re.sub(r"\s+", " ", name).strip()
    name = name.rstrip(". ")
    if not name:
        name = "track"
    return name[:max_len]


def _which(cmd: str) -> Optional[str]:
    return shutil.which(cmd)


def _ssl_cert_file() -> Optional[str]:
    """Return a usable CA bundle path (certifi first, then common system paths)."""
    try:
        import certifi
        p = certifi.where()
        if p and Path(p).exists():
            return p
    except Exception:
        pass
    for cand in [
        "/etc/ssl/cert.pem",
        "/etc/ssl/certs/ca-certificates.crt",
        "/etc/pki/tls/certs/ca-bundle.crt",
        "/usr/local/etc/openssl/cert.pem",
        "/opt/homebrew/etc/openssl@3/cert.pem",
        "/opt/homebrew/etc/ca-certificates/cert.pem",
        "/usr/local/etc/ca-certificates/cert.pem",
    ]:
        if Path(cand).exists():
            return cand
    return None


def _subprocess_env() -> Dict[str, str]:
    """Environment for yt-dlp/ffmpeg with a valid CA bundle (fixes macOS SSL errors)."""
    env = os.environ.copy()
    cert = _ssl_cert_file()
    if cert:
        env.setdefault("SSL_CERT_FILE", cert)
        env.setdefault("REQUESTS_CA_BUNDLE", cert)
        env.setdefault("CURL_CA_BUNDLE", cert)
    return env


def _configure_ssl() -> None:
    """Make in-process urllib requests trust the same CA bundle."""
    cert = _ssl_cert_file()
    if not cert:
        return
    os.environ.setdefault("SSL_CERT_FILE", cert)
    os.environ.setdefault("REQUESTS_CA_BUNDLE", cert)
    os.environ.setdefault("CURL_CA_BUNDLE", cert)
    try:
        import ssl
        ctx = ssl.create_default_context(cafile=cert)
        ssl._create_default_https_context = lambda *a, **k: ctx  # type: ignore[attr-defined]
    except Exception:
        pass


def _yt_dlp_cmd() -> list[str]:
    # Prefer the yt-dlp installed alongside this app (it bundles/uses certifi).
    try:
        import importlib.util
        if importlib.util.find_spec("yt_dlp") is not None:
            return [sys.executable, "-m", "yt_dlp"]
    except Exception:
        pass
    exe = _which("yt-dlp")
    if exe:
        return [exe]
    # fallback: python module
    return [sys.executable, "-m", "yt_dlp"]


# Apply CA bundle config before any network call happens.
_configure_ssl()

LOG_PATH = Path(tempfile.gettempdir()) / "link2mp3-server.log"


def _log_exception(exc: BaseException) -> str:
    tb = traceback.format_exc()
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] {type(exc).__name__}: {exc}\n{tb}\n")
    except Exception:
        pass
    try:
        print(tb, file=sys.stderr)
    except Exception:
        pass
    return f"{type(exc).__name__}: {exc}"


@app.errorhandler(Exception)
def _handle_unexpected(exc):
    from werkzeug.exceptions import HTTPException
    if isinstance(exc, HTTPException):
        if (request.path or "").startswith("/api/"):
            return jsonify({"error": f"{exc.name}: {exc.description}"}), exc.code or 500
        return exc
    detail = _log_exception(exc)
    if (request.path or "").startswith("/api/"):
        return jsonify({"error": f"Server error: {detail}"}), 500
    return "Internal Server Error", 500


def _cookies_file() -> Optional[str]:
    # Option 1: path to cookies file
    p = (os.environ.get("YTDLP_COOKIES_FILE") or "").strip()
    if p and Path(p).exists():
        return p
    # Option 2: cookies content in env var (Netscape cookies.txt format)
    content = (os.environ.get("YTDLP_COOKIES") or "").strip()
    if content:
        pth = Path(tempfile.gettempdir()) / "link2mp3-cookies.txt"
        try:
            pth.write_text(content + "\n", encoding="utf-8")
            return str(pth)
        except Exception:
            return None
    return None


def _yt_dlp_base_args() -> list[str]:
    args: list[str] = []
    # Use Node for YouTube JS challenge solving when available (improves reliability).
    if _which("node") or _which("nodejs") or _which("deno"):
        # Prefer node if present, else deno. yt-dlp will pick if configured.
        if _which("node") or _which("nodejs"):
            args += ["--js-runtimes", "node"]
        else:
            args += ["--js-runtimes", "deno"]
    # More resilient defaults for cloud IPs / flaky networks.
    args += [
        "--retries", "5",
        "--fragment-retries", "5",
        "--extractor-args", "youtube:player_client=tv_embedded,android_vr,ios,web_safari,web_creator,mweb,default",
    ]
    cookies = _cookies_file()
    if cookies:
        args += ["--cookies", cookies]
    proxy = (os.environ.get("YTDLP_PROXY") or "").strip()
    if proxy:
        args += ["--proxy", proxy]
    return args


def _ffmpeg_candidates() -> list[str]:
    """All usable ffmpeg executables, including Homebrew paths when PATH is minimal (macOS Finder/Dock)."""
    out: list[str] = []
    ff = _which("ffmpeg")
    if ff:
        out.append(ff)
    for cand in [
        "/opt/homebrew/bin/ffmpeg",
        "/usr/local/bin/ffmpeg",
        "/opt/local/bin/ffmpeg",
        "/usr/bin/ffmpeg",
        "/snap/bin/ffmpeg",
        r"C:\ffmpeg\bin\ffmpeg.exe",
    ]:
        if Path(cand).exists() and cand not in out:
            out.append(cand)
    # Fallback: imageio-ffmpeg bundled binary (its filename is not literally "ffmpeg",
    # so we must invoke it by full path rather than relying on --ffmpeg-location dirs).
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).exists() and exe not in out:
            out.append(exe)
    except Exception:
        pass
    return out


def _ffmpeg_exe() -> Optional[str]:
    cands = _ffmpeg_candidates()
    return cands[0] if cands else None


def _ffmpeg_location() -> Optional[str]:
    # yt-dlp accepts a full path to the ffmpeg binary (also works for imageio-ffmpeg's renamed binary).
    return _ffmpeg_exe()


def _find_downloaded_media(job_dir: Path) -> Optional[Path]:
    """Return the largest completed media file downloaded into job_dir."""
    candidates: list[Path] = []
    for p in job_dir.iterdir():
        if not p.is_file():
            continue
        name = p.name.lower()
        if name.endswith((".part", ".ytdl", ".tmp", ".temp")):
            continue
        if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".gif", ".json"}:
            continue
        candidates.append(p)
    if not candidates:
        return None
    candidates.sort(key=lambda p: p.stat().st_size, reverse=True)
    return candidates[0]


def _convert_to_mp3(src: Path, dest: Path, title: str = "", video_id: str = "", timeout: int = 600) -> None:
    """Convert any audio/video file to MP3 with ffmpeg, trying fallback binaries/encoders."""
    ffmpegs = _ffmpeg_candidates()
    if not ffmpegs:
        raise RuntimeError(
            "ffmpeg was not found. Install it (macOS: brew install ffmpeg) and re-run the Link2MP3 installer."
        )
    extra_meta: list[str] = []
    if title:
        extra_meta += ["-metadata", f"title={title}"]
    if video_id:
        extra_meta += ["-metadata", f"comment={video_id}", "-metadata", f"ytid={video_id}"]

    attempts = [
        ["-acodec", "libmp3lame", "-q:a", "0"],
        ["-acodec", "libmp3lame", "-b:a", "192k"],
        ["-acodec", "libshine", "-b:a", "192k"],
        ["-acodec", "mp3", "-b:a", "192k"],
    ]
    last_err = "ffmpeg conversion failed"
    for ffmpeg in ffmpegs:
        base = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src), "-vn", "-map_metadata", "-1"] + extra_meta
        for extra in attempts:
            cmd = base + extra + ["-f", "mp3", str(dest)]
            try:
                p = _run(cmd, timeout=timeout)
            except subprocess.TimeoutExpired:
                last_err = "ffmpeg conversion timed out"
                continue
            if p.returncode == 0 and dest.exists() and dest.stat().st_size > 0:
                return
            err = (p.stderr or p.stdout or "").strip()
            if err:
                last_err = err.splitlines()[-1]
            try:
                if dest.exists():
                    dest.unlink()
            except Exception:
                pass
    raise RuntimeError(f"MP3 conversion failed: {last_err}")


def _is_youtube_url(url: str) -> bool:
    try:
        host = (urllib.parse.urlparse(url).hostname or "").lower()
        return host == "youtu.be" or host.endswith("youtube.com") or host.endswith("music.youtube.com")
    except Exception:
        return False


def _is_spotify_track_url(url: str) -> bool:
    try:
        p = urllib.parse.urlparse(url)
        host = (p.hostname or "").lower()
        return host in {"open.spotify.com", "play.spotify.com"} and "/track/" in p.path
    except Exception:
        return False


def _is_supported_url(url: str) -> bool:
    return _is_youtube_url(url) or _is_spotify_track_url(url)


def _run(cmd: list[str], timeout: int = 300) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
        env=_subprocess_env(),
    )


def _json_from_yt_dlp(url: str) -> Dict[str, Any]:
    cmd = _yt_dlp_cmd() + _yt_dlp_base_args() + [
        "--dump-single-json",
        "--no-playlist",
        "--no-warnings",
        "--skip-download",
        url,
    ]
    p = _run(cmd, timeout=120)
    if p.returncode != 0:
        msg = (p.stderr or p.stdout or "yt-dlp failed").strip()
        msg = msg.splitlines()[-1] if msg else "yt-dlp failed"
        raise RuntimeError(msg)
    try:
        return json.loads(p.stdout)
    except Exception as e:
        raise RuntimeError(f"Failed to parse yt-dlp output: {e}")


def _duration_text(seconds: Any) -> Optional[str]:
    try:
        s = int(seconds)
    except Exception:
        return None
    if s < 0:
        return None
    m, sec = divmod(s, 60)
    h, m = divmod(m, 60)
    if h:
        return f"{h}:{m:02d}:{sec:02d}"
    return f"{m}:{sec:02d}"


def _http_get_text(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def _spotify_oembed(url: str) -> Dict[str, Any]:
    oembed = "https://open.spotify.com/oembed?url=" + urllib.parse.quote(url, safe="")
    raw = _http_get_text(oembed, timeout=20)
    return json.loads(raw)


def _spotify_resolve(url: str) -> Dict[str, str]:
    title = ""
    artist = ""
    thumbnail = ""
    try:
        data = _spotify_oembed(url)
        title = (data.get("title") or "").strip()
        thumbnail = (data.get("thumbnail_url") or "").strip()
    except Exception:
        pass

    if not artist or not title:
        try:
            html = _http_get_text(url, timeout=20)

            def meta(prop: str) -> Optional[str]:
                m = re.search(
                    r'<meta[^>]+property=["\']%s["\'][^>]+content=["\']([^"\']+)["\']'
                    % re.escape(prop),
                    html,
                    re.I,
                )
                if m:
                    return m.group(1).strip()
                m = re.search(
                    r'<meta[^>]+name=["\']%s["\'][^>]+content=["\']([^"\']+)["\']'
                    % re.escape(prop),
                    html,
                    re.I,
                )
                return m.group(1).strip() if m else None

            og_title = meta("og:title") or meta("twitter:title") or ""
            og_desc = meta("og:description") or meta("description") or ""
            if not title and og_title:
                title = og_title
            if not thumbnail:
                thumbnail = meta("og:image") or ""
            if og_desc and not artist:
                parts = [p.strip() for p in re.split(r"[·|•\-–]", og_desc) if p.strip()]
                for ptxt in parts:
                    if ptxt.lower() != title.lower() and len(ptxt) < 80:
                        artist = ptxt
                        break
        except Exception:
            pass

    title = re.sub(r"\s*\|\s*Spotify\s*$", "", title, flags=re.I).strip()
    title = re.sub(r"\s*-\s*song( and lyrics)? by.*$", "", title, flags=re.I).strip()
    if not title:
        try:
            title = urllib.parse.urlparse(url).path.rsplit("/", 1)[-1]
        except Exception:
            title = "spotify track"

    query = f"{artist} {title}".strip() if artist else title
    return {"title": title, "artist": artist, "thumbnail": thumbnail, "query": query}


def _resolve_to_youtube(url: str) -> tuple[str, Dict[str, Any]]:
    if _is_youtube_url(url):
        return url, {"source": "YouTube Music" if "music.youtube.com" in url else "YouTube"}
    if _is_spotify_track_url(url):
        sp = _spotify_resolve(url)
        query = sp.get("query") or sp.get("title") or "music"
        return f"ytsearch1:{query}", {
            "source": "Spotify",
            "spotify_title": sp.get("title") or "",
            "spotify_artist": sp.get("artist") or "",
            "spotify_thumbnail": sp.get("thumbnail") or "",
            "search_query": query,
        }
    raise ValueError("Unsupported URL. Please use a YouTube, YouTube Music, or Spotify track link.")


# ----------------------------
# Routes
# ----------------------------

@app.get("/api/health")
def health():
    ff = _ffmpeg_location()
    ytdlp = _yt_dlp_cmd()
    return jsonify({
        "ok": True,
        "api_version": API_VERSION,
        "version": APP_VERSION,
        "pid": os.getpid(),
        "yt_dlp": ytdlp[0],
        "ffmpeg_found": bool(ff),
        "ffmpeg": ff or "",
    })


@app.get("/api/info")
def info():
    url = (request.args.get("url") or "").strip()
    if not url:
        return jsonify({"error": "Missing url parameter."}), 400
    if not _is_supported_url(url):
        return jsonify({"error": "Unsupported link. Use a YouTube/YouTube Music or Spotify track link."}), 400

    try:
        target, extra = _resolve_to_youtube(url)
        data = _json_from_yt_dlp(target)

        if "entries" in data and data.get("entries"):
            entry = next((e for e in data["entries"] if e), None)
            if not entry:
                return jsonify({"error": "No results found for that Spotify track."}), 404
            data = entry

        title = (data.get("title") or extra.get("spotify_title") or "").strip()
        artist = (data.get("artist") or data.get("uploader") or data.get("channel") or extra.get("spotify_artist") or "").strip()
        thumbnail = extra.get("spotify_thumbnail") or data.get("thumbnail") or ""
        thumbs = data.get("thumbnails") or []
        if not thumbnail and thumbs:
            thumbnail = thumbs[-1].get("url") or ""

        webpage_url = data.get("webpage_url") or data.get("original_url") or url
        duration = data.get("duration")
        return jsonify({
            "title": title,
            "artist": artist,
            "thumbnail": thumbnail,
            "duration": duration,
            "duration_text": _duration_text(duration),
            "source": extra.get("source") or "YouTube",
            "id": data.get("id"),
            "webpage_url": webpage_url,
            "search_query": extra.get("search_query"),
        })
    except subprocess.TimeoutExpired:
        return jsonify({"error": "Timed out while fetching info."}), 504
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.post("/api/download")
def download():
    body = request.get_json(silent=True) or {}
    url = (body.get("url") or "").strip()
    requested_name = _clean_filename(body.get("filename") or "track")

    if not url:
        return jsonify({"error": "Missing url."}), 400
    if not _is_supported_url(url):
        return jsonify({"error": "Unsupported link. Use a YouTube/YouTube Music or Spotify track link."}), 400

    job_dir = Path(tempfile.mkdtemp(prefix="ytmp3_", dir=str(DOWNLOAD_DIR)))
    out_tpl = str(job_dir / "%(id)s.%(ext)s")

    try:
        target, extra = _resolve_to_youtube(url)

        if (not body.get("filename") or not str(body.get("filename")).strip()) and extra.get("spotify_title"):
            requested_name = _clean_filename(extra["spotify_title"])

        cmd = _yt_dlp_cmd() + _yt_dlp_base_args() + [
            "-f", "bestaudio/best",
            "--no-playlist", "--no-warnings",
            "--no-overwrites",
            "-o", out_tpl,
        ]
        cmd += [target]

        p = _run(cmd, timeout=600)
        if p.returncode != 0:
            msg = (p.stderr or p.stdout or "Download/conversion failed").strip()
            msg = msg.splitlines()[-1] if msg else "Download/conversion failed"
            return jsonify({"error": msg}), 500

        downloaded = _find_downloaded_media(job_dir)
        if not downloaded:
            return jsonify({"error": "No output file was produced."}), 500

        final_name = requested_name + ".mp3"
        src = job_dir / final_name
        _convert_to_mp3(downloaded, src, title=requested_name)

        resp = send_file(
            str(src),
            mimetype="audio/mpeg",
            as_attachment=True,
            download_name=final_name,
            conditional=False,
            max_age=0,
        )

        @resp.call_on_close
        def _cleanup() -> None:
            try:
                shutil.rmtree(job_dir, ignore_errors=True)
            except Exception:
                pass

        return resp

    except subprocess.TimeoutExpired:
        shutil.rmtree(job_dir, ignore_errors=True)
        return jsonify({"error": "Conversion timed out."}), 504
    except Exception as e:
        shutil.rmtree(job_dir, ignore_errors=True)
        return jsonify({"error": str(e)}), 500


def _yt_dlp_playlist(url: str) -> Dict[str, Any]:
    cmd = _yt_dlp_cmd() + _yt_dlp_base_args() + [
        "--dump-single-json", "--flat-playlist", "--no-warnings", "--skip-download", url,
    ]
    p = _run(cmd, timeout=180)
    if p.returncode != 0:
        msg = (p.stderr or p.stdout or "yt-dlp failed").strip().splitlines()[-1]
        raise RuntimeError(msg)
    return json.loads(p.stdout)


def _manifest_path(save_dir: Path) -> Path:
    return save_dir / ".link2mp3-manifest.json"


def _load_manifest(save_dir: Path) -> Dict[str, Any]:
    p = _manifest_path(save_dir)
    if not p.exists():
        return {"ids": {}, "files": {}}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {"ids": {}, "files": {}}


def _save_manifest(save_dir: Path, data: Dict[str, Any]) -> None:
    p = _manifest_path(save_dir)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)


def _manifest_add(save_dir: Path, video_id: str, filename: str) -> None:
    if not save_dir or not video_id:
        return
    data = _load_manifest(save_dir)
    data.setdefault("ids", {})[video_id] = {"filename": filename, "ts": int(time.time())}
    data.setdefault("files", {})[filename] = video_id
    _save_manifest(save_dir, data)


def _ffprobe_video_id(path: Path) -> Optional[str]:
    ffmpeg = _ffmpeg_exe()
    if not ffmpeg:
        return None
    try:
        # ffmpeg prints metadata to stderr when outputting nothing
        r = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path), "-f", "ffmetadata", "-"],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=20,
                           env=_subprocess_env())
        text = (r.stdout or "") + "\n" + (r.stderr or "")
        m = re.search(r"(?:ytid|comment)\s*[:=]\s*([A-Za-z0-9_-]{6,})", text, re.I)
        if m:
            return m.group(1)
        m = re.search(r"(?:youtube\.com/watch\?v=|youtu\.be/)([A-Za-z0-9_-]{6,})", text)
        if m:
            return m.group(1)
    except Exception:
        return None
    return None


def _scan_existing_ids(save_dir: Path) -> Dict[str, Any]:
    data = _load_manifest(save_dir)
    ids = dict(data.get("ids") or {})
    # also scan mp3 files metadata when manifest misses
    for mp3 in save_dir.glob("*.mp3"):
        vid = ids.get(None)
        found = None
        # manifest by filename
        by_file = (data.get("files") or {}).get(mp3.name)
        if by_file:
            ids[by_file] = {"filename": mp3.name, "ts": int(mp3.stat().st_mtime)}
            continue
        # try metadata
        found = _ffprobe_video_id(mp3)
        if found:
            ids[found] = {"filename": mp3.name, "ts": int(mp3.stat().st_mtime)}
            data.setdefault("files", {})[mp3.name] = found
    # save back updated manifest
    data["ids"] = ids
    try:
        _save_manifest(save_dir, data)
    except Exception:
        pass
    return {"ids": ids, "count": len(ids)}


def _run_download_job(job_id: str, url: str, requested_name: str, save_dir: str, video_id: str = "") -> None:
    job_dir = Path(tempfile.mkdtemp(prefix="ytmp3_", dir=str(DOWNLOAD_DIR)))
    out_tpl = str(job_dir / "%(id)s.%(ext)s")
    try:
        _job_update(job_id, status="running", phase="resolving", percent=1.0, status_text="Resolving link...")
        target, extra = _resolve_to_youtube(url)
        if (not requested_name or requested_name == "track") and extra.get("spotify_title"):
            requested_name = _clean_filename(extra["spotify_title"])

        cmd = _yt_dlp_cmd() + _yt_dlp_base_args() + [
            "-f", "bestaudio/best",
            "--no-playlist", "--no-warnings", "--newline", "--progress",
            "-o", out_tpl,
        ]
        cmd += [target]

        _job_update(job_id, phase="downloading", status_text="Starting download...", percent=2.0)
        rc = 1
        for attempt in range(2):
            if attempt > 0:
                _job_update(job_id, status_text="Download hiccup, retrying...")
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                universal_newlines=True,
                env=_subprocess_env(),
            )
            assert proc.stdout is not None
            for raw in proc.stdout:
                line = raw.strip()
                if not line:
                    continue
                update: Dict[str, Any] = {"last_line": line[-300:]}
                prog = _parse_yt_dlp_progress(line)
                update.update(prog)
                if "percent" in update:
                    # map download percent to 2..95
                    pct = float(update["percent"])
                    update["percent"] = 2.0 + (pct * 0.93)
                _job_update(job_id, **update)

            rc = proc.wait(timeout=600)
            if rc == 0:
                break

        if rc != 0:
            last = (_job_get(job_id) or {}).get("last_line") or "Download failed"
            _job_update(job_id, status="error", error=str(last), status_text="Failed")
            return

        src = _find_downloaded_media(job_dir)
        if not src:
            _job_update(job_id, status="error", error="No output file was produced.", status_text="Failed")
            return
        final_name = _clean_filename(requested_name) + ".mp3"

        # Convert to MP3 ourselves (more reliable than yt-dlp postprocessing on macOS/Linux/Windows).
        _job_update(job_id, phase="converting", percent=96.0, status_text="Converting to MP3...")
        final_path = job_dir / final_name
        _convert_to_mp3(src, final_path, title=requested_name, video_id=video_id)

        # Copy to save_dir if requested (USB/folder)
        saved_path = None
        if save_dir:
            dest_dir = Path(save_dir).expanduser()
            if not dest_dir.exists() or not dest_dir.is_dir():
                _job_update(job_id, status="error", error=f"Save folder not found: {dest_dir}", status_text="Failed")
                return
            dest = dest_dir / final_name
            _job_update(job_id, phase="saving", percent=98.0, status_text=f"Saving to folder: {dest_dir}")
            shutil.copy2(str(final_path), str(dest))
            # Ensure it's fully written (important for USB drives)
            try:
                with open(dest, "rb") as _f:
                    os.fsync(_f.fileno())
            except Exception:
                pass
            saved_path = str(dest)
            # record manifest for duplicate detection
            vid = video_id
            if not vid:
                # try to infer from filename/url patterns
                vid = ""
            if vid:
                try:
                    _manifest_add(dest_dir, vid, final_name)
                except Exception:
                    pass

        # final_path was produced by _convert_to_mp3 and is kept for browser download
        size = final_path.stat().st_size

        _job_update(job_id,
            status="done",
            phase="done",
            percent=100.0,
            status_text="Done",
            filename=final_name,
            file_path=str(final_path),
            saved_path=saved_path,
            size=size,
            size_text=_human_bytes(size),
            video_id=video_id,
        )
    except subprocess.TimeoutExpired:
        _job_update(job_id, status="error", error="Conversion timed out.", status_text="Failed")
    except Exception as e:
        _job_update(job_id, status="error", error=str(e), status_text="Failed")


@app.post("/api/jobs/start")
def jobs_start():
    body = request.get_json(silent=True) or {}
    url = (body.get("url") or "").strip()
    requested_name = _clean_filename(body.get("filename") or "track")
    save_dir = (body.get("save_dir") or "").strip()
    video_id = (body.get("video_id") or "").strip()

    if not url:
        return jsonify({"error": "Missing url."}), 400
    if not _is_supported_url(url):
        return jsonify({"error": "Unsupported link. Use a YouTube/YouTube Music or Spotify track link."}), 400
    if save_dir:
        d = Path(save_dir).expanduser()
        if not d.exists() or not d.is_dir():
            return jsonify({"error": f"Save folder does not exist: {d}"}), 400

    job_id = uuid.uuid4().hex[:12]
    with JOBS_LOCK:
        JOBS[job_id] = {
            "id": job_id,
            "status": "queued",
            "phase": "queued",
            "percent": 0.0,
            "status_text": "Queued...",
            "url": url,
            "filename": requested_name + ".mp3",
            "save_dir": save_dir,
            "video_id": video_id,
            "created_at": time.time(),
            "updated_at": time.time(),
        }

    t = threading.Thread(target=_run_download_job, args=(job_id, url, requested_name, save_dir, video_id), daemon=True)
    t.start()
    return jsonify({"job_id": job_id})


@app.get("/api/playlist")
def playlist_info():
    url = (request.args.get("url") or "").strip()
    if not url:
        return jsonify({"error": "Missing url parameter."}), 400
    try:
        data = _yt_dlp_playlist(url)
        entries = []
        for e in (data.get("entries") or []):
            if not e:
                continue
            vid = e.get("id") or ""
            title = (e.get("title") or "").strip()
            if not title:
                continue
            entries.append({
                "id": vid,
                "title": title,
                "url": f"https://www.youtube.com/watch?v={vid}" if vid else (e.get("url") or ""),
                "duration": e.get("duration"),
                "duration_text": _duration_text(e.get("duration")),
                "thumbnail": e.get("thumbnail") or (f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg" if vid else ""),
                "uploader": e.get("uploader") or e.get("channel") or "",
            })
        return jsonify({
            "title": data.get("title") or "Playlist",
            "count": len(entries),
            "entries": entries,
        })
    except subprocess.TimeoutExpired:
        return jsonify({"error": "Timed out while loading playlist."}), 504
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.post("/api/scan")
def scan_folder():
    body = request.get_json(silent=True) or {}
    save_dir = (body.get("save_dir") or "").strip()
    if not save_dir:
        return jsonify({"error": "Missing save_dir"}), 400
    d = Path(save_dir).expanduser()
    if not d.exists() or not d.is_dir():
        return jsonify({"error": f"Folder not found: {d}"}), 400
    result = _scan_existing_ids(d)
    return jsonify({"save_dir": str(d), **result})


@app.get("/api/jobs/<job_id>")
def jobs_get(job_id: str):
    job = _job_get(job_id)
    if not job:
        return jsonify({"error": "Job not found"}), 404
    # don't leak internal path
    job.pop("file_path", None)
    return jsonify(job)


@app.get("/api/jobs/<job_id>/events")
def jobs_events(job_id: str):
    def stream():
        last_sent = ""
        while True:
            job = _job_get(job_id)
            if not job:
                yield f"data: {json.dumps({'error': 'Job not found'})}\n\n"
                return
            payload = dict(job)
            payload.pop("file_path", None)
            payload.pop("last_line", None)
            data = json.dumps(payload)
            if data != last_sent:
                yield f"data: {data}\n\n"
                last_sent = data
            if job.get("status") in ("done", "error"):
                return
            time.sleep(0.5)
    return Response(stream(), mimetype="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/jobs/<job_id>/file")
def jobs_file(job_id: str):
    job = _job_get(job_id)
    if not job:
        return jsonify({"error": "Job not found"}), 404
    if job.get("status") != "done":
        return jsonify({"error": "Job not ready"}), 409
    path = job.get("file_path")
    if not path or not Path(path).exists():
        return jsonify({"error": "File missing"}), 404
    return send_file(path, mimetype="audio/mpeg", as_attachment=True, download_name=job.get("filename") or "track.mp3", conditional=False, max_age=0)


# Static frontend
def _no_cache(resp):
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    resp.headers["Pragma"] = "no-cache"
    resp.headers["Expires"] = "0"
    return resp


@app.get("/")
def index():
    return _no_cache(send_from_directory(str(STATIC_DIR), "index.html"))


@app.get("/<path:path>")
def static_files(path: str):
    allowed = {"index.html", "style.css", "app.js", "favicon.ico", "favicon.png", "logo.jpg", "icon.png", "donate-qr.png"}
    if path in allowed and (STATIC_DIR / path).exists():
        return _no_cache(send_from_directory(str(STATIC_DIR), path))
    return jsonify({"error": "Not found"}), 404


def _open_browser(url: str, delay: float = 0.8) -> None:
    def _go():
        time.sleep(delay)
        try:
            webbrowser.open(url)
        except Exception:
            pass
    threading.Thread(target=_go, daemon=True).start()


def _port_is_ours(host: str, port: int) -> bool:
    try:
        req = urllib.request.Request(f"http://{host}:{port}/api/health", headers={"User-Agent": "link2mp3"})
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
            # Only reuse an instance running the same API version (avoids stale old server).
            return (
                bool(data.get("ok"))
                and "yt_dlp" in data
                and data.get("api_version") == API_VERSION
            )
    except Exception:
        return False


def _port_open(host: str, port: int) -> bool:
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, port)) == 0


def _pick_port(host: str, preferred: int) -> tuple[int, bool]:
    # Return (port, already_running).
    # If preferred port is our running app, reuse it.
    if _port_is_ours(host, preferred):
        return preferred, True
    # If preferred is free, use it.
    if not _port_open(host, preferred):
        return preferred, False
    # Otherwise find a free port nearby.
    for p in range(preferred + 1, preferred + 11):
        if _port_is_ours(host, p):
            return p, True
        if not _port_open(host, p):
            return p, False
    return preferred, False


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="link2mp3", description="Local YouTube/Spotify -> MP3 downloader")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "5000")), help="Port (default: 5000)")
    parser.add_argument("--no-open", action="store_true", help="Do not open the browser automatically")
    parser.add_argument("--install-desktop", action="store_true", help="Create desktop/start menu shortcuts (and best-effort taskbar pin)")
    parser.add_argument("--version", action="version", version=f"link2mp3 {APP_VERSION} (api {API_VERSION})")
    args = parser.parse_args(argv)

    if args.install_desktop:
        from .desktop import install_desktop
        created = install_desktop()
        if created:
            print("Desktop integration created:")
            for item in created:
                print(f" - {item}")
        else:
            print("No desktop entries were created (unsupported environment or missing tools).")
        return 0

    if not _ffmpeg_location():
        print("[link2mp3] Warning: ffmpeg not found on PATH. MP3 conversion may fail.")
        print("           Install ffmpeg: https://ffmpeg.org/download.html")

    port, already_running = _pick_port(args.host, args.port)
    url = f"http://{args.host}:{port}"
    if port != args.port and not already_running and _port_open(args.host, args.port):
        print(f"[link2mp3] Port {args.port} is in use (possibly an older Link2MP3). Using port {port} instead.")

    if already_running:
        print(f"link2mp3 is already running at {url}")
        print("Opening it in your browser...")
        if not args.no_open:
            webbrowser.open(url)
        return 0

    print(f"link2mp3 {APP_VERSION} (api {API_VERSION}) running at {url}")
    print(f"Error log: {LOG_PATH}")
    print("Paste a YouTube/Spotify link, rename it, and download the MP3.")
    print("")
    print("============================================================")
    print("  ❤️  HELP KEEP LINK2MP3 FREE FOR EVERYONE")
    print("")
    print("  If this app saved you time or brought your favorite")
    print("  music closer, please consider supporting it.")
    print("")
    print("  Building and maintaining tools like this takes real")
    print("  effort, late nights, and ongoing cost.")
    print("")
    print("  Your small donation helps keep Link2MP3 free, alive,")
    print("  and improving for everyone.")
    print("")
    print("  Scan the donation QR code inside the app to support.")
    print("============================================================")
    print("")
    print("Press Ctrl+C to stop.")

    if not args.no_open:
        _open_browser(url)

    try:
        app.run(host=args.host, port=port, debug=False)
    except OSError as e:
        # Race condition fallback: if port got taken, try to open existing app
        if _port_is_ours(args.host, port):
            if not args.no_open:
                webbrowser.open(url)
            return 0
        print(f"[link2mp3] Could not start server: {e}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
