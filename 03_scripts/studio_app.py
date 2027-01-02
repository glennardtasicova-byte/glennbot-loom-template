#!/usr/bin/env python3
"""
GlennBot Loom Studio — All-in-One Local HTML Dashboard (Pure Python Stdlib)
===========================================================================
A sleek local dark-navy / neon-cyan web app that handles the ENTIRE Loom editing
lifecycle in one browser tab (zero external dependencies, zero paid APIs):

  Phase 1 — Setup & Intake:
    - Target Project Folder selector (manual path OR native OS Folder Picker dialog)
    - Strict separation guard (blocks creating/placing raw videos inside the GitHub repo)
    - 1-click "Initialize 6 Fixed Folders" (runs scaffold_project.py automatically)
    - 1-click "Open 01_raw_video Folder" + streaming Drag-and-Drop raw video upload
    - 1-click "Bahala Ka Na (Full Autopilot)" toggle + Q2–Q7 customization cards

  Phase 2 — Live Build Progress & Antigravity Logs:
    - Real-time 6-stage visual progress bar & stepper
    - Live color-coded terminal console streaming Antigravity milestones,
      analyze_video.py output, Whisper alignment, and loom_engine.py render logs
    - Live QA Preview & Contact Sheet gallery (inspect privacy blurs right in the UI)

  Phase 3 — Final Playable Video, Delivery & "+ Edit New Video" Loop:
    - Built-in HTML5 <video controls> player backed by HTTP/1.1 + HEAD + chunked
      HTTP 206 Partial Content byte-range streaming (instant 1080p playback & seeking)
      plus automatic browser-safe H.264/yuv420p compatibility fallback
    - Metrics badges (Duration, Resolution, File Size, Integrated Loudness)
    - 1-click "Play / Pause", "Open in System Player", "Copy Video Path",
      "Copy Folder Path", "Open & Highlight Video in Folder", "Download .srt",
      and "+ Edit New Video" (resets session to Step 1 & reloads HTML for the next video!)

Usage:
  # 1. Start persistent Studio server (auto-opens browser)
  python -u 03_scripts/studio_app.py [--project-dir "/path/to/optional/folder"]

  # 2. Companion waiter (blocks cleanly until user submits a new intake)
  python -u 03_scripts/studio_app.py --wait-intake [--after-submission 0]
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import platform
import re
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, quote, unquote, urlparse

SCRIPT_DIR = Path(__file__).resolve().parent
TEMPLATE_ROOT = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from scaffold_project import FIXED_FOLDERS, scaffold_workspace  # noqa: E402
from studio_bridge import StudioLogger  # noqa: E402

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
DEFAULT_SESSION_FILE = Path(tempfile.gettempdir()) / "glennbot_loom_studio_session.json"
MAX_OPEN_RANGE_CHUNK = 4 * 1024 * 1024  # 4 MB cap on open-ended Range: bytes=X- for instant browser seek


def _atomic_write_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def to_file_uri(path: Path) -> str:
    posix = path.resolve().as_posix()
    if not posix.startswith("/"):
        posix = "/" + posix
    return "file://" + quote(posix, safe="/:")


def list_raw_videos(raw_dir: Path) -> List[Dict[str, Any]]:
    if not raw_dir.exists():
        return []
    items = []
    for p in sorted(raw_dir.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if p.is_file() and p.suffix.lower() in VIDEO_EXTS:
            st = p.stat()
            items.append({
                "name": p.name,
                "size_mb": round(st.st_size / (1024 * 1024), 2),
                "modified": datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M"),
            })
    return items


def sanitize_filename(name: str) -> str:
    base = Path(unquote(name)).name
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", base).strip()
    return cleaned or f"raw_loom_{int(time.time())}.mp4"


def open_in_file_manager(path: Path, select_file: bool = False) -> bool:
    system = platform.system()
    try:
        target = path.resolve()
        if select_file and target.is_file():
            if system == "Windows":
                subprocess.Popen(["explorer", "/select,", str(target)])
                return True
            if system == "Darwin":
                subprocess.Popen(["open", "-R", str(target)])
                return True
            target = target.parent
        if target.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        if system == "Windows":
            os.startfile(str(target))  # type: ignore[attr-defined]
        elif system == "Darwin":
            subprocess.Popen(["open", str(target)])
        else:
            subprocess.Popen(["xdg-open", str(target)])
        return True
    except Exception:
        return False


def browse_directory_dialog(initial_dir: Optional[str] = None) -> Optional[str]:
    """Open a native OS Folder Picker dialog via tkinter (returns selected path or None)."""
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        try:
            root.attributes("-topmost", True)
        except Exception:
            pass
        chosen = filedialog.askdirectory(
            title="Select Separate Local Project Folder for Loom Video",
            initialdir=initial_dir or str(Path.home() / "Videos"),
            mustexist=False,
        )
        root.destroy()
        return chosen if chosen else None
    except Exception:
        return None


def is_inside_template_repo(target: Path) -> bool:
    try:
        resolved = target.resolve()
        tpl = TEMPLATE_ROOT.resolve()
        return resolved == tpl or tpl in resolved.parents
    except Exception:
        return False


def is_project_scaffolded(project_dir: Optional[Path]) -> bool:
    if project_dir is None or not project_dir.exists():
        return False
    return all((project_dir / f).is_dir() for f in FIXED_FOLDERS)


def discover_qa_images(project_dir: Optional[Path]) -> List[Dict[str, str]]:
    if project_dir is None:
        return []
    found: List[Dict[str, str]] = []
    for sub in ("qa_previews", "qa_final"):
        folder = project_dir / "05_working_files" / sub
        if folder.is_dir():
            for p in sorted(folder.glob("*.png")):
                found.append({
                    "group": sub,
                    "name": p.name,
                    "url": f"/media/qa/{sub}/{quote(p.name)}",
                })
    return found


def detect_final_output_fallback(project_dir: Optional[Path]) -> Optional[Dict[str, Any]]:
    if project_dir is None:
        return None
    out_dir = project_dir / "06_final_output"
    if not out_dir.is_dir():
        return None
    mp4s = sorted(
        [p for p in out_dir.iterdir() if p.is_file() and p.suffix.lower() == ".mp4"],
        key=lambda x: x.stat().st_mtime,
        reverse=True,
    )
    if not mp4s:
        return None
    vp = mp4s[0]
    srt = vp.with_suffix(".srt")
    thumb = out_dir / "thumbnail.png"
    st = vp.stat()
    return {
        "video_path": str(vp.resolve()),
        "video_name": vp.name,
        "output_dir": str(out_dir.resolve()),
        "srt_path": str(srt.resolve()) if srt.exists() else None,
        "thumbnail_path": str(thumb.resolve()) if thumb.exists() else None,
        "duration_str": "—",
        "resolution": "1920x1080 @ 30fps",
        "size_mb": round(st.st_size / (1024 * 1024), 2),
        "mtime": int(st.st_mtime),
        "loudness": "-14.0 LUFS",
    }


def ensure_browser_playable_mp4(video_path: Path, project_dir: Optional[Path], cache: Dict[str, Any]) -> Path:
    """
    Verify the video uses browser-decodable H.264 yuv420p. If a custom script wrote
    an unsupported codec (e.g., OpenCV mp4v), automatically create a cached H.264
    +faststart copy in 05_working_files/browser_preview.mp4 so HTML5 <video> always plays!
    """
    if not video_path.is_file():
        return video_path
    st = video_path.stat()
    sig = f"{video_path.resolve()}|{st.st_size}|{int(st.st_mtime)}"
    if cache.get("sig") == sig and cache.get("path") and Path(cache["path"]).is_file():
        return Path(cache["path"])

    playable = video_path
    try:
        pr = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name,pix_fmt", "-of", "json", str(video_path)],
            capture_output=True, text=True, check=True,
        )
        streams = json.loads(pr.stdout).get("streams", [])
        if streams:
            codec = streams[0].get("codec_name", "")
            pix = streams[0].get("pix_fmt", "")
            if codec != "h264" or pix != "yuv420p":
                preview_dir = (project_dir / "05_working_files") if project_dir else video_path.parent
                preview_dir.mkdir(parents=True, exist_ok=True)
                preview_mp4 = preview_dir / "browser_preview_h264.mp4"
                subprocess.run(
                    [
                        "ffmpeg", "-y", "-v", "error", "-i", str(video_path),
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                        "-profile:v", "high", "-level", "4.1", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                        str(preview_mp4),
                    ],
                    check=True,
                )
                if preview_mp4.is_file() and preview_mp4.stat().st_size > 1000:
                    playable = preview_mp4
    except Exception:
        playable = video_path

    cache["sig"] = sig
    cache["path"] = str(playable)
    return playable


HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>GlennBot Loom Studio — All-in-One Video Brand Editor</title>
  <style>
    :root {
      --bg: #050B14;
      --panel: #0B1324;
      --panel-2: #0F1A31;
      --border: rgba(0, 240, 255, 0.22);
      --border-strong: rgba(0, 240, 255, 0.65);
      --cyan: #00F0FF;
      --emerald: #10B981;
      --amber: #F59E0B;
      --danger: #EF4444;
      --text: #F8FAFC;
      --sub: #CBD5E1;
      --muted: #94A3B8;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
      background:
        radial-gradient(960px 520px at 50% -90px, rgba(0, 240, 255, 0.14), transparent 70%),
        linear-gradient(rgba(0, 240, 255, 0.028) 1px, transparent 1px),
        linear-gradient(90deg, rgba(0, 240, 255, 0.028) 1px, transparent 1px),
        var(--bg);
      background-size: 100% 100%, 48px 48px, 48px 48px, 100% 100%;
      color: var(--text);
      min-height: 100vh;
      padding: 22px 18px 110px;
    }
    .wrap { max-width: 1040px; margin: 0 auto; }

    /* Header */
    .header {
      display: flex; align-items: center; justify-content: space-between; gap: 16px;
      padding: 18px 22px; border-radius: 18px;
      background: rgba(11, 19, 36, 0.94);
      border: 1px solid var(--border);
      box-shadow: 0 18px 48px rgba(0, 0, 0, 0.45), 0 0 28px rgba(0, 240, 255, 0.08);
      margin-bottom: 16px; flex-wrap: wrap;
    }
    .brand { display: flex; align-items: center; gap: 15px; }
    .avatar {
      width: 60px; height: 60px; border-radius: 50%; object-fit: cover;
      border: 2px solid var(--cyan); box-shadow: 0 0 20px rgba(0, 240, 255, 0.35);
      background: #172233; flex-shrink: 0;
    }
    .eyebrow {
      display: inline-block; font-size: 10.5px; font-weight: 800; letter-spacing: 0.12em;
      text-transform: uppercase; color: var(--cyan);
      background: rgba(0, 240, 255, 0.10); border: 1px solid rgba(0, 240, 255, 0.35);
      padding: 3px 10px; border-radius: 999px; margin-bottom: 5px;
    }
    h1 { margin: 0; font-size: 21px; font-weight: 800; }
    .header-sub { margin: 3px 0 0; font-size: 12.5px; color: var(--muted); }
    .header-right { display: flex; align-items: center; gap: 9px; flex-wrap: wrap; }
    .pill {
      display: inline-flex; align-items: center; gap: 8px;
      padding: 6px 12px; border-radius: 999px; font-size: 12px; font-weight: 600;
      background: rgba(5, 11, 20, 0.85); border: 1px solid var(--border); color: var(--sub);
    }
    .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--emerald); box-shadow: 0 0 10px var(--emerald); }
    .dot.cyan { background: var(--cyan); box-shadow: 0 0 10px var(--cyan); }
    .dot.amber { background: var(--amber); box-shadow: 0 0 10px var(--amber); }

    /* Navigation Tabs */
    .tabs { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-bottom: 18px; }
    .tab-btn {
      cursor: pointer; border: 1px solid var(--border);
      background: rgba(11, 19, 36, 0.85); color: var(--sub);
      padding: 12px 14px; border-radius: 13px; font-size: 13.5px; font-weight: 700;
      display: flex; align-items: center; justify-content: center; gap: 9px;
      transition: all 0.15s ease;
    }
    .tab-btn:hover { border-color: var(--border-strong); color: var(--text); }
    .tab-btn.active {
      background: rgba(0, 240, 255, 0.12); border-color: var(--cyan); color: var(--text);
      box-shadow: 0 0 22px rgba(0, 240, 255, 0.15);
    }
    .tab-num {
      width: 22px; height: 22px; border-radius: 50%; font-size: 11.5px; font-weight: 800;
      display: inline-flex; align-items: center; justify-content: center;
      background: rgba(148, 163, 184, 0.2); color: var(--text);
    }
    .tab-btn.active .tab-num { background: var(--cyan); color: #050B14; }
    .tab-btn.done .tab-num { background: var(--emerald); color: #050B14; }
    .tab-pane { display: none; }
    .tab-pane.active { display: block; }

    /* Cards & Controls */
    .card {
      background: rgba(11, 19, 36, 0.93);
      border: 1px solid var(--border);
      border-radius: 16px; padding: 20px 22px; margin-bottom: 16px;
      box-shadow: 0 12px 32px rgba(0, 0, 0, 0.35);
    }
    .card.highlight { border-color: var(--border-strong); box-shadow: 0 0 26px rgba(0, 240, 255, 0.10); }
    .card.emerald-glow { border-color: rgba(16, 185, 129, 0.65); box-shadow: 0 0 30px rgba(16, 185, 129, 0.14); }
    .card-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 12px; flex-wrap: wrap; }
    .card-title { display: flex; align-items: center; gap: 10px; font-size: 15.5px; font-weight: 700; }
    .step-badge {
      font-size: 10.5px; font-weight: 800; color: #050B14; background: var(--cyan);
      padding: 2px 8px; border-radius: 6px; letter-spacing: 0.05em; text-transform: uppercase;
    }
    .step-badge.green { background: var(--emerald); }
    .card-desc { margin: -4px 0 12px; font-size: 13px; color: var(--muted); line-height: 1.45; }

    .btn-row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
    .btn {
      cursor: pointer; border: 1px solid var(--border-strong);
      background: rgba(0, 240, 255, 0.10); color: var(--text);
      padding: 8px 14px; border-radius: 9px; font-size: 13px; font-weight: 600;
      transition: all 0.15s ease; display: inline-flex; align-items: center; gap: 7px;
      text-decoration: none;
    }
    .btn:hover:not(:disabled) { background: rgba(0, 240, 255, 0.22); transform: translateY(-1px); }
    .btn:disabled { opacity: 0.45; cursor: not-allowed; }
    .btn.secondary { border-color: rgba(148, 163, 184, 0.35); background: rgba(15, 23, 42, 0.8); color: var(--sub); }
    .btn.secondary:hover:not(:disabled) { border-color: var(--cyan); color: var(--text); }
    .btn.emerald { border-color: rgba(16, 185, 129, 0.7); background: rgba(16, 185, 129, 0.16); color: var(--text); }
    .btn.emerald:hover:not(:disabled) { background: rgba(16, 185, 129, 0.28); }
    .btn.primary-grad {
      border: none; color: #050B14; font-weight: 800;
      background: linear-gradient(135deg, var(--cyan), var(--emerald));
      box-shadow: 0 0 20px rgba(0, 240, 255, 0.30);
    }
    .btn.primary-grad:hover { box-shadow: 0 0 28px rgba(0, 240, 255, 0.50); }
    .btn.danger { border-color: rgba(239, 68, 68, 0.5); background: rgba(239, 68, 68, 0.12); color: #FCA5A5; }
    .btn.danger:hover { background: rgba(239, 68, 68, 0.24); }

    .input-row { display: flex; gap: 8px; align-items: stretch; flex-wrap: wrap; }
    .input-row input[type="text"] { flex: 1; min-width: 280px; }
    select, input[type="text"], textarea {
      width: 100%; padding: 10px 12px; border-radius: 9px;
      background: rgba(5, 11, 20, 0.92); border: 1px solid rgba(148, 163, 184, 0.32);
      color: var(--text); font-family: inherit; font-size: 13.5px; outline: none;
    }
    input[type="text"].mono { font-family: Consolas, "Cascadia Code", monospace; font-size: 12.8px; color: var(--cyan); }
    select:focus, input[type="text"]:focus, textarea:focus {
      border-color: var(--cyan); box-shadow: 0 0 0 3px rgba(0, 240, 255, 0.14);
    }

    .status-strip {
      margin-top: 11px; padding: 11px 14px; border-radius: 10px;
      display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap;
      background: rgba(245, 158, 11, 0.10); border: 1px solid rgba(245, 158, 11, 0.45);
      font-size: 13px;
    }
    .status-strip.ready { background: rgba(16, 185, 129, 0.12); border-color: rgba(16, 185, 129, 0.55); }
    .dropzone {
      border: 1.5px dashed rgba(0, 240, 255, 0.42); border-radius: 12px; padding: 16px;
      text-align: center; background: rgba(5, 11, 20, 0.55); transition: all 0.15s ease; cursor: pointer;
    }
    .dropzone.dragover { border-color: var(--cyan); background: rgba(0, 240, 255, 0.12); }
    .dropzone strong { color: var(--cyan); }
    .progress-wrap {
      display: none; margin-top: 10px; background: rgba(5, 11, 20, 0.9);
      border-radius: 999px; height: 9px; overflow: hidden; border: 1px solid var(--border);
    }
    .progress-bar { height: 100%; width: 0%; background: linear-gradient(90deg, var(--cyan), var(--emerald)); transition: width 0.15s linear; }

    /* Radio Cards */
    .options { display: grid; gap: 10px; }
    .options.cols-2 { grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); }
    .opt {
      display: flex; align-items: flex-start; gap: 11px; padding: 12px 14px; border-radius: 11px;
      cursor: pointer; background: rgba(5, 11, 20, 0.65); border: 1px solid rgba(148, 163, 184, 0.22);
      transition: all 0.15s ease;
    }
    .opt:hover { background: var(--panel-2); border-color: rgba(0, 240, 255, 0.45); }
    .opt input[type="radio"] { margin-top: 3px; accent-color: var(--cyan); width: 16px; height: 16px; flex-shrink: 0; }
    .opt.selected { background: rgba(0, 240, 255, 0.09); border-color: var(--cyan); box-shadow: 0 0 18px rgba(0, 240, 255, 0.12); }
    .opt-title { font-size: 13.8px; font-weight: 700; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .rec { font-size: 10px; font-weight: 800; text-transform: uppercase; color: #050B14; background: var(--emerald); padding: 2px 7px; border-radius: 999px; }
    .opt-sub { font-size: 12.2px; color: var(--muted); margin-top: 3px; line-height: 1.4; }
    .manual-section { transition: opacity 0.2s ease; }
    .manual-section.autopilot-dim { opacity: 0.56; }
    .grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 12px; margin-top: 10px; }
    label.field-lbl { display: block; font-size: 12px; font-weight: 700; color: var(--sub); margin-bottom: 5px; }

    /* Live Progress & Console */
    .stepper { display: grid; grid-template-columns: repeat(6, 1fr); gap: 8px; margin-bottom: 14px; }
    @media (max-width: 780px) { .stepper { grid-template-columns: repeat(2, 1fr); } }
    .step-item {
      padding: 10px 10px; border-radius: 10px; text-align: center; font-size: 12px; font-weight: 700;
      background: rgba(5, 11, 20, 0.75); border: 1px solid rgba(148, 163, 184, 0.2); color: var(--muted);
    }
    .step-item.active { border-color: var(--cyan); color: var(--cyan); background: rgba(0, 240, 255, 0.10); box-shadow: 0 0 16px rgba(0, 240, 255, 0.16); }
    .step-item.done { border-color: rgba(16, 185, 129, 0.6); color: var(--emerald); background: rgba(16, 185, 129, 0.10); }
    .big-progress {
      height: 12px; border-radius: 999px; background: rgba(5, 11, 20, 0.9);
      border: 1px solid var(--border); overflow: hidden; margin-bottom: 8px;
    }
    .big-progress-fill { height: 100%; width: 0%; background: linear-gradient(90deg, var(--cyan), var(--emerald)); transition: width 0.35s ease; }
    .console {
      background: #030710; border: 1px solid rgba(0, 240, 255, 0.24); border-radius: 12px;
      height: 360px; overflow-y: auto; padding: 14px;
      font-family: Consolas, "Cascadia Code", monospace; font-size: 12.5px; line-height: 1.55;
    }
    .log-line { display: flex; gap: 10px; margin-bottom: 4px; word-break: break-word; }
    .log-ts { color: #64748B; flex-shrink: 0; }
    .log-src { color: var(--cyan); font-weight: 700; min-width: 92px; flex-shrink: 0; }
    .log-msg { color: var(--sub); }
    .log-line.success .log-msg { color: var(--emerald); font-weight: 600; }
    .log-line.warn .log-msg { color: var(--amber); }
    .log-line.error .log-msg { color: #FCA5A5; font-weight: 700; }
    .log-line.agent .log-src { color: var(--emerald); }

    /* QA Gallery */
    .qa-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 10px; }
    .qa-card {
      background: rgba(5, 11, 20, 0.85); border: 1px solid var(--border); border-radius: 10px;
      overflow: hidden; text-decoration: none; color: var(--sub); transition: transform 0.15s ease;
    }
    .qa-card:hover { transform: translateY(-2px); border-color: var(--cyan); }
    .qa-card img { width: 100%; height: 126px; object-fit: cover; display: block; }
    .qa-card span { display: block; padding: 7px 9px; font-size: 11.5px; font-family: Consolas, monospace; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

    /* Zero-API Gemini 3D Sprite Sheet Studio */
    .card.sprite-glow { border-color: rgba(232, 121, 249, 0.60); box-shadow: 0 0 32px rgba(232, 121, 249, 0.14), 0 18px 46px rgba(0, 0, 0, 0.45); }
    .slot-pills { display: flex; flex-wrap: wrap; gap: 7px; margin: 10px 0 12px; }
    .slot-pill {
      display: inline-flex; align-items: center; gap: 6px; padding: 5px 11px; border-radius: 999px;
      font-size: 11.8px; font-weight: 700; color: var(--text);
      background: rgba(0, 240, 255, 0.08); border: 1px solid rgba(0, 240, 255, 0.35);
    }
    .slot-pill b { color: var(--cyan); }
    .sprite-prompt {
      width: 100%; min-height: 150px; resize: vertical; padding: 12px 14px; border-radius: 10px;
      background: #030710; border: 1px solid rgba(0, 240, 255, 0.32); color: #E2E8F0;
      font-family: Consolas, "Cascadia Code", monospace; font-size: 12px; line-height: 1.5;
    }
    .sprite-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 10px; margin-top: 12px; }
    .sprite-tile {
      border-radius: 12px; overflow: hidden; border: 1px solid rgba(0, 240, 255, 0.32);
      background: #050B14; text-align: center;
    }
    .sprite-checker {
      height: 124px; display: flex; align-items: center; justify-content: center; padding: 10px;
      background-image:
        linear-gradient(45deg, #10192b 25%, transparent 25%),
        linear-gradient(-45deg, #10192b 25%, transparent 25%),
        linear-gradient(45deg, transparent 75%, #10192b 75%),
        linear-gradient(-45deg, transparent 75%, #10192b 75%);
      background-size: 18px 18px; background-position: 0 0, 0 9px, 9px -9px, -9px 0;
      background-color: #080f1d;
    }
    .sprite-checker img { max-width: 100%; max-height: 100%; object-fit: contain; filter: drop-shadow(0 4px 12px rgba(0,0,0,0.6)); }
    .sprite-tile-lbl { padding: 7px 8px; font-size: 11.5px; font-weight: 700; color: var(--sub); border-top: 1px solid rgba(148,163,184,0.16); }
    .sprite-tile-lbl small { display: block; font-size: 10.5px; color: var(--muted); font-weight: 500; margin-top: 2px; }
    .sens-bar {
      display: flex; align-items: center; gap: 12px; flex-wrap: wrap;
      margin-top: 12px; padding: 10px 14px; border-radius: 10px;
      background: rgba(5, 11, 20, 0.85); border: 1px solid var(--border); font-size: 12.5px; color: var(--sub);
    }
    .sens-bar input[type="range"] { flex: 1; min-width: 140px; accent-color: var(--cyan); }

    /* Video Player Delivery */
    .video-shell {
      position: relative; border-radius: 16px; overflow: hidden;
      border: 2px solid rgba(0, 240, 255, 0.55);
      box-shadow: 0 22px 54px rgba(0, 0, 0, 0.65), 0 0 36px rgba(0, 240, 255, 0.16);
      background: #000;
    }
    .video-shell video { width: 100%; aspect-ratio: 16 / 9; display: block; max-height: 540px; background: #000; }
    .player-bar {
      display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;
      margin-top: 12px; padding: 10px 14px; border-radius: 10px;
      background: rgba(5, 11, 20, 0.85); border: 1px solid var(--border);
      font-size: 12.8px; color: var(--sub);
    }
    .metrics-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 10px; margin: 14px 0; }
    .metric-box { background: rgba(5, 11, 20, 0.85); border: 1px solid var(--border); border-radius: 11px; padding: 11px 14px; }
    .metric-lbl { font-size: 11px; text-transform: uppercase; letter-spacing: 0.08em; color: var(--muted); }
    .metric-val { font-size: 16px; font-weight: 800; color: var(--cyan); margin-top: 3px; }
    .path-copy-box {
      display: flex; align-items: center; gap: 8px; flex-wrap: wrap;
      background: rgba(5, 11, 20, 0.9); border: 1px solid rgba(16, 185, 129, 0.4);
      border-radius: 11px; padding: 10px 14px; margin-bottom: 14px;
    }
    .path-copy-box code { flex: 1; min-width: 240px; font-family: Consolas, monospace; font-size: 12.8px; color: var(--text); word-break: break-all; }

    /* Sticky Footer */
    .footer-bar {
      position: fixed; left: 0; right: 0; bottom: 0; z-index: 20;
      background: rgba(5, 11, 20, 0.95); backdrop-filter: blur(12px);
      border-top: 1px solid var(--border); padding: 13px 20px;
    }
    .footer-inner { max-width: 1040px; margin: 0 auto; display: flex; align-items: center; justify-content: space-between; gap: 14px; flex-wrap: wrap; }
    .footer-status { font-size: 13px; color: var(--sub); }
    .footer-status strong { color: var(--cyan); }
    .btn-submit {
      cursor: pointer; border: none; border-radius: 11px; padding: 11px 24px;
      font-size: 14px; font-weight: 800; color: #050B14;
      background: linear-gradient(135deg, var(--cyan), var(--emerald));
      box-shadow: 0 0 24px rgba(0, 240, 255, 0.34); transition: all 0.15s ease;
    }
    .btn-submit:hover:not(:disabled) { transform: translateY(-1px); box-shadow: 0 0 32px rgba(0, 240, 255, 0.55); }
    .btn-submit:disabled { opacity: 0.4; cursor: not-allowed; box-shadow: none; }

    .toast {
      position: fixed; top: 20px; right: 20px; z-index: 50; display: none;
      padding: 11px 16px; border-radius: 11px; font-size: 13px; font-weight: 700;
      background: rgba(11, 19, 36, 0.96); border: 1px solid var(--emerald); color: var(--emerald);
      box-shadow: 0 12px 30px rgba(0, 0, 0, 0.5);
    }
    .err-banner {
      display: none; margin-bottom: 14px; padding: 11px 14px; border-radius: 10px;
      background: rgba(239, 68, 68, 0.14); border: 1px solid rgba(239, 68, 68, 0.55);
      color: #FCA5A5; font-size: 13px; font-weight: 600;
    }
  </style>
</head>
<body>
  <div id="toast" class="toast"></div>
  <div class="wrap">
    <div class="header">
      <div class="brand">
        <img class="avatar" src="/assets/profile_picture" alt="GlennBot Automations" onerror="this.style.display='none'" />
        <div>
          <span class="eyebrow">GlennBot Automations • Local Studio UI</span>
          <h1>GlennBot Loom Video Brand Editor</h1>
          <p class="header-sub" id="projectSubtitle">Select or initialize a separate local video folder to begin</p>
        </div>
      </div>
      <div class="header-right">
        <div class="pill"><span class="dot cyan" id="phaseDot"></span><span id="phasePillText">Phase: Setup &amp; Intake</span></div>
        <button type="button" class="btn primary-grad" id="headerNewVideoBtn" title="Reset UI to Step 1 and edit another video">+ Edit New Video</button>
        <button type="button" class="btn danger" id="shutdownBtn" title="Stop local Studio server">Stop Server</button>
      </div>
    </div>

    <div class="tabs">
      <button type="button" class="tab-btn active" id="tabBtnSetup" onclick="switchTab('setup')">
        <span class="tab-num">1</span> Setup &amp; Intake
      </button>
      <button type="button" class="tab-btn" id="tabBtnLogs" onclick="switchTab('logs')">
        <span class="tab-num">2</span> Live Logs &amp; QA
      </button>
      <button type="button" class="tab-btn" id="tabBtnVideo" onclick="switchTab('video')">
        <span class="tab-num">3</span> Final Video &amp; Export
      </button>
    </div>

    <div id="errBanner" class="err-banner"></div>

    <!-- ==================== TAB 1: SETUP & INTAKE ==================== -->
    <div class="tab-pane active" id="pane-setup">
      <div class="card highlight">
        <div class="card-head">
          <div class="card-title"><span class="step-badge">Step 1</span> Target Local Video Project Folder</div>
          <div class="pill"><span class="dot amber" id="folderDot"></span><span id="folderStatusBadge">Not Initialized</span></div>
        </div>
        <p class="card-desc">Choose a <strong>separate local folder</strong> outside your GitHub repo (e.g., <code>C:\Users\...\Videos\SYS05_Demo</code>). Clicking <strong>Initialize 6 Folders</strong> creates all fixed folders, copies brand assets, and copies scripts cleanly without touching Git.</p>
        <div class="input-row">
          <input type="text" id="targetDirInput" class="mono" placeholder="Paste or browse a separate local folder path..." />
          <button type="button" class="btn secondary" id="browseFolderBtn">Browse Folder...</button>
          <button type="button" class="btn emerald" id="initFolderBtn">Initialize 6 Folders</button>
        </div>
        <div class="status-strip" id="folderStrip">
          <div id="folderStripText">Enter or browse a target folder, then click <strong>Initialize 6 Folders</strong>.</div>
        </div>
      </div>

      <div class="card highlight">
        <div class="card-head">
          <div class="card-title"><span class="step-badge">Step 2</span> Raw Loom Video in <code>01_raw_video/</code></div>
          <div class="btn-row">
            <button type="button" class="btn" id="openRawBtn" disabled>Open 01_raw_video Folder</button>
            <button type="button" class="btn secondary" id="refreshBtn">Refresh</button>
          </div>
        </div>
        <div class="dropzone" id="dropzone">
          <div>Drop a <strong>.mp4 / .mov / .mkv / .webm</strong> file here, or <strong>click to browse</strong> (or paste directly via Open Folder)</div>
          <input type="file" id="fileInput" accept=".mp4,.mov,.mkv,.webm,.avi,.m4v,video/*" style="display:none" />
          <div class="progress-wrap" id="uploadProgWrap"><div class="progress-bar" id="uploadProgBar"></div></div>
        </div>
        <div class="status-strip" id="videoStatus">
          <div id="videoStatusText">Initialize a project folder first, then place your raw recording in <code>01_raw_video/</code>.</div>
          <div id="videoSelectWrap" style="min-width:260px; display:none;">
            <select id="rawVideoSelect" name="raw_video_filename"></select>
          </div>
        </div>
      </div>

      <form id="intakeForm">
        <div class="card highlight">
          <div class="card-head">
            <div class="card-title"><span class="step-badge green">Q1</span> Bahala na ba ako sa buong editing? (Full Autopilot Switch)</div>
          </div>
          <div class="options cols-2">
            <label class="opt selected">
              <input type="radio" name="autopilot" value="yes" checked />
              <div>
                <div class="opt-title">Yes — Bahala Ka Na (Full Autopilot) <span class="rec">Recommended</span></div>
                <div class="opt-sub">Auto-apply all Recommended GlennBot branding, smart trim, captions, PII blurs &amp; -14 LUFS mastering.</div>
              </div>
            </label>
            <label class="opt">
              <input type="radio" name="autopilot" value="no" />
              <div>
                <div class="opt-title">No — Let Me Customize Q2–Q7</div>
                <div class="opt-sub">Pick custom preferences for Video Goal, Audio/VO, Captions, Pacing &amp; Branding below.</div>
              </div>
            </label>
          </div>
        </div>

        <div id="manualSection" class="manual-section autopilot-dim">
          <div class="card">
            <div class="card-head"><div class="card-title"><span class="step-badge">Q2</span> Video Goal / Audience</div></div>
            <div class="options">
              <label class="opt selected"><input type="radio" name="video_goal" value="client_demo" checked /><div><div class="opt-title">Client Demo / Portfolio Showcase <span class="rec">Recommended</span></div><div class="opt-sub">Persuasive SaaS demo highlighting architecture, live execution &amp; outcomes.</div></div></label>
              <label class="opt"><input type="radio" name="video_goal" value="tutorial" /><div><div class="opt-title">Tutorial / Walkthrough</div><div class="opt-sub">Step-by-step instructional pacing with clear visual callouts.</div></div></label>
              <label class="opt"><input type="radio" name="video_goal" value="quick_pitch" /><div><div class="opt-title">Quick Pitch / Outreach Loom</div><div class="opt-sub">Tight, punchy 5-second hook optimized for busy prospects.</div></div></label>
            </div>
          </div>

          <div class="card">
            <div class="card-head"><div class="card-title"><span class="step-badge">Q3</span> Voiceover &amp; Audio Handling</div></div>
            <div class="options">
              <label class="opt selected"><input type="radio" name="audio_mode" value="auto_detect" checked /><div><div class="opt-title">Auto-Detect (Keep Spoken Mic OR Free Edge-TTS if Silent) <span class="rec">Recommended</span></div><div class="opt-sub">Masters your real voice if recorded; generates studio Edge-TTS if silent screen recording.</div></div></label>
              <label class="opt"><input type="radio" name="audio_mode" value="edge_tts_replace" /><div><div class="opt-title">Always Generate Studio Edge-TTS Narration</div><div class="opt-sub">Mute raw audio and generate clean AI narration + ambient BGM &amp; glass UI chimes.</div></div></label>
              <label class="opt"><input type="radio" name="audio_mode" value="keep_original_audio" /><div><div class="opt-title">Keep Original Recording Audio Only</div><div class="opt-sub">Keep mic track normalized to -14 LUFS with subtle ducked BGM.</div></div></label>
            </div>
          </div>

          <div class="card">
            <div class="card-head"><div class="card-title"><span class="step-badge">Q4</span> Auto-Captions &amp; On-Screen Callouts</div></div>
            <div class="options">
              <label class="opt selected"><input type="radio" name="captions_mode" value="full_captions_and_callouts" checked /><div><div class="opt-title">Full Word-Highlighted Auto-Captions + Step Pills &amp; Lower Thirds <span class="rec">Recommended</span></div><div class="opt-sub">Neon-cyan active-word captions in dedicated bottom strip + animated Lower Thirds &amp; Step Pills.</div></div></label>
              <label class="opt"><input type="radio" name="captions_mode" value="captions_only" /><div><div class="opt-title">Clean Auto-Captions Only</div><div class="opt-sub">Synced bottom-strip captions without extra overlays.</div></div></label>
              <label class="opt"><input type="radio" name="captions_mode" value="callouts_only" /><div><div class="opt-title">Minimal Key-Point Titles Only</div><div class="opt-sub">Lower Thirds &amp; callout badges only, no subtitle track.</div></div></label>
            </div>
          </div>

          <div class="card">
            <div class="card-head"><div class="card-title"><span class="step-badge">Q5</span> Pacing &amp; Dead-Air Cleanup</div></div>
            <div class="options">
              <label class="opt selected"><input type="radio" name="pacing_mode" value="smart_trim" checked /><div><div class="opt-title">Smart Trim <span class="rec">Recommended</span></div><div class="opt-sub">Remove dead loading spinners, accidental flashes &amp; silences &gt;1.5s naturally.</div></div></label>
              <label class="opt"><input type="radio" name="pacing_mode" value="tight_fast" /><div><div class="opt-title">Tight / Fast-Paced</div><div class="opt-sub">Aggressive trimming &amp; smooth speed-ramps on repetitive typing/waits.</div></div></label>
              <label class="opt"><input type="radio" name="pacing_mode" value="keep_timing" /><div><div class="opt-title">Keep Original Timing</div><div class="opt-sub">No timeline cuts; apply branding, privacy blurs &amp; captions only.</div></div></label>
            </div>
          </div>

          <div class="card">
            <div class="card-head"><div class="card-title"><span class="step-badge">Q6</span> Intro / Outro &amp; Branding Treatment</div></div>
            <div class="options cols-2">
              <label class="opt selected"><input type="radio" name="branding_mode" value="full_branding" checked /><div><div class="opt-title">Full GlennBot Branding <span class="rec">Recommended</span></div><div class="opt-sub">Cover Intro + rounded cyan viewport + Profile watermark + CTA Outro + thumbnail.</div></div></label>
              <label class="opt"><input type="radio" name="branding_mode" value="subtle_branding" /><div><div class="opt-title">Subtle Branding Only</div><div class="opt-sub">Corner Profile badge + branded captions &amp; chrome crop only.</div></div></label>
            </div>
          </div>

          <div class="card">
            <div class="card-head"><div class="card-title"><span class="step-badge green">Q7</span> Local Motion Graphics &amp; Frame Rate (Zero API Keys)</div></div>
            <div class="options">
              <label class="opt selected"><input type="radio" name="motion_preset" value="ae_svg" checked /><div><div class="opt-title">After Effects-Style SVG + Full Motion FX <span class="rec">Recommended</span></div><div class="opt-sub">Rotating vector HUD intro/outro, kinetic channel stinger bumpers, animated SVG workflow pipeline &amp; KPI impact grids, rolling metric counters, live bezel progress bar, 3D tilt, focus boxes, click ripples &amp; bouncy captions.</div></div></label>
              <label class="opt"><input type="radio" name="motion_preset" value="full_motion" /><div><div class="opt-title">Fast Python Motion FX (No Browser Vector Pass)</div><div class="opt-sub">Particles, light sheen, subtle 3D tilt, focus boxes, click ripples, callouts &amp; spring captions rendered purely in OpenCV/Pillow.</div></div></label>
              <label class="opt"><input type="radio" name="motion_preset" value="subtle_motion" /><div><div class="opt-title">Clean &amp; Subtle Motion</div><div class="opt-sub">Smooth cosine zooms, intro sheen &amp; spring-pop captions only.</div></div></label>
              <label class="opt"><input type="radio" name="motion_preset" value="off" /><div><div class="opt-title">Classic Flat Style</div><div class="opt-sub">Standard studio framing &amp; clean fades without motion FX.</div></div></label>
            </div>
            <div class="grid-2" style="margin-top:12px;">
              <div>
                <label class="field-lbl" for="targetFpsSelect">Render Frame Rate</label>
                <select id="targetFpsSelect" name="target_fps">
                  <option value="30" selected>30 fps (Recommended — Fast Local Render)</option>
                  <option value="60">60 fps (Ultra-Smooth Motion Graphics)</option>
                </select>
              </div>
              <div style="display:flex; align-items:flex-end;">
                <label style="display:flex; align-items:center; gap:9px; cursor:pointer; padding:10px 12px; border-radius:9px; border:1px solid rgba(148,163,184,0.28); background:rgba(5,11,20,0.85); width:100%; font-size:13px; color:var(--sub);">
                  <input type="checkbox" id="showWaveformChk" name="show_waveform" checked style="accent-color:var(--cyan); width:16px; height:16px;" />
                  <span>Show live voice-reactive neon waveform pill in bottom-right bezel</span>
                </label>
              </div>
            </div>
            <div style="margin-top:10px;">
              <label style="display:flex; align-items:center; gap:10px; cursor:pointer; padding:11px 14px; border-radius:10px; border:1px solid rgba(232,121,249,0.42); background:rgba(232,121,249,0.07); width:100%; font-size:13px; color:var(--text);">
                <input type="checkbox" id="enableSpriteSheetChk" name="enable_sprite_sheet" checked style="accent-color:#E879F9; width:16px; height:16px;" />
                <span><strong>Gemini 3D Sprite Sheet Studio (Zero-API)</strong> — After analyzing your video, generate a copy-paste prompt for free Gemini web so you can drop 1 custom 3D icon sheet for Motion Graphics (or click Skip anytime).</span>
              </label>
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-head"><div class="card-title"><span class="step-badge">Q8</span> Custom Title, CTA &amp; Privacy Notes (Optional)</div></div>
          <div class="options cols-2">
            <label class="opt selected"><input type="radio" name="title_mode" value="auto" checked /><div><div class="opt-title">Auto-Generate from Video Content <span class="rec">Recommended</span></div><div class="opt-sub">Craft an on-brand title, subtitle &amp; CTA automatically from the recording.</div></div></label>
            <label class="opt"><input type="radio" name="title_mode" value="custom" /><div><div class="opt-title">Use Custom Title / CTA</div><div class="opt-sub">Specify exact intro headline and outro CTA text.</div></div></label>
          </div>
          <div id="customTitleFields" class="grid-2" style="display:none;">
            <div><label class="field-lbl" for="customTitle">Intro Title</label><input type="text" id="customTitle" name="custom_title" placeholder="e.g., SYS-05: AI Voice Receptionist & Live Booking" /></div>
            <div><label class="field-lbl" for="customCta">Outro CTA</label><input type="text" id="customCta" name="custom_cta" placeholder="e.g., Book a Discovery Call • Test Live in Portfolio" /></div>
          </div>
          <div style="margin-top:12px;">
            <label class="field-lbl" for="specialNotes">Privacy Blur Targets / Special Notes</label>
            <textarea id="specialNotes" name="special_notes" rows="2" placeholder="Default: Auto-scrub personal emails, phone numbers, chat sidebars, Google avatars, File Explorer, browser tabs &amp; Windows taskbar..."></textarea>
          </div>
        </div>

        <div class="footer-bar" id="setupFooter">
          <div class="footer-inner">
            <div class="footer-status" id="footerStatus">Initialize your target folder and add a raw video to begin.</div>
            <button type="submit" class="btn-submit" id="submitBtn" disabled>Save &amp; Start Editing &rarr;</button>
          </div>
        </div>
      </form>
    </div>

    <!-- ==================== TAB 2: LIVE LOGS & QA ==================== -->
    <div class="tab-pane" id="pane-logs">
      <div class="card highlight">
        <div class="card-head">
          <div class="card-title"><span class="step-badge">Live Pipeline</span> Real-Time Build Progress</div>
          <span style="font-size:14px; font-weight:800; color:var(--cyan);" id="pctLabel">0%</span>
        </div>
        <div class="stepper" id="stepper">
          <div class="step-item" data-stage="intake">1. Intake</div>
          <div class="step-item" data-stage="analyze">2. Analyze</div>
          <div class="step-item" data-stage="storyboard">3. VO &amp; Captions</div>
          <div class="step-item" data-stage="preview_qa">4. Preview QA</div>
          <div class="step-item" data-stage="render">5. Render 1080p</div>
          <div class="step-item" data-stage="audit">6. Final Audit</div>
        </div>
        <div class="big-progress"><div class="big-progress-fill" id="bigProgFill"></div></div>
        <div style="font-size:13px; color:var(--sub);" id="liveStatusText">Waiting for intake submission...</div>
      </div>

      <!-- ZERO-API GEMINI 3D SPRITE SHEET STUDIO CARD -->
      <div class="card sprite-glow" id="spriteStudioCard" style="display:none;">
        <div class="card-head">
          <div class="card-title"><span class="step-badge" style="background:rgba(232,121,249,0.14); border-color:rgba(232,121,249,0.55); color:#F0ABFC;">Zero-API 3D Icons</span> Gemini Sprite Sheet Studio</div>
          <span class="status-pill" id="spriteStatusPill"><span class="dot cyan" id="spriteStatusDot"></span><span id="spriteStatusTxt">Waiting for Gemini Image</span></span>
        </div>
        <p class="card-desc">1) Click <strong>Copy Prompt for Gemini</strong> &rarr; 2) Paste into free <strong>Gemini Web</strong> to generate 1 single 3&times;2 3D icon sheet &rarr; 3) Drop that image below to auto-slice transparent 3D motion graphics!</p>

        <div class="slot-pills" id="spriteSlotPills"></div>

        <textarea class="sprite-prompt" id="spritePromptBox" readonly></textarea>
        <div class="btn-row" style="margin-top:10px; margin-bottom:14px;">
          <button type="button" class="btn primary-grad" id="copySpritePromptBtn">Copy Prompt for Gemini</button>
          <a class="btn" href="https://gemini.google.com/app" target="_blank" rel="noopener">Open Gemini Web &#8599;</a>
          <button type="button" class="btn secondary" id="skipSpritesBtn">Skip &mdash; Use Built-In Vector Icons</button>
        </div>

        <div class="dropzone" id="spriteDropzone" style="padding:18px 16px;">
          <div><strong>Drop your generated Gemini Sprite Sheet here</strong> (PNG / JPG / WEBP) or click to browse</div>
          <div style="font-size:12px; color:var(--muted); margin-top:4px;">Python automatically detects the 3&times;2 grid gutters, removes the background &amp; preserves neon 3D glow — zero API keys!</div>
          <input type="file" id="spriteFileInput" accept=".png,.jpg,.jpeg,.webp" style="display:none;" />
        </div>

        <div id="spritePreviewSection" style="display:none;">
          <div class="sens-bar">
            <span><strong>Transparent Matte Preview</strong> (<span id="spriteBgMeta">auto</span>) &bull; Edge Cleanup:</span>
            <input type="range" id="spriteSensSlider" min="10" max="85" value="50" />
            <span id="spriteSensVal" style="font-weight:800; color:var(--cyan); min-width:28px;">50</span>
            <button type="button" class="btn secondary" id="resliceSpritesBtn">Re-Slice</button>
          </div>
          <div class="sprite-grid" id="spritePreviewGrid"></div>
          <div class="btn-row" style="margin-top:14px;">
            <button type="button" class="btn emerald" id="approveSpritesBtn" style="padding:12px 22px; font-size:14px;">&#10003; Approve 3D Icons &amp; Start Rendering</button>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="card-head">
          <div class="card-title"><span class="step-badge green">Console</span> Antigravity &amp; Python Render Logs</div>
          <div class="btn-row">
            <button type="button" class="btn secondary" id="copyLogsBtn">Copy Logs</button>
          </div>
        </div>
        <div class="console" id="logConsole">
          <div class="log-line"><span class="log-ts">--:--:--</span><span class="log-src">[Studio]</span><span class="log-msg">Studio ready. Submit Phase 1 intake to stream live Antigravity &amp; FFmpeg logs here.</span></div>
        </div>
      </div>

      <div class="card" id="qaGalleryCard" style="display:none;">
        <div class="card-head">
          <div class="card-title"><span class="step-badge">QA Frames</span> Privacy Blur Previews &amp; Contact Sheets</div>
          <span style="font-size:12px; color:var(--muted);">Click any frame to open full resolution</span>
        </div>
        <div class="qa-grid" id="qaGrid"></div>
      </div>
    </div>

    <!-- ==================== TAB 3: FINAL PLAYABLE VIDEO ==================== -->
    <div class="tab-pane" id="pane-video">
      <div class="card" id="videoPendingCard">
        <div class="card-title" style="margin-bottom:8px;"><span class="step-badge">Pending</span> Final Video Not Rendered Yet</div>
        <p class="card-desc" style="margin:0;">Once Antigravity finishes rendering and auditing your 1080p30 Loom video in <code>06_final_output/</code>, the playable video player and Copy Path / Open Folder / Edit New Video buttons will appear right here automatically.</p>
      </div>

      <div class="card emerald-glow" id="videoReadyCard" style="display:none;">
        <div class="card-head">
          <div class="card-title"><span class="step-badge green">Ready</span> <span id="finalVideoTitle">Polished Loom Video</span></div>
          <div class="btn-row">
            <button type="button" class="btn primary-grad" id="editNewVideoBtn">+ Edit New Video</button>
          </div>
        </div>

        <div class="video-shell">
          <video id="finalPlayer" controls playsinline preload="auto"></video>
        </div>

        <div class="player-bar">
          <span id="playerReadyStatus">Loading playable video stream...</span>
          <div class="btn-row">
            <button type="button" class="btn emerald" id="playPauseBtn">Play Video</button>
            <button type="button" class="btn secondary" id="openSystemPlayerBtn">Open in System Player</button>
          </div>
        </div>

        <div class="metrics-row">
          <div class="metric-box"><div class="metric-lbl">Duration</div><div class="metric-val" id="mDur">—</div></div>
          <div class="metric-box"><div class="metric-lbl">Video Spec</div><div class="metric-val" id="mRes">—</div></div>
          <div class="metric-box"><div class="metric-lbl">File Size</div><div class="metric-val" id="mSize">—</div></div>
          <div class="metric-box"><div class="metric-lbl">Audio Loudness</div><div class="metric-val" id="mLufs">—</div></div>
        </div>

        <div class="path-copy-box">
          <code id="finalVideoPathCode">—</code>
          <button type="button" class="btn emerald" id="copyVideoPathBtn">Copy Video Path</button>
          <button type="button" class="btn" id="copyFolderPathBtn">Copy Folder Path</button>
        </div>

        <div class="btn-row">
          <button type="button" class="btn emerald" id="openOutputSelectBtn">Open &amp; Highlight Video in Folder</button>
          <button type="button" class="btn secondary" id="openOutputDirBtn">Open 06_final_output Folder</button>
          <a class="btn secondary" id="downloadSrtBtn" href="/media/srt" download style="display:none;">Download Captions (.srt)</a>
          <button type="button" class="btn secondary" onclick="switchTab('logs')">Inspect QA Frames &amp; Logs</button>
        </div>
      </div>
    </div>
  </div>

  <script>
    const STAGE_ORDER = ["intake", "analyze", "storyboard", "preview_qa", "render", "audit"];
    const app = {
      activeTab: "setup",
      projectDir: "",
      scaffolded: false,
      videos: [],
      logCursor: 0,
      allLogs: [],
      lastPhase: "intake",
      loadedVideoKey: "",
      outputMeta: null,
      qaSig: "",
      spriteSig: "",
      notifiedSpriteReqId: 0,
      pollFailures: 0,
    };

    function toast(msg) {
      const t = document.getElementById("toast");
      t.textContent = msg;
      t.style.display = "block";
      clearTimeout(t._tid);
      t._tid = setTimeout(() => { t.style.display = "none"; }, 2600);
    }

    function showError(msg) {
      const el = document.getElementById("errBanner");
      el.textContent = msg;
      el.style.display = msg ? "block" : "none";
    }

    function switchTab(name) {
      app.activeTab = name;
      ["setup", "logs", "video"].forEach((k) => {
        document.getElementById("pane-" + k).classList.toggle("active", k === name);
      });
      document.getElementById("tabBtnSetup").classList.toggle("active", name === "setup");
      document.getElementById("tabBtnLogs").classList.toggle("active", name === "logs");
      document.getElementById("tabBtnVideo").classList.toggle("active", name === "video");
      document.getElementById("setupFooter").style.display = name === "setup" ? "block" : "none";
    }

    async function copyText(str, label) {
      if (!str) return;
      try {
        await navigator.clipboard.writeText(str);
      } catch (e) {
        const ta = document.createElement("textarea");
        ta.value = str; document.body.appendChild(ta); ta.select();
        document.execCommand("copy"); document.body.removeChild(ta);
      }
      toast(label + " copied to clipboard!");
    }

    async function startNewVideoWorkflow() {
      showError("");
      try {
        const res = await fetch("/api/new-video", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: "{}",
        });
        if (!res.ok) { showError("Could not reset Studio for a new video."); return; }
        toast("Resetting Studio for a new video...");
        window.location.reload();
      } catch (e) {
        showError("Studio server disconnected. Re-launch studio_app.py to start a new video.");
      }
    }

    document.getElementById("headerNewVideoBtn").addEventListener("click", startNewVideoWorkflow);
    document.getElementById("editNewVideoBtn").addEventListener("click", startNewVideoWorkflow);

    // Video player event bindings for guaranteed playback feedback
    const vidEl = document.getElementById("finalPlayer");
    const playPauseBtn = document.getElementById("playPauseBtn");
    const playerStatus = document.getElementById("playerReadyStatus");

    vidEl.addEventListener("loadedmetadata", () => {
      const d = vidEl.duration || 0;
      const m = Math.floor(d / 60);
      const s = (d % 60).toFixed(1).padStart(4, "0");
      playerStatus.innerHTML = `<strong style="color:var(--emerald)">&#10003; Playable 1080p stream loaded</strong> (${vidEl.videoWidth}x${vidEl.videoHeight}, ${m}:${s})`;
    });
    vidEl.addEventListener("play", () => { playPauseBtn.textContent = "Pause Video"; });
    vidEl.addEventListener("pause", () => { playPauseBtn.textContent = "Play Video"; });
    vidEl.addEventListener("ended", () => { playPauseBtn.textContent = "Replay Video"; });
    vidEl.addEventListener("error", () => {
      const code = vidEl.error ? vidEl.error.code : "unknown";
      playerStatus.innerHTML = `<strong style="color:#FCA5A5">Playback error (code ${code})</strong> — click <em>Open in System Player</em> or refresh.`;
    });

    playPauseBtn.addEventListener("click", async () => {
      try {
        if (vidEl.paused) await vidEl.play();
        else vidEl.pause();
      } catch (e) {
        playerStatus.textContent = "Click the video controls directly or use Open in System Player.";
      }
    });

    document.getElementById("openSystemPlayerBtn").addEventListener("click", async () => {
      await fetch("/api/open-folder", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ target: "play_video" }),
      });
    });

    function syncOptionStyles() {
      document.querySelectorAll(".opt").forEach((lbl) => {
        const inp = lbl.querySelector("input[type=radio]");
        if (inp) lbl.classList.toggle("selected", inp.checked);
      });
      const autoYes = document.querySelector('input[name="autopilot"]:checked').value === "yes";
      document.getElementById("manualSection").classList.toggle("autopilot-dim", autoYes);
      if (autoYes) {
        const defaults = {
          video_goal: "client_demo", audio_mode: "auto_detect",
          captions_mode: "full_captions_and_callouts", pacing_mode: "smart_trim",
          branding_mode: "full_branding", motion_preset: "ae_svg",
        };
        Object.entries(defaults).forEach(([k, v]) => {
          const r = document.querySelector(`input[name="${k}"][value="${v}"]`);
          if (r) r.checked = true;
        });
        document.getElementById("targetFpsSelect").value = "30";
        document.querySelectorAll("#manualSection .opt").forEach((lbl) => {
          const inp = lbl.querySelector("input[type=radio]");
          if (inp) lbl.classList.toggle("selected", inp.checked);
        });
      }
      const isCustom = document.querySelector('input[name="title_mode"]:checked').value === "custom";
      document.getElementById("customTitleFields").style.display = isCustom ? "grid" : "none";
      updateSubmitState();
    }

    document.querySelectorAll("#manualSection input[type=radio]").forEach((inp) => {
      inp.addEventListener("change", () => {
        document.querySelector('input[name="autopilot"][value="no"]').checked = true;
        syncOptionStyles();
      });
    });
    document.querySelectorAll('input[name="autopilot"], input[name="title_mode"]').forEach((inp) => {
      inp.addEventListener("change", syncOptionStyles);
    });

    function updateSubmitState() {
      const btn = document.getElementById("submitBtn");
      const st = document.getElementById("footerStatus");
      const autoYes = document.querySelector('input[name="autopilot"]:checked').value === "yes";
      if (!app.scaffolded) {
        btn.disabled = true;
        st.innerHTML = "Step 1: Choose a separate local folder &amp; click <strong>Initialize 6 Folders</strong>.";
      } else if (app.videos.length === 0) {
        btn.disabled = true;
        st.innerHTML = "Step 2: Waiting for a raw video inside <strong>01_raw_video/</strong>...";
      } else {
        btn.disabled = false;
        const chosen = document.getElementById("rawVideoSelect").value || app.videos[0].name;
        st.innerHTML = `Ready: <strong>${chosen}</strong> &bull; Mode: <strong>${autoYes ? "Full Autopilot" : "Custom"}</strong>`;
      }
    }

    document.getElementById("browseFolderBtn").addEventListener("click", async () => {
      showError("");
      const btn = document.getElementById("browseFolderBtn");
      btn.disabled = true; btn.textContent = "Opening Dialog...";
      try {
        const res = await fetch("/api/browse-folder", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ initial_dir: document.getElementById("targetDirInput").value.trim() }),
        });
        const data = await res.json();
        if (data.path) document.getElementById("targetDirInput").value = data.path;
        else if (data.error) showError(data.error);
      } finally {
        btn.disabled = false; btn.textContent = "Browse Folder...";
      }
    });

    document.getElementById("initFolderBtn").addEventListener("click", async () => {
      showError("");
      const pathVal = document.getElementById("targetDirInput").value.trim();
      if (!pathVal) { showError("Please enter or browse a target folder path first."); return; }
      const res = await fetch("/api/set-project", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ project_dir: pathVal, scaffold: true }),
      });
      const data = await res.json();
      if (!res.ok) { showError(data.error || "Could not initialize folder."); return; }
      app.logCursor = 0; app.allLogs = []; app.loadedVideoKey = "";
      document.getElementById("logConsole").innerHTML = "";
      toast("6 fixed folders & brand assets ready!");
      pollState();
    });

    document.getElementById("openRawBtn").addEventListener("click", async () => {
      await fetch("/api/open-folder", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ target: "raw" }) });
    });
    document.getElementById("refreshBtn").addEventListener("click", pollState);

    const dz = document.getElementById("dropzone");
    const fi = document.getElementById("fileInput");
    dz.addEventListener("click", () => { if (!app.scaffolded) { showError("Initialize your Target Project Folder (Step 1) first."); return; } fi.click(); });
    dz.addEventListener("dragover", (e) => { e.preventDefault(); dz.classList.add("dragover"); });
    dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
    dz.addEventListener("drop", (e) => {
      e.preventDefault(); dz.classList.remove("dragover");
      if (!app.scaffolded) { showError("Initialize your Target Project Folder (Step 1) first."); return; }
      if (e.dataTransfer.files && e.dataTransfer.files[0]) uploadFile(e.dataTransfer.files[0]);
    });
    fi.addEventListener("change", () => { if (fi.files && fi.files[0]) uploadFile(fi.files[0]); });

    function uploadFile(file) {
      showError("");
      const pw = document.getElementById("uploadProgWrap");
      const pb = document.getElementById("uploadProgBar");
      pw.style.display = "block"; pb.style.width = "4%";
      const xhr = new XMLHttpRequest();
      xhr.open("POST", "/api/upload", true);
      xhr.setRequestHeader("X-Filename", encodeURIComponent(file.name));
      xhr.upload.onprogress = (ev) => { if (ev.lengthComputable) pb.style.width = `${Math.max(5, Math.round((ev.loaded / ev.total) * 100))}%`; };
      xhr.onload = () => {
        pw.style.display = "none";
        if (xhr.status === 200) { toast("Uploaded " + file.name); pollState(); }
        else showError("Upload failed: " + xhr.responseText);
      };
      xhr.onerror = () => { pw.style.display = "none"; showError("Upload interrupted."); };
      xhr.send(file);
    }

    document.getElementById("intakeForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      showError("");
      if (!app.scaffolded || app.videos.length === 0) {
        showError("Initialize your target folder and drop a raw video inside 01_raw_video/ first.");
        return;
      }
      const fd = new FormData(e.target);
      const payload = {
        raw_video_filename: document.getElementById("rawVideoSelect").value || app.videos[0].name,
        autopilot: fd.get("autopilot") === "yes",
        video_goal: fd.get("video_goal"),
        audio_mode: fd.get("audio_mode"),
        captions_mode: fd.get("captions_mode"),
        pacing_mode: fd.get("pacing_mode"),
        branding_mode: fd.get("branding_mode"),
        motion_preset: fd.get("motion_preset") || "ae_svg",
        target_fps: parseInt(fd.get("target_fps") || "30", 10),
        show_waveform: document.getElementById("showWaveformChk").checked,
        enable_sprite_sheet: document.getElementById("enableSpriteSheetChk").checked,
        title_mode: fd.get("title_mode"),
        custom_title: (fd.get("custom_title") || "").toString().trim(),
        custom_cta: (fd.get("custom_cta") || "").toString().trim(),
        special_notes: (fd.get("special_notes") || "").toString().trim(),
      };
      const res = await fetch("/api/submit", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) { showError(data.error || "Submit failed."); return; }
      toast("Intake saved! Antigravity is starting now...");
      switchTab("logs");
      pollState();
    });

    document.getElementById("copyLogsBtn").addEventListener("click", () => {
      const txt = app.allLogs.map((l) => `[${l.ts}] [${l.source}] ${l.msg}`).join("\n");
      copyText(txt || "No logs yet.", "Console logs");
    });

    // ---- Zero-API Gemini 3D Sprite Sheet Studio handlers ----
    const spriteDz = document.getElementById("spriteDropzone");
    const spriteFi = document.getElementById("spriteFileInput");
    const spriteSensSlider = document.getElementById("spriteSensSlider");
    spriteSensSlider.addEventListener("input", () => {
      document.getElementById("spriteSensVal").textContent = spriteSensSlider.value;
    });
    document.getElementById("copySpritePromptBtn").addEventListener("click", () => {
      copyText(document.getElementById("spritePromptBox").value, "Gemini 3D Sprite Prompt");
    });
    spriteDz.addEventListener("click", () => spriteFi.click());
    spriteDz.addEventListener("dragover", (e) => { e.preventDefault(); spriteDz.classList.add("dragover"); });
    spriteDz.addEventListener("dragleave", () => spriteDz.classList.remove("dragover"));
    spriteDz.addEventListener("drop", (e) => {
      e.preventDefault(); spriteDz.classList.remove("dragover");
      if (e.dataTransfer.files && e.dataTransfer.files.length) uploadSpriteSheet(e.dataTransfer.files[0]);
    });
    spriteFi.addEventListener("change", () => {
      if (spriteFi.files && spriteFi.files.length) uploadSpriteSheet(spriteFi.files[0]);
      spriteFi.value = "";
    });

    async function uploadSpriteSheet(file) {
      showError("");
      toast("Slicing 3D Sprite Sheet & extracting transparency...");
      try {
        const res = await fetch("/api/sprites/upload", {
          method: "POST",
          headers: {
            "X-Filename": encodeURIComponent(file.name),
            "X-Sensitivity": spriteSensSlider.value,
          },
          body: file,
        });
        const data = await res.json();
        if (!res.ok) { showError(data.error || "Sprite slicing failed."); return; }
        toast(`Sliced ${data.icons.length} transparent 3D icons!`);
        app.spriteSig = "";
        pollState();
      } catch (e) {
        showError("Could not upload sprite sheet.");
      }
    }

    document.getElementById("resliceSpritesBtn").addEventListener("click", async () => {
      showError("");
      const res = await fetch("/api/sprites/reslice", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sensitivity: parseInt(spriteSensSlider.value, 10) }),
      });
      const data = await res.json();
      if (!res.ok) { showError(data.error || "Re-slice failed."); return; }
      toast("Re-sliced icons with sensitivity " + spriteSensSlider.value);
      app.spriteSig = "";
      pollState();
    });

    async function decideSprites(action) {
      showError("");
      const res = await fetch("/api/sprites/decide", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action }),
      });
      const data = await res.json();
      if (!res.ok) { showError(data.error || "Could not submit sprite decision."); return; }
      toast(action === "approve" ? "3D Icons Approved! Antigravity is rendering now..." : "Skipped custom sprites — using built-in vector icons...");
      app.spriteSig = "";
      pollState();
    }
    document.getElementById("approveSpritesBtn").addEventListener("click", () => decideSprites("approve"));
    document.getElementById("skipSpritesBtn").addEventListener("click", () => decideSprites("skip"));

    function renderSpriteStudio(req) {
      const card = document.getElementById("spriteStudioCard");
      if (!req || !req.req_id) { card.style.display = "none"; return; }
      card.style.display = "block";

      if (req.status === "waiting" && app.notifiedSpriteReqId !== req.req_id) {
        app.notifiedSpriteReqId = req.req_id;
        toast("Gemini 3D Sprite Prompt ready in Tab 2!");
        if (app.activeTab === "setup") switchTab("logs");
      }

      const sig = JSON.stringify([req.req_id, req.status, req.sensitivity, req.bg_mode, (req.icons || []).map((x) => x.filename + ":" + x.opaque_pct)]);
      if (sig === app.spriteSig) return;
      app.spriteSig = sig;

      document.getElementById("spritePromptBox").value = req.prompt_text || "";
      const pills = document.getElementById("spriteSlotPills");
      pills.innerHTML = "";
      (req.slots || []).forEach((s, i) => {
        const sp = document.createElement("span");
        sp.className = "slot-pill";
        sp.innerHTML = `<b>#${i + 1}</b> ${s.label || s.key}`;
        pills.appendChild(sp);
      });

      const dot = document.getElementById("spriteStatusDot");
      const txt = document.getElementById("spriteStatusTxt");
      if (req.status === "approved") { dot.className = "dot"; txt.textContent = "Approved — Rendering with 3D Icons"; }
      else if (req.status === "skipped") { dot.className = "dot amber"; txt.textContent = "Skipped — Using Built-In SVG"; }
      else if (req.status === "sliced") { dot.className = "dot"; txt.textContent = `${(req.icons || []).length} Icons Sliced — Ready to Approve`; }
      else { dot.className = "dot cyan"; txt.textContent = "Waiting for Gemini Sprite Sheet"; }

      const prevSec = document.getElementById("spritePreviewSection");
      const icons = req.icons || [];
      if (icons.length > 0) {
        prevSec.style.display = "block";
        document.getElementById("spriteBgMeta").textContent = `${req.bg_mode || "auto"} bg`;
        if (document.activeElement !== spriteSensSlider && req.sensitivity) {
          spriteSensSlider.value = req.sensitivity;
          document.getElementById("spriteSensVal").textContent = req.sensitivity;
        }
        const grid = document.getElementById("spritePreviewGrid");
        grid.innerHTML = "";
        const ts = Date.now();
        icons.forEach((ic) => {
          const tile = document.createElement("div");
          tile.className = "sprite-tile";
          tile.innerHTML = `<div class="sprite-checker"><img src="/media/sprites/${encodeURIComponent(ic.filename)}?t=${ts}" alt="${ic.label}" /></div><div class="sprite-tile-lbl">#${ic.index} ${ic.label}<small>${ic.key} &bull; ${ic.opaque_pct}% solid</small></div>`;
          grid.appendChild(tile);
        });
        document.getElementById("approveSpritesBtn").style.display = req.status === "approved" ? "none" : "inline-flex";
      } else {
        prevSec.style.display = "none";
      }
    }
    document.getElementById("copyVideoPathBtn").addEventListener("click", () => { if (app.outputMeta) copyText(app.outputMeta.video_path, "Video file path"); });
    document.getElementById("copyFolderPathBtn").addEventListener("click", () => { if (app.outputMeta) copyText(app.outputMeta.output_dir, "Output folder path"); });
    document.getElementById("openOutputSelectBtn").addEventListener("click", async () => {
      await fetch("/api/open-folder", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ target: "output_select" }) });
    });
    document.getElementById("openOutputDirBtn").addEventListener("click", async () => {
      await fetch("/api/open-folder", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ target: "output" }) });
    });
    document.getElementById("shutdownBtn").addEventListener("click", async () => {
      if (!confirm("Stop the local GlennBot Loom Studio server?")) return;
      await fetch("/api/shutdown", { method: "POST" });
      clearInterval(poller);
      toast("Studio server stopped. You can close this tab.");
      document.getElementById("phasePillText").textContent = "Server Stopped";
    });

    function renderLogs(entries) {
      if (!entries || !entries.length) return;
      const box = document.getElementById("logConsole");
      if (app.allLogs.length === 0) box.innerHTML = "";
      entries.forEach((l) => {
        app.allLogs.push(l);
        const div = document.createElement("div");
        div.className = "log-line " + (l.level || "info");
        div.innerHTML = `<span class="log-ts">${l.ts}</span><span class="log-src">[${l.source}]</span><span class="log-msg"></span>`;
        div.querySelector(".log-msg").textContent = l.msg;
        box.appendChild(div);
      });
      app.logCursor = app.allLogs.length;
      box.scrollTop = box.scrollHeight;
    }

    function renderStepper(stage, phase) {
      const idx = STAGE_ORDER.indexOf(stage);
      document.querySelectorAll("#stepper .step-item").forEach((el) => {
        const si = STAGE_ORDER.indexOf(el.getAttribute("data-stage"));
        el.classList.remove("active", "done");
        if (phase === "completed" || (idx >= 0 && si < idx)) el.classList.add("done");
        else if (si === idx) el.classList.add("active");
      });
    }

    function renderQaGallery(items) {
      const card = document.getElementById("qaGalleryCard");
      const grid = document.getElementById("qaGrid");
      const sig = items.map((x) => x.url).join("|");
      if (sig === app.qaSig) return;
      app.qaSig = sig;
      if (!items.length) { card.style.display = "none"; return; }
      card.style.display = "block";
      grid.innerHTML = "";
      items.forEach((it) => {
        const a = document.createElement("a");
        a.className = "qa-card"; a.href = it.url; a.target = "_blank";
        a.innerHTML = `<img src="${it.url}?t=${Date.now()}" alt="${it.name}" loading="lazy" /><span>${it.group}/${it.name}</span>`;
        grid.appendChild(a);
      });
    }

    function renderFinalVideo(out) {
      app.outputMeta = out;
      const pending = document.getElementById("videoPendingCard");
      const ready = document.getElementById("videoReadyCard");
      if (!out || !out.video_path) {
        pending.style.display = "block"; ready.style.display = "none"; return;
      }
      pending.style.display = "none"; ready.style.display = "block";
      document.getElementById("finalVideoTitle").textContent = out.video_name;
      document.getElementById("mDur").textContent = out.duration_str || "—";
      document.getElementById("mRes").textContent = out.resolution || "1920x1080 @ 30fps";
      document.getElementById("mSize").textContent = out.size_mb ? `${out.size_mb} MB` : "—";
      document.getElementById("mLufs").textContent = out.loudness || "-14.0 LUFS";
      document.getElementById("finalVideoPathCode").textContent = out.video_path;
      document.getElementById("downloadSrtBtn").style.display = out.srt_path ? "inline-flex" : "none";

      const key = `${out.video_path}|${out.published_at || ""}|${out.size_mb || 0}|${out.mtime || 0}`;
      if (app.loadedVideoKey !== key) {
        app.loadedVideoKey = key;
        const ts = Date.now();
        playerStatus.textContent = "Loading playable 1080p stream...";
        if (out.thumbnail_path) vidEl.poster = "/media/thumbnail?t=" + ts;
        vidEl.innerHTML = "";
        const srcEl = document.createElement("source");
        srcEl.src = "/media/video?t=" + ts;
        srcEl.type = "video/mp4";
        vidEl.appendChild(srcEl);
        vidEl.load();
      }
    }

    async function pollState() {
      try {
        const res = await fetch("/api/state?since=" + app.logCursor);
        const data = await res.json();
        app.pollFailures = 0;

        app.projectDir = data.project_dir || "";
        app.scaffolded = Boolean(data.is_scaffolded);
        app.videos = data.videos || [];

        const dirInp = document.getElementById("targetDirInput");
        if (app.projectDir && document.activeElement !== dirInp && !dirInp.value) {
          dirInp.value = app.projectDir;
        }
        document.getElementById("projectSubtitle").textContent = app.projectDir
          ? `Workspace: ${app.projectDir}`
          : "Select or initialize a separate local video folder to begin";

        document.getElementById("folderDot").className = app.scaffolded ? "dot" : "dot amber";
        document.getElementById("folderStatusBadge").textContent = app.scaffolded ? "6 Folders + Assets Ready" : "Not Initialized";
        document.getElementById("folderStrip").classList.toggle("ready", app.scaffolded);
        document.getElementById("folderStripText").innerHTML = app.scaffolded
          ? `<strong>&#10003; Workspace ready:</strong> <code>${data.raw_dir}</code> &bull; Brand assets: ${data.brand_assets.profile_picture && data.brand_assets.cover_photo ? "Profile &amp; Cover OK" : "Check 02_brand_assets/"}`
          : "Enter or browse a separate local folder, then click <strong>Initialize 6 Folders</strong>.";
        document.getElementById("openRawBtn").disabled = !app.scaffolded;

        const vs = document.getElementById("videoStatus");
        const vt = document.getElementById("videoStatusText");
        const sw = document.getElementById("videoSelectWrap");
        const sel = document.getElementById("rawVideoSelect");
        const prevSel = sel.value;
        if (app.videos.length > 0) {
          vs.classList.add("ready");
          vt.innerHTML = `<strong>&#10003; Raw video detected (${app.videos.length})</strong> — ready for editing`;
          sw.style.display = "block";
          sel.innerHTML = "";
          app.videos.forEach((v) => {
            const o = document.createElement("option");
            o.value = v.name; o.textContent = `${v.name} (${v.size_mb} MB)`;
            sel.appendChild(o);
          });
          if (prevSel && app.videos.some((v) => v.name === prevSel)) sel.value = prevSel;
        } else {
          vs.classList.remove("ready");
          vt.innerHTML = app.scaffolded
            ? "Waiting for a raw video inside <code>01_raw_video/</code>..."
            : "Initialize a project folder first, then place your raw recording in <code>01_raw_video/</code>.";
          sw.style.display = "none"; sel.innerHTML = "";
        }

        const st = data.studio_state || {};
        const phase = st.phase || "intake";
        const pct = st.progress || 0;
        document.getElementById("pctLabel").textContent = `${pct}%`;
        document.getElementById("bigProgFill").style.width = `${pct}%`;
        document.getElementById("liveStatusText").textContent = st.status_text || "Waiting...";
        renderStepper(st.stage || "intake", phase);
        renderSpriteStudio(st.sprite_request || null);
        renderLogs(data.logs || []);
        renderQaGallery(data.qa_previews || []);
        renderFinalVideo(st.output || data.fallback_output || null);

        const pDot = document.getElementById("phaseDot");
        const pTxt = document.getElementById("phasePillText");
        if (phase === "completed") {
          pDot.className = "dot"; pTxt.textContent = "Phase: Ready & Playable";
          document.getElementById("tabBtnSetup").classList.add("done");
          document.getElementById("tabBtnLogs").classList.add("done");
          document.getElementById("tabBtnVideo").classList.add("done");
          if (app.lastPhase !== "completed") {
            toast("Final video ready! Switched to playable preview.");
            switchTab("video");
          }
        } else if (phase === "running") {
          pDot.className = "dot cyan"; pTxt.textContent = `Running (${pct}%)`;
          document.getElementById("tabBtnSetup").classList.add("done");
        } else if (phase === "error") {
          pDot.className = "dot amber"; pTxt.textContent = "Error — Check Logs";
        } else {
          pDot.className = "dot cyan"; pTxt.textContent = "Phase: Setup & Intake";
        }
        app.lastPhase = phase;
        updateSubmitState();
      } catch (e) {
        app.pollFailures += 1;
        if (app.pollFailures >= 4) {
          document.getElementById("phaseDot").className = "dot amber";
          document.getElementById("phasePillText").textContent = "Server Disconnected";
          showError("Local Studio server is not running. Re-launch studio_app.py to stream video playback or start a new edit.");
        }
      }
    }

    document.getElementById("rawVideoSelect").addEventListener("change", updateSubmitState);
    syncOptionStyles();
    pollState();
    const poller = setInterval(pollState, 1000);
  </script>
</body>
</html>
"""


def run_studio_server(
    initial_project_dir: Optional[Path],
    port: int = 0,
    open_browser: bool = True,
    session_file: Path = DEFAULT_SESSION_FILE,
) -> int:
    state: Dict[str, Any] = {
        "project_dir": initial_project_dir.resolve() if initial_project_dir else None,
        "intake_submitted": False,
        "intake_config_path": None,
        "run_id": 1,
        "submission_id": 0,
        "url": "",
        "pid": os.getpid(),
    }
    video_cache: Dict[str, Any] = {}

    if state["project_dir"] is not None and is_inside_template_repo(state["project_dir"]):
        state["project_dir"] = None

    def write_session() -> None:
        _atomic_write_json(session_file, {
            "url": state["url"],
            "pid": state["pid"],
            "run_id": state["run_id"],
            "submission_id": state["submission_id"],
            "project_dir": str(state["project_dir"]) if state["project_dir"] else None,
            "intake_submitted": state["intake_submitted"],
            "intake_config_path": state["intake_config_path"],
            "updated_at": datetime.now(timezone.utc).isoformat(),
        })

    def find_brand_asset(candidates: Tuple[str, ...]) -> Optional[Path]:
        pdir: Optional[Path] = state["project_dir"]
        search_dirs = []
        if pdir is not None:
            search_dirs.append(pdir / "02_brand_assets")
        search_dirs.append(TEMPLATE_ROOT / "02_brand_assets")
        for d in search_dirs:
            for name in candidates:
                f = d / name
                if f.exists():
                    return f
        return None

    def current_logger() -> Optional[StudioLogger]:
        pdir: Optional[Path] = state["project_dir"]
        return StudioLogger(pdir, source="Studio") if pdir is not None else None

    def current_output_meta() -> Optional[Dict[str, Any]]:
        lg = current_logger()
        if lg is not None:
            st = lg.read_state()
            if st.get("output"):
                out = dict(st["output"])
                vp = Path(out["video_path"]) if out.get("video_path") else None
                if vp and vp.is_file():
                    out["mtime"] = int(vp.stat().st_mtime)
                return out
        return detect_final_output_fallback(state["project_dir"])

    class StudioHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args) -> None:
            return

        def _send_json(self, obj: Dict[str, Any], status: int = HTTPStatus.OK) -> None:
            body = json.dumps(obj).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)

        def _stream_file_with_range(
            self,
            file_path: Path,
            content_type: str,
            *,
            head_only: bool = False,
            download_name: Optional[str] = None,
            cap_open_range: bool = False,
        ) -> None:
            if not file_path.is_file():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            file_size = file_path.stat().st_size
            range_hdr = self.headers.get("Range")
            start, end = 0, file_size - 1
            status = HTTPStatus.OK

            if range_hdr:
                m = re.match(r"bytes=(\d*)-(\d*)", range_hdr.strip())
                if m:
                    s_str, e_str = m.group(1), m.group(2)
                    if s_str:
                        start = int(s_str)
                        if e_str:
                            end = min(int(e_str), file_size - 1)
                        elif cap_open_range:
                            end = min(start + MAX_OPEN_RANGE_CHUNK - 1, file_size - 1)
                        else:
                            end = file_size - 1
                    elif e_str:
                        suffix = int(e_str)
                        start = max(0, file_size - suffix)
                        end = file_size - 1
                    if start > end or start >= file_size:
                        self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                        self.send_header("Content-Range", f"bytes */{file_size}")
                        self.send_header("Content-Length", "0")
                        self.send_header("Connection", "close")
                        self.end_headers()
                        return
                    status = HTTPStatus.PARTIAL_CONTENT

            length = max(0, end - start + 1) if file_size > 0 else 0
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            if status == HTTPStatus.PARTIAL_CONTENT:
                self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
            if download_name:
                self.send_header("Content-Disposition", f'attachment; filename="{download_name}"')
            self.end_headers()
            if head_only or length == 0:
                return

            try:
                with open(file_path, "rb") as f:
                    f.seek(start)
                    remaining = length
                    while remaining > 0:
                        chunk = f.read(min(262144, remaining))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def _handle_media_or_page(self, head_only: bool = False) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            if path in ("/", "/index.html"):
                body = HTML_PAGE.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.end_headers()
                if not head_only:
                    self.wfile.write(body)
                return

            if path == "/assets/profile_picture":
                asset = find_brand_asset(("profile_picture.jfif", "Profile Picture.jfif", "profile_picture.png"))
                if asset is None:
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                ctype = "image/png" if asset.suffix.lower() == ".png" else "image/jpeg"
                self._stream_file_with_range(asset, ctype, head_only=head_only)
                return

            if path == "/media/video":
                out = current_output_meta()
                if not out or not out.get("video_path"):
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                playable = ensure_browser_playable_mp4(Path(out["video_path"]), state["project_dir"], video_cache)
                self._stream_file_with_range(playable, "video/mp4", head_only=head_only, cap_open_range=True)
                return

            if path == "/media/thumbnail":
                out = current_output_meta()
                if not out or not out.get("thumbnail_path"):
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                self._stream_file_with_range(Path(out["thumbnail_path"]), "image/png", head_only=head_only)
                return

            if path == "/media/srt":
                out = current_output_meta()
                if not out or not out.get("srt_path"):
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                srt_p = Path(out["srt_path"])
                self._stream_file_with_range(srt_p, "text/plain; charset=utf-8", head_only=head_only, download_name=srt_p.name)
                return

            if path.startswith("/media/sprites/"):
                pdir: Optional[Path] = state["project_dir"]
                if pdir is None:
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                fname = Path(unquote(path[len("/media/sprites/") :])).name
                sp_root = (pdir / "02_brand_assets" / "ai_sprites").resolve()
                img_p = (sp_root / fname).resolve()
                if sp_root not in img_p.parents or not img_p.is_file():
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                ctype = mimetypes.guess_type(img_p.name)[0] or "image/png"
                self._stream_file_with_range(img_p, ctype, head_only=head_only)
                return

            if path.startswith("/media/qa/"):
                pdir: Optional[Path] = state["project_dir"]
                if pdir is None:
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                parts = path[len("/media/qa/") :].split("/", 1)
                if len(parts) != 2 or parts[0] not in ("qa_previews", "qa_final"):
                    self.send_error(HTTPStatus.FORBIDDEN)
                    return
                fname = Path(unquote(parts[1])).name
                img_p = (pdir / "05_working_files" / parts[0] / fname).resolve()
                allowed_root = (pdir / "05_working_files" / parts[0]).resolve()
                if allowed_root not in img_p.parents or not img_p.is_file():
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                ctype = mimetypes.guess_type(img_p.name)[0] or "image/png"
                self._stream_file_with_range(img_p, ctype, head_only=head_only)
                return

            if path == "/api/state" and not head_only:
                qs = parse_qs(parsed.query)
                try:
                    since = max(0, int(qs.get("since", ["0"])[0]))
                except ValueError:
                    since = 0

                pdir: Optional[Path] = state["project_dir"]
                raw_dir = (pdir / "01_raw_video") if pdir else None
                lg = current_logger()
                st_obj = lg.read_state() if lg else {"phase": "intake", "stage": "intake", "progress": 0, "status_text": "Waiting for target folder..."}
                logs = lg.read_events(since=since) if lg else []
                fallback_out = detect_final_output_fallback(pdir) if not st_obj.get("output") else None
                if st_obj.get("output") and st_obj["output"].get("video_path"):
                    vp = Path(st_obj["output"]["video_path"])
                    if vp.is_file():
                        st_obj["output"]["mtime"] = int(vp.stat().st_mtime)

                self._send_json({
                    "run_id": state["run_id"],
                    "submission_id": state["submission_id"],
                    "project_dir": str(pdir) if pdir else "",
                    "is_scaffolded": is_project_scaffolded(pdir),
                    "raw_dir": str(raw_dir) if raw_dir else "",
                    "videos": list_raw_videos(raw_dir) if raw_dir else [],
                    "brand_assets": {
                        "profile_picture": find_brand_asset(("profile_picture.jfif", "Profile Picture.jfif", "profile_picture.png")) is not None,
                        "cover_photo": find_brand_asset(("cover_photo.jfif", "Cover Photo.jfif", "cover_photo.png")) is not None,
                    },
                    "studio_state": st_obj,
                    "fallback_output": fallback_out,
                    "logs": logs,
                    "qa_previews": discover_qa_images(pdir),
                })
                return

            self.send_error(HTTPStatus.NOT_FOUND)

        def do_HEAD(self) -> None:
            self._handle_media_or_page(head_only=True)

        def do_GET(self) -> None:
            self._handle_media_or_page(head_only=False)

        def do_POST(self) -> None:
            path = urlparse(self.path).path

            def read_json() -> Dict[str, Any]:
                clen = int(self.headers.get("Content-Length", "0"))
                return json.loads(self.rfile.read(clen).decode("utf-8")) if clen > 0 else {}

            if path == "/api/new-video":
                state["project_dir"] = None
                state["intake_submitted"] = False
                state["intake_config_path"] = None
                state["run_id"] += 1
                video_cache.clear()
                write_session()
                self._send_json({"ok": True, "run_id": state["run_id"], "submission_id": state["submission_id"]})
                return

            if path == "/api/browse-folder":
                body = read_json()
                chosen = browse_directory_dialog(body.get("initial_dir") or None)
                self._send_json({"path": chosen or ""})
                return

            if path == "/api/set-project":
                try:
                    body = read_json()
                    raw_path = str(body.get("project_dir", "")).strip()
                    if not raw_path:
                        self._send_json({"error": "Project folder path cannot be empty."}, HTTPStatus.BAD_REQUEST)
                        return
                    target = Path(raw_path).expanduser().resolve()
                    if is_inside_template_repo(target):
                        self._send_json(
                            {"error": "Target folder cannot be inside the GitHub template repository. Pick a separate local folder."},
                            HTTPStatus.BAD_REQUEST,
                        )
                        return
                    if body.get("scaffold", True):
                        scaffold_workspace(target, TEMPLATE_ROOT, overwrite_scripts=False)
                    state["project_dir"] = target
                    state["intake_submitted"] = False
                    state["intake_config_path"] = None
                    video_cache.clear()
                    lg = StudioLogger(target, source="Studio")
                    lg.update_state(phase="intake", stage="intake", progress=5, status_text=f"Workspace initialized at {target.name}")
                    lg.log(f"Scaffolded fixed 6-folder workspace -> {target}", level="success")
                    write_session()
                    self._send_json({"ok": True, "project_dir": str(target)})
                except Exception as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
                return

            if path == "/api/open-folder":
                body = read_json()
                pdir: Optional[Path] = state["project_dir"]
                if pdir is None:
                    self._send_json({"error": "No active project folder."}, HTTPStatus.BAD_REQUEST)
                    return
                tgt = body.get("target", "raw")
                if tgt == "play_video":
                    out = current_output_meta()
                    if out and out.get("video_path") and Path(out["video_path"]).is_file():
                        ok = open_in_file_manager(Path(out["video_path"]), select_file=False)
                        self._send_json({"opened": ok, "path": out["video_path"]})
                        return
                    self._send_json({"error": "No rendered video available yet."}, HTTPStatus.NOT_FOUND)
                    return
                if tgt == "output_select":
                    out = current_output_meta()
                    if out and out.get("video_path") and Path(out["video_path"]).is_file():
                        ok = open_in_file_manager(Path(out["video_path"]), select_file=True)
                        self._send_json({"opened": ok, "path": out["video_path"]})
                        return
                    tgt = "output"
                folder = (pdir / "06_final_output") if tgt == "output" else (pdir / "01_raw_video")
                ok = open_in_file_manager(folder, select_file=False)
                self._send_json({"opened": ok, "path": str(folder)})
                return

            if path == "/api/upload":
                pdir: Optional[Path] = state["project_dir"]
                if pdir is None or not is_project_scaffolded(pdir):
                    self._send_json({"error": "Initialize target project folder first."}, HTTPStatus.BAD_REQUEST)
                    return
                fname = sanitize_filename(self.headers.get("X-Filename", "raw_loom.mp4"))
                if Path(fname).suffix.lower() not in VIDEO_EXTS:
                    self._send_json({"error": f"Unsupported video format: {fname}"}, HTTPStatus.BAD_REQUEST)
                    return
                clen = int(self.headers.get("Content-Length", "0"))
                if clen <= 0:
                    self._send_json({"error": "Empty upload body."}, HTTPStatus.BAD_REQUEST)
                    return
                dst = pdir / "01_raw_video" / fname
                remaining = clen
                with open(dst, "wb") as out_f:
                    while remaining > 0:
                        chunk = self.rfile.read(min(1024 * 1024, remaining))
                        if not chunk:
                            break
                        out_f.write(chunk)
                        remaining -= len(chunk)
                mb = round(dst.stat().st_size / (1024 * 1024), 2)
                StudioLogger(pdir, source="Studio").log(f"Uploaded raw video into 01_raw_video/: {dst.name} ({mb} MB)", level="success")
                self._send_json({"uploaded": dst.name, "size_mb": mb})
                return

            if path == "/api/submit":
                pdir: Optional[Path] = state["project_dir"]
                if pdir is None or not is_project_scaffolded(pdir):
                    self._send_json({"error": "Initialize your separate target folder first."}, HTTPStatus.BAD_REQUEST)
                    return
                raw_dir = pdir / "01_raw_video"
                videos = list_raw_videos(raw_dir)
                if not videos:
                    self._send_json({"error": "No raw video found inside 01_raw_video/. Drop your recording first."}, HTTPStatus.BAD_REQUEST)
                    return

                payload = read_json()
                chosen = str(payload.get("raw_video_filename") or videos[0]["name"])
                if not (raw_dir / chosen).exists():
                    chosen = videos[0]["name"]

                state["submission_id"] += 1
                saved = {
                    "submitted_at_utc": datetime.now(timezone.utc).isoformat(),
                    "submission_id": state["submission_id"],
                    "project_dir": str(pdir),
                    "project_name": pdir.name,
                    "raw_video_filename": chosen,
                    "autopilot": bool(payload.get("autopilot", True)),
                    "video_goal": payload.get("video_goal", "client_demo"),
                    "audio_mode": payload.get("audio_mode", "auto_detect"),
                    "captions_mode": payload.get("captions_mode", "full_captions_and_callouts"),
                    "pacing_mode": payload.get("pacing_mode", "smart_trim"),
                    "branding_mode": payload.get("branding_mode", "full_branding"),
                    "motion_preset": payload.get("motion_preset", "ae_svg"),
                    "target_fps": int(payload.get("target_fps", 30)),
                    "show_waveform": bool(payload.get("show_waveform", True)),
                    "enable_sprite_sheet": bool(payload.get("enable_sprite_sheet", True)),
                    "title_mode": payload.get("title_mode", "auto"),
                    "custom_title": str(payload.get("custom_title", "")).strip(),
                    "custom_cta": str(payload.get("custom_cta", "")).strip(),
                    "special_notes": str(payload.get("special_notes", "")).strip(),
                }
                config_out = pdir / "04_captions_and_plan" / "intake_config.json"
                _atomic_write_json(config_out, saved)

                lg = StudioLogger(pdir, source="Studio")
                lg.update_state(
                    phase="running",
                    stage="analyze",
                    progress=12,
                    status_text=f"Intake #{state['submission_id']} submitted ({chosen}) — waking Antigravity...",
                )
                lg.log(
                    f"Intake #{state['submission_id']} submitted: video={chosen} | autopilot={saved['autopilot']} | goal={saved['video_goal']} | motion={saved['motion_preset']} @ {saved['target_fps']}fps",
                    level="success",
                )

                state["intake_submitted"] = True
                state["intake_config_path"] = str(config_out)
                write_session()
                self._send_json({"ok": True, "submission_id": state["submission_id"], "config_path": str(config_out), "saved": saved})
                return

            if path == "/api/sprites/upload":
                pdir: Optional[Path] = state["project_dir"]
                if pdir is None:
                    self._send_json({"error": "No active project folder selected."}, HTTPStatus.BAD_REQUEST)
                    return
                fname = sanitize_filename(self.headers.get("X-Filename", "gemini_sprites.png"))
                ext = Path(fname).suffix.lower()
                if ext not in IMAGE_EXTS:
                    self._send_json({"error": f"Unsupported image format: {fname}. Use PNG, JPG, or WEBP."}, HTTPStatus.BAD_REQUEST)
                    return
                clen = int(self.headers.get("Content-Length", "0"))
                if clen <= 0:
                    self._send_json({"error": "Empty sprite image upload."}, HTTPStatus.BAD_REQUEST)
                    return
                try:
                    sens = max(0, min(100, int(self.headers.get("X-Sensitivity", "50"))))
                except ValueError:
                    sens = 50

                sp_dir = pdir / "02_brand_assets" / "ai_sprites"
                sp_dir.mkdir(parents=True, exist_ok=True)
                raw_sheet = sp_dir / f"raw_sprite_sheet{ext}"
                remaining = clen
                with open(raw_sheet, "wb") as out_f:
                    while remaining > 0:
                        chunk = self.rfile.read(min(1024 * 1024, remaining))
                        if not chunk:
                            break
                        out_f.write(chunk)
                        remaining -= len(chunk)

                try:
                    from sprite_slicer import DEFAULT_SLOTS_GENERIC, slice_sprite_sheet

                    lg = StudioLogger(pdir, source="Sprites")
                    st = lg.read_state()
                    req = dict(st.get("sprite_request") or {})
                    slots = req.get("slots") or DEFAULT_SLOTS_GENERIC
                    cols = int(req.get("cols", 3))
                    rows = int(req.get("rows", 2))
                    manifest = slice_sprite_sheet(raw_sheet, sp_dir, slots=slots, cols=cols, rows=rows, sensitivity=sens)
                    req.update({
                        "req_id": int(req.get("req_id", 1)),
                        "status": "sliced",
                        "cols": cols,
                        "rows": rows,
                        "slots": slots,
                        "sensitivity": sens,
                        "bg_mode": manifest["bg_mode"],
                        "source_sheet": str(raw_sheet),
                        "icons": manifest["icons"],
                    })
                    lg.update_state(sprite_request=req, status_text=f"Sliced {len(manifest['icons'])} transparent 3D icons — preview & click Approve in Tab 2!")
                    lg.log(f"Auto-sliced Gemini Sprite Sheet ({manifest['bg_mode']} bg, sens={sens}) -> {len(manifest['icons'])} transparent 3D PNGs.", level="success")
                    self._send_json({"ok": True, "manifest": manifest, "icons": manifest["icons"]})
                except Exception as exc:
                    self._send_json({"error": f"Sprite slicing failed: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            if path == "/api/sprites/reslice":
                pdir = state["project_dir"]
                if pdir is None:
                    self._send_json({"error": "No active project folder."}, HTTPStatus.BAD_REQUEST)
                    return
                body = read_json()
                sens = max(0, min(100, int(body.get("sensitivity", 50))))
                lg = StudioLogger(pdir, source="Sprites")
                st = lg.read_state()
                req = dict(st.get("sprite_request") or {})
                src_sheet = Path(req.get("source_sheet", ""))
                if not src_sheet.is_file():
                    self._send_json({"error": "Upload a sprite sheet image first."}, HTTPStatus.BAD_REQUEST)
                    return
                try:
                    from sprite_slicer import slice_sprite_sheet

                    sp_dir = pdir / "02_brand_assets" / "ai_sprites"
                    manifest = slice_sprite_sheet(
                        src_sheet, sp_dir,
                        slots=req.get("slots"),
                        cols=int(req.get("cols", 3)),
                        rows=int(req.get("rows", 2)),
                        sensitivity=sens,
                    )
                    req.update({"status": "sliced", "sensitivity": sens, "bg_mode": manifest["bg_mode"], "icons": manifest["icons"]})
                    lg.update_state(sprite_request=req)
                    lg.log(f"Re-sliced 3D Sprite Sheet with sensitivity={sens} ({manifest['bg_mode']} bg).", level="info")
                    self._send_json({"ok": True, "icons": manifest["icons"]})
                except Exception as exc:
                    self._send_json({"error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)
                return

            if path == "/api/sprites/decide":
                pdir = state["project_dir"]
                if pdir is None:
                    self._send_json({"error": "No active project folder."}, HTTPStatus.BAD_REQUEST)
                    return
                body = read_json()
                action = str(body.get("action", "")).strip().lower()
                if action not in ("approve", "skip"):
                    self._send_json({"error": "Action must be 'approve' or 'skip'."}, HTTPStatus.BAD_REQUEST)
                    return
                lg = StudioLogger(pdir, source="Sprites")
                st = lg.read_state()
                req = dict(st.get("sprite_request") or {})
                if action == "approve" and not req.get("icons"):
                    self._send_json({"error": "Upload a Gemini sprite sheet before approving."}, HTTPStatus.BAD_REQUEST)
                    return
                new_status = "approved" if action == "approve" else "skipped"
                req["status"] = new_status
                req["decided_at"] = datetime.now(timezone.utc).isoformat()
                if action == "skip":
                    # Remove any leftover manifest so build script cleanly falls back to built-in SVG icons
                    m_file = pdir / "02_brand_assets" / "ai_sprites" / "sprites_manifest.json"
                    if m_file.exists():
                        m_file.unlink(missing_ok=True)
                msg = (
                    f"Approved {len(req.get('icons', []))} custom 3D Gemini icons — resuming render!"
                    if action == "approve"
                    else "Skipped custom sprite sheet — continuing with built-in After Effects SVG icons."
                )
                lg.update_state(sprite_request=req, status_text=msg)
                lg.log(msg, level="success" if action == "approve" else "info")
                self._send_json({"ok": True, "status": new_status})
                return

            if path == "/api/shutdown":
                self._send_json({"stopped": True})
                threading.Timer(0.25, self.server.shutdown).start()
                return

            self.send_error(HTTPStatus.NOT_FOUND)

    server = ThreadingHTTPServer(("127.0.0.1", port), StudioHandler)
    actual_port = server.server_address[1]
    state["url"] = f"http://127.0.0.1:{actual_port}/"
    write_session()

    print(f"STUDIO_URL: {state['url']}", flush=True)
    print(f"STUDIO_SESSION: {session_file}", flush=True)
    if state["project_dir"]:
        print(f"INITIAL_PROJECT_DIR: {state['project_dir']}", flush=True)
    print("GlennBot Loom Studio server running (stays open across Intake -> Live Logs -> Playable Video -> Edit New Video)...", flush=True)

    if open_browser:
        threading.Timer(0.25, lambda: webbrowser.open(state["url"])).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    print("STUDIO_STOPPED", flush=True)
    return 0


def wait_for_intake(session_file: Path, after_submission: int = 0, timeout_sec: int = 1800) -> int:
    """Wait passively until studio_app.py records a fresh intake (submission_id > after_submission)."""
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        if session_file.exists():
            try:
                data = json.loads(session_file.read_text(encoding="utf-8"))
                sub_id = int(data.get("submission_id", 0))
                if data.get("intake_submitted") and sub_id > after_submission and data.get("intake_config_path"):
                    cfg_p = Path(data["intake_config_path"])
                    if cfg_p.exists():
                        print(f"STUDIO_URL: {data.get('url', '')}", flush=True)
                        print(f"SUBMISSION_ID: {sub_id}", flush=True)
                        print(f"PROJECT_DIR: {data['project_dir']}", flush=True)
                        print(f"INTAKE_CONFIG: {cfg_p}", flush=True)
                        print(cfg_p.read_text(encoding="utf-8"), flush=True)
                        return 0
            except Exception:
                pass
        time.sleep(0.5)
    print("WAIT_INTAKE_TIMEOUT", file=sys.stderr)
    return 1


def wait_for_sprites(project_dir: Path, req_id: int = 1, timeout_sec: int = 1800) -> int:
    """Wait passively until the user Approves sliced 3D Gemini sprites or clicks Skip in Tab 2."""
    state_p = project_dir.resolve() / "05_working_files" / "studio_state.json"
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        if state_p.exists():
            try:
                st = json.loads(state_p.read_text(encoding="utf-8"))
                req = st.get("sprite_request") or {}
                if int(req.get("req_id", 0)) >= req_id and req.get("status") in ("approved", "skipped"):
                    print(f"SPRITE_DECISION: {req['status']}", flush=True)
                    print(f"SPRITE_REQ_ID: {req['req_id']}", flush=True)
                    manifest_p = project_dir.resolve() / "02_brand_assets" / "ai_sprites" / "sprites_manifest.json"
                    if req["status"] == "approved" and manifest_p.is_file():
                        print(f"SPRITES_MANIFEST: {manifest_p}", flush=True)
                        print(manifest_p.read_text(encoding="utf-8"), flush=True)
                    return 0
            except Exception:
                pass
        time.sleep(0.5)
    print("WAIT_SPRITES_TIMEOUT", file=sys.stderr)
    return 1


def launch_detached_server(
    project_dir: Optional[Path],
    port: int,
    open_browser: bool,
    session_file: Path,
) -> int:
    """Spawn studio_app.py as a cross-platform OS-detached daemon (ideal for Claude Code / CLI agents)."""
    sf = session_file.resolve()
    sf.parent.mkdir(parents=True, exist_ok=True)
    if sf.exists():
        sf.unlink(missing_ok=True)
    cmd = [sys.executable, "-u", str(Path(__file__).resolve()), "--port", str(port), "--session-file", str(sf)]
    if project_dir is not None:
        cmd += ["--project-dir", str(project_dir)]
    if not open_browser:
        cmd.append("--no-open")
    popen_kw: Dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if os.name == "nt":
        popen_kw["creationflags"] = (
            getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
            | getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        )
    else:
        popen_kw["start_new_session"] = True
    proc = subprocess.Popen(cmd, **popen_kw)
    deadline = time.time() + 10.0
    while time.time() < deadline:
        if sf.exists():
            try:
                d = json.loads(sf.read_text(encoding="utf-8"))
                if d.get("url"):
                    print(f"STUDIO_URL: {d['url']}", flush=True)
                    print(f"STUDIO_SESSION: {sf}", flush=True)
                    print(f"STUDIO_PID: {proc.pid}", flush=True)
                    return 0
            except Exception:
                pass
        if proc.poll() is not None:
            break
        time.sleep(0.15)
    print("ERROR: Detached Studio server failed to start within 10s.", file=sys.stderr)
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="GlennBot Loom Studio — All-in-One Local HTML UI.")
    parser.add_argument("--project-dir", default=None, help="Optional initial separate local project folder.")
    parser.add_argument("--port", type=int, default=0, help="HTTP port (0 = auto-pick free port).")
    parser.add_argument("--no-open", action="store_true", help="Do not auto-open the system browser.")
    parser.add_argument("--detach", action="store_true", help="Launch server detached in the background, print STUDIO_URL & PID, and exit 0.")
    parser.add_argument("--session-file", default=str(DEFAULT_SESSION_FILE), help="Path to Studio session JSON.")
    parser.add_argument("--wait-intake", action="store_true", help="Wait until the user submits a new intake form, then exit 0.")
    parser.add_argument("--after-submission", type=int, default=0, help="Only wake up for submission_id strictly greater than this value (for Edit New Video loop).")
    parser.add_argument("--wait-sprites", action="store_true", help="Wait until user Approves or Skips Gemini 3D Sprite Sheet in Tab 2.")
    parser.add_argument("--req-id", type=int, default=1, help="Sprite request ID to wait on for --wait-sprites.")
    parser.add_argument("--timeout", type=int, default=1800, help="Timeout in seconds for --wait-intake / --wait-sprites.")
    args = parser.parse_args()

    sf = Path(args.session_file)
    if args.wait_intake:
        return wait_for_intake(sf, after_submission=args.after_submission, timeout_sec=args.timeout)
    if args.wait_sprites:
        if not args.project_dir:
            raise SystemExit("--wait-sprites requires --project-dir")
        return wait_for_sprites(Path(args.project_dir), req_id=args.req_id, timeout_sec=args.timeout)

    pdir = Path(args.project_dir) if args.project_dir else None
    if args.detach:
        return launch_detached_server(pdir, port=args.port, open_browser=not args.no_open, session_file=sf)
    return run_studio_server(pdir, port=args.port, open_browser=not args.no_open, session_file=sf)


if __name__ == "__main__":
    raise SystemExit(main())
