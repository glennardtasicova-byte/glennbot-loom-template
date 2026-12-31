#!/usr/bin/env python3
"""
GlennBot Automations — Interactive Local HTML Intake Form (Zero Dependencies)
=============================================================================
Replaces text-based "Grill Me" prompts with a sleek local dark-navy / neon-cyan
browser UI served via Python's built-in http.server.

Features:
- Live detection of raw video file(s) inside <project_dir>/01_raw_video/
- 1-click "Open 01_raw_video Folder" button (OS file manager) + optional drag-and-drop
  streaming upload directly into 01_raw_video/ (handles large .mp4 files safely)
- 1-click "Bahala Ka Na (Full Autopilot)" switch that selects all (Recommended) defaults
- Structured visual radio cards for Goal, Audio/VO, Captions, Pacing, Branding & Notes
- Blocks submission until at least one raw video is present in 01_raw_video/
- Saves structured JSON to <project_dir>/04_captions_and_plan/intake_config.json,
  shuts down cleanly, and exits 0 so Antigravity immediately starts editing.

Usage:
  python 03_scripts/intake_form.py --project-dir "/path/to/My_Loom_Demo"
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import quote, unquote, urlparse

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}


def to_file_uri(path: Path) -> str:
    posix = path.resolve().as_posix()
    if not posix.startswith("/"):
        posix = "/" + posix
    return "file://" + quote(posix, safe="/:")


def list_raw_videos(raw_dir: Path) -> List[Dict]:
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


def open_folder_in_os(folder: Path) -> bool:
    folder.mkdir(parents=True, exist_ok=True)
    system = platform.system()
    try:
        if system == "Windows":
            os.startfile(str(folder))  # type: ignore[attr-defined]
        elif system == "Darwin":
            subprocess.Popen(["open", str(folder)])
        else:
            subprocess.Popen(["xdg-open", str(folder)])
        return True
    except Exception:
        return False


def sanitize_filename(name: str) -> str:
    base = Path(unquote(name)).name
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", base).strip()
    if not cleaned:
        cleaned = f"raw_loom_{int(time.time())}.mp4"
    return cleaned


HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>GlennBot Automations — Loom Video Brand Editor Intake</title>
  <style>
    :root {
      --bg: #050B14;
      --panel: #0B1324;
      --panel-hover: #101B33;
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
        radial-gradient(900px 520px at 50% -80px, rgba(0, 240, 255, 0.14), transparent 70%),
        linear-gradient(rgba(0, 240, 255, 0.03) 1px, transparent 1px),
        linear-gradient(90deg, rgba(0, 240, 255, 0.03) 1px, transparent 1px),
        var(--bg);
      background-size: 100% 100%, 48px 48px, 48px 48px, 100% 100%;
      color: var(--text);
      min-height: 100vh;
      padding: 28px 18px 110px;
    }
    .wrap { max-width: 920px; margin: 0 auto; }

    /* Header */
    .header {
      display: flex; align-items: center; justify-content: space-between; gap: 18px;
      padding: 20px 24px; border-radius: 18px;
      background: rgba(11, 19, 36, 0.92);
      border: 1px solid var(--border);
      box-shadow: 0 18px 48px rgba(0, 0, 0, 0.45), 0 0 28px rgba(0, 240, 255, 0.08);
      margin-bottom: 20px;
      flex-wrap: wrap;
    }
    .brand { display: flex; align-items: center; gap: 16px; }
    .avatar {
      width: 64px; height: 64px; border-radius: 50%; object-fit: cover;
      border: 2px solid var(--cyan);
      box-shadow: 0 0 20px rgba(0, 240, 255, 0.35);
      background: #172233;
      flex-shrink: 0;
    }
    .eyebrow {
      display: inline-block; font-size: 11px; font-weight: 700; letter-spacing: 0.12em;
      text-transform: uppercase; color: var(--cyan);
      background: rgba(0, 240, 255, 0.10); border: 1px solid rgba(0, 240, 255, 0.35);
      padding: 3px 10px; border-radius: 999px; margin-bottom: 6px;
    }
    h1 { margin: 0; font-size: 22px; font-weight: 800; letter-spacing: -0.01em; }
    .header-sub { margin: 4px 0 0; font-size: 13px; color: var(--muted); }
    .pills { display: flex; flex-direction: column; align-items: flex-end; gap: 6px; }
    .pill {
      display: inline-flex; align-items: center; gap: 8px;
      padding: 6px 12px; border-radius: 999px; font-size: 12px; font-weight: 600;
      background: rgba(5, 11, 20, 0.85); border: 1px solid var(--border); color: var(--sub);
    }
    .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--emerald); box-shadow: 0 0 10px var(--emerald); }
    .dot.amber { background: var(--amber); box-shadow: 0 0 10px var(--amber); }

    /* Cards */
    .card {
      background: rgba(11, 19, 36, 0.92);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 20px 22px;
      margin-bottom: 16px;
      box-shadow: 0 12px 32px rgba(0, 0, 0, 0.35);
    }
    .card.highlight { border-color: var(--border-strong); box-shadow: 0 0 28px rgba(0, 240, 255, 0.10); }
    .card-head {
      display: flex; align-items: center; justify-content: space-between; gap: 12px;
      margin-bottom: 14px; flex-wrap: wrap;
    }
    .card-title {
      display: flex; align-items: center; gap: 10px;
      font-size: 16px; font-weight: 700; color: var(--text);
    }
    .step-badge {
      font-size: 11px; font-weight: 800; color: #050B14; background: var(--cyan);
      padding: 2px 8px; border-radius: 6px; letter-spacing: 0.05em; text-transform: uppercase;
    }
    .step-badge.green { background: var(--emerald); }
    .card-desc { margin: -6px 0 14px; font-size: 13px; color: var(--muted); line-height: 1.45; }

    /* Raw Video Dropzone */
    .path-bar {
      display: flex; align-items: center; justify-content: space-between; gap: 10px;
      background: rgba(5, 11, 20, 0.85); border: 1px solid rgba(148, 163, 184, 0.2);
      border-radius: 10px; padding: 10px 14px; margin-bottom: 12px; flex-wrap: wrap;
    }
    .path-code {
      font-family: Consolas, "Cascadia Code", monospace; font-size: 12.5px; color: var(--cyan);
      word-break: break-all;
    }
    .btn-row { display: flex; gap: 8px; flex-wrap: wrap; }
    .btn {
      cursor: pointer; border: 1px solid var(--border-strong);
      background: rgba(0, 240, 255, 0.10); color: var(--text);
      padding: 8px 14px; border-radius: 9px; font-size: 13px; font-weight: 600;
      transition: all 0.15s ease; display: inline-flex; align-items: center; gap: 7px;
    }
    .btn:hover { background: rgba(0, 240, 255, 0.22); transform: translateY(-1px); }
    .btn.secondary { border-color: rgba(148, 163, 184, 0.35); background: rgba(15, 23, 42, 0.8); color: var(--sub); }
    .btn.secondary:hover { border-color: var(--cyan); color: var(--text); }
    .dropzone {
      border: 1.5px dashed rgba(0, 240, 255, 0.42);
      border-radius: 12px; padding: 18px; text-align: center;
      background: rgba(5, 11, 20, 0.55); transition: all 0.15s ease; cursor: pointer;
    }
    .dropzone.dragover {
      border-color: var(--cyan); background: rgba(0, 240, 255, 0.12);
      box-shadow: inset 0 0 24px rgba(0, 240, 255, 0.16);
    }
    .dropzone strong { color: var(--cyan); }
    .progress-wrap {
      display: none; margin-top: 12px; background: rgba(5, 11, 20, 0.9);
      border-radius: 999px; height: 10px; overflow: hidden; border: 1px solid var(--border);
    }
    .progress-bar {
      height: 100%; width: 0%; background: linear-gradient(90deg, var(--cyan), var(--emerald));
      transition: width 0.12s linear;
    }
    .video-status {
      margin-top: 12px; padding: 12px 14px; border-radius: 10px;
      display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap;
      background: rgba(245, 158, 11, 0.10); border: 1px solid rgba(245, 158, 11, 0.45);
      font-size: 13px;
    }
    .video-status.ready {
      background: rgba(16, 185, 129, 0.12); border-color: rgba(16, 185, 129, 0.55);
    }
    select, input[type="text"], textarea {
      width: 100%; padding: 10px 12px; border-radius: 9px;
      background: rgba(5, 11, 20, 0.9); border: 1px solid rgba(148, 163, 184, 0.3);
      color: var(--text); font-family: inherit; font-size: 13.5px; outline: none;
    }
    select:focus, input[type="text"]:focus, textarea:focus {
      border-color: var(--cyan); box-shadow: 0 0 0 3px rgba(0, 240, 255, 0.14);
    }

    /* Radio Option Cards */
    .options { display: grid; gap: 10px; }
    .options.cols-2 { grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); }
    .opt {
      position: relative; display: flex; align-items: flex-start; gap: 12px;
      padding: 13px 15px; border-radius: 12px; cursor: pointer;
      background: rgba(5, 11, 20, 0.65); border: 1px solid rgba(148, 163, 184, 0.22);
      transition: all 0.15s ease;
    }
    .opt:hover { background: var(--panel-hover); border-color: rgba(0, 240, 255, 0.45); }
    .opt input[type="radio"] {
      margin-top: 3px; accent-color: var(--cyan); width: 16px; height: 16px; flex-shrink: 0;
    }
    .opt.selected {
      background: rgba(0, 240, 255, 0.09); border-color: var(--cyan);
      box-shadow: 0 0 18px rgba(0, 240, 255, 0.12);
    }
    .opt-title { font-size: 14px; font-weight: 700; color: var(--text); display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .rec {
      font-size: 10.5px; font-weight: 800; letter-spacing: 0.04em; text-transform: uppercase;
      color: #050B14; background: var(--emerald); padding: 2px 7px; border-radius: 999px;
    }
    .opt-sub { font-size: 12.5px; color: var(--muted); margin-top: 3px; line-height: 1.4; }

    .manual-section { transition: opacity 0.2s ease; }
    .manual-section.autopilot-dim { opacity: 0.58; }
    .autopilot-note {
      display: none; margin-top: 10px; font-size: 12.5px; color: var(--emerald);
      background: rgba(16, 185, 129, 0.10); border: 1px solid rgba(16, 185, 129, 0.35);
      padding: 8px 12px; border-radius: 9px;
    }
    .autopilot-note.show { display: block; }

    .grid-2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 12px; margin-top: 10px; }
    label.field-lbl { display: block; font-size: 12px; font-weight: 700; color: var(--sub); margin-bottom: 5px; }

    /* Sticky Footer */
    .footer-bar {
      position: fixed; left: 0; right: 0; bottom: 0; z-index: 20;
      background: rgba(5, 11, 20, 0.94); backdrop-filter: blur(12px);
      border-top: 1px solid var(--border);
      padding: 14px 20px;
    }
    .footer-inner {
      max-width: 920px; margin: 0 auto;
      display: flex; align-items: center; justify-content: space-between; gap: 14px; flex-wrap: wrap;
    }
    .footer-status { font-size: 13px; color: var(--sub); }
    .footer-status strong { color: var(--cyan); }
    .btn-submit {
      cursor: pointer; border: none; border-radius: 12px;
      padding: 12px 26px; font-size: 14.5px; font-weight: 800; letter-spacing: 0.01em;
      color: #050B14;
      background: linear-gradient(135deg, var(--cyan), var(--emerald));
      box-shadow: 0 0 26px rgba(0, 240, 255, 0.35);
      transition: all 0.15s ease;
    }
    .btn-submit:hover:not(:disabled) { transform: translateY(-1px); box-shadow: 0 0 34px rgba(0, 240, 255, 0.55); }
    .btn-submit:disabled { opacity: 0.4; cursor: not-allowed; box-shadow: none; }

    .err-banner {
      display: none; margin-bottom: 14px; padding: 11px 14px; border-radius: 10px;
      background: rgba(239, 68, 68, 0.14); border: 1px solid rgba(239, 68, 68, 0.55);
      color: #FCA5A5; font-size: 13px; font-weight: 600;
    }
    .done-screen {
      display: none; text-align: center; padding: 56px 28px;
      background: rgba(11, 19, 36, 0.95); border: 1px solid var(--emerald);
      border-radius: 20px; box-shadow: 0 0 42px rgba(16, 185, 129, 0.18);
      margin-top: 32px;
    }
    .done-icon {
      width: 72px; height: 72px; margin: 0 auto 18px; border-radius: 50%;
      background: rgba(16, 185, 129, 0.16); border: 2px solid var(--emerald);
      display: flex; align-items: center; justify-content: center;
      font-size: 34px; color: var(--emerald);
    }
    .done-summary {
      margin: 22px auto 0; max-width: 620px; text-align: left;
      background: rgba(5, 11, 20, 0.85); border: 1px solid var(--border);
      border-radius: 12px; padding: 14px 16px; font-family: Consolas, monospace;
      font-size: 12.5px; color: var(--sub); white-space: pre-wrap;
    }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="header">
      <div class="brand">
        <img class="avatar" src="/assets/profile_picture" alt="GlennBot Automations" onerror="this.style.display='none'" />
        <div>
          <span class="eyebrow">GlennBot Automations • Loom Brand Editor</span>
          <h1>Pre-Edit Video Intake Form</h1>
          <p class="header-sub" id="projectSubtitle">Loading local project workspace...</p>
        </div>
      </div>
      <div class="pills">
        <div class="pill"><span class="dot" id="assetsDot"></span><span id="assetsText">Checking brand assets...</span></div>
        <div class="pill"><span class="dot"></span>100% Free Local Stack (1080p30)</div>
      </div>
    </div>

    <div id="errBanner" class="err-banner"></div>

    <form id="intakeForm">
      <!-- STEP 1: RAW VIDEO DROP-IN -->
      <div class="card highlight">
        <div class="card-head">
          <div class="card-title"><span class="step-badge">Required</span> Step 1 — Raw Loom Video in <code>01_raw_video/</code></div>
          <div class="btn-row">
            <button type="button" class="btn" id="openFolderBtn">Open 01_raw_video Folder</button>
            <button type="button" class="btn secondary" id="refreshBtn">Refresh</button>
          </div>
        </div>
        <p class="card-desc">Click <strong>Open 01_raw_video Folder</strong> to paste/move your recording directly (fastest for large videos), or drag &amp; drop it below.</p>
        <div class="path-bar">
          <span class="path-code" id="rawDirPath">...</span>
        </div>

        <div class="dropzone" id="dropzone">
          <div>Drop a <strong>.mp4 / .mov / .mkv / .webm</strong> file here, or <strong>click to browse</strong></div>
          <input type="file" id="fileInput" accept=".mp4,.mov,.mkv,.webm,.avi,.m4v,video/*" style="display:none" />
          <div class="progress-wrap" id="progressWrap"><div class="progress-bar" id="progressBar"></div></div>
        </div>

        <div class="video-status" id="videoStatus">
          <div id="videoStatusText">Waiting for a raw video file inside <code>01_raw_video/</code>...</div>
          <div id="videoSelectWrap" style="min-width:260px; display:none;">
            <select id="rawVideoSelect" name="raw_video_filename"></select>
          </div>
        </div>
      </div>

      <!-- STEP 2: AUTOPILOT SWITCH -->
      <div class="card highlight">
        <div class="card-head">
          <div class="card-title"><span class="step-badge green">Q1</span> Bahala na ba ako sa buong editing? (Autopilot Switch)</div>
        </div>
        <div class="options cols-2" data-group="autopilot">
          <label class="opt selected">
            <input type="radio" name="autopilot" value="yes" checked />
            <div>
              <div class="opt-title">Yes — Bahala Ka Na (Full Autopilot) <span class="rec">Recommended</span></div>
              <div class="opt-sub">Auto-apply all Recommended GlennBot branding, smart trim, captions, PII blur &amp; audio mastering as soon as you click Submit.</div>
            </div>
          </label>
          <label class="opt">
            <input type="radio" name="autopilot" value="no" />
            <div>
              <div class="opt-title">No — Let Me Customize Q2–Q7</div>
              <div class="opt-sub">Pick your exact goal, voiceover mode, caption style, pacing, branding level, and custom title/CTA below.</div>
            </div>
          </label>
        </div>
        <div class="autopilot-note show" id="autopilotNote">
          Full Autopilot active — all (Recommended) settings below are pre-selected. You can still add optional notes in Q7 or click <strong>Save &amp; Start Editing</strong> right away!
        </div>
      </div>

      <!-- MANUAL PREFERENCES (PRE-FILLED WITH RECOMMENDED) -->
      <div id="manualSection" class="manual-section autopilot-dim">
        <!-- Q2 -->
        <div class="card">
          <div class="card-head"><div class="card-title"><span class="step-badge">Q2</span> Video Goal / Audience</div></div>
          <div class="options">
            <label class="opt selected">
              <input type="radio" name="video_goal" value="client_demo" checked />
              <div>
                <div class="opt-title">Client Demo / Portfolio Showcase <span class="rec">Recommended</span></div>
                <div class="opt-sub">Clean, persuasive SaaS demo highlighting architecture, live results &amp; workflow clarity.</div>
              </div>
            </label>
            <label class="opt">
              <input type="radio" name="video_goal" value="tutorial" />
              <div>
                <div class="opt-title">Tutorial / Walkthrough</div>
                <div class="opt-sub">Step-by-step instructional pacing with clear section headers and visual callouts.</div>
              </div>
            </label>
            <label class="opt">
              <input type="radio" name="video_goal" value="quick_pitch" />
              <div>
                <div class="opt-title">Quick Pitch / Outreach Loom</div>
                <div class="opt-sub">Tight, punchy, fast-paced hook within the first 5 seconds optimized for prospects.</div>
              </div>
            </label>
          </div>
        </div>

        <!-- Q3 -->
        <div class="card">
          <div class="card-head"><div class="card-title"><span class="step-badge">Q3</span> Voiceover &amp; Audio Handling</div></div>
          <div class="options">
            <label class="opt selected">
              <input type="radio" name="audio_mode" value="auto_detect" checked />
              <div>
                <div class="opt-title">Auto-Detect (Keep Spoken Mic OR Generate Free Edge-TTS if Silent) <span class="rec">Recommended</span></div>
                <div class="opt-sub">Keeps &amp; masters your real voice if recorded; generates studio Edge-TTS (<code>en-US-AndrewNeural</code>) if silent screen capture.</div>
              </div>
            </label>
            <label class="opt">
              <input type="radio" name="audio_mode" value="edge_tts_replace" />
              <div>
                <div class="opt-title">Always Generate Studio Edge-TTS Voiceover</div>
                <div class="opt-sub">Mute raw audio and generate clean AI narration + ambient dark-tech BGM &amp; UI chimes.</div>
              </div>
            </label>
            <label class="opt">
              <input type="radio" name="audio_mode" value="keep_original_audio" />
              <div>
                <div class="opt-title">Keep Original Recording Audio Only</div>
                <div class="opt-sub">Keep your mic track normalized to -14 LUFS with subtle ducked BGM (no TTS).</div>
              </div>
            </label>
          </div>
        </div>

        <!-- Q4 -->
        <div class="card">
          <div class="card-head"><div class="card-title"><span class="step-badge">Q4</span> Auto-Captions &amp; On-Screen Callouts</div></div>
          <div class="options">
            <label class="opt selected">
              <input type="radio" name="captions_mode" value="full_captions_and_callouts" checked />
              <div>
                <div class="opt-title">Full Word-Highlighted Auto-Captions + Step Pills &amp; Lower Thirds <span class="rec">Recommended</span></div>
                <div class="opt-sub">Neon-cyan active-word captions in dedicated bottom strip + animated Lower Thirds + top-right Step Pills.</div>
              </div>
            </label>
            <label class="opt">
              <input type="radio" name="captions_mode" value="captions_only" />
              <div>
                <div class="opt-title">Clean Auto-Captions Only</div>
                <div class="opt-sub">Synced bottom-strip captions without extra Lower Third or pill overlays.</div>
              </div>
            </label>
            <label class="opt">
              <input type="radio" name="captions_mode" value="callouts_only" />
              <div>
                <div class="opt-title">Minimal Key-Point Titles Only</div>
                <div class="opt-sub">Chapter Lower Thirds and key callout badges only, no subtitle track.</div>
              </div>
            </label>
          </div>
        </div>

        <!-- Q5 -->
        <div class="card">
          <div class="card-head"><div class="card-title"><span class="step-badge">Q5</span> Pacing &amp; Dead-Air Cleanup</div></div>
          <div class="options">
            <label class="opt selected">
              <input type="radio" name="pacing_mode" value="smart_trim" checked />
              <div>
                <div class="opt-title">Smart Trim <span class="rec">Recommended</span></div>
                <div class="opt-sub">Cut dead loading screens, File Explorer/tab flashes &amp; silences &gt;1.5s while keeping natural flow.</div>
              </div>
            </label>
            <label class="opt">
              <input type="radio" name="pacing_mode" value="tight_fast" />
              <div>
                <div class="opt-title">Tight / Fast-Paced</div>
                <div class="opt-sub">Aggressive trimming &amp; smooth speed-ramps on repetitive typing/waits for maximum retention.</div>
              </div>
            </label>
            <label class="opt">
              <input type="radio" name="pacing_mode" value="keep_timing" />
              <div>
                <div class="opt-title">Keep Original Timing</div>
                <div class="opt-sub">No timeline cuts; apply branding, privacy blurs, audio mastering, and captions only.</div>
              </div>
            </label>
          </div>
        </div>

        <!-- Q6 -->
        <div class="card">
          <div class="card-head"><div class="card-title"><span class="step-badge">Q6</span> Intro / Outro &amp; Branding Treatment</div></div>
          <div class="options cols-2">
            <label class="opt selected">
              <input type="radio" name="branding_mode" value="full_branding" checked />
              <div>
                <div class="opt-title">Full GlennBot Branding <span class="rec">Recommended</span></div>
                <div class="opt-sub">Cover Photo intro + rounded cyan viewport + Profile watermark + CTA outro + 1080p thumbnail.</div>
              </div>
            </label>
            <label class="opt">
              <input type="radio" name="branding_mode" value="subtle_branding" />
              <div>
                <div class="opt-title">Subtle Branding Only</div>
                <div class="opt-sub">Corner Profile badge + branded captions &amp; clean chrome crop (no intro/outro cards).</div>
              </div>
            </label>
          </div>
        </div>
      </div>

      <!-- Q7: ALWAYS ACCESSIBLE OPTIONAL NOTES / CUSTOM TITLE -->
      <div class="card">
        <div class="card-head"><div class="card-title"><span class="step-badge">Q7</span> Title, CTA &amp; Privacy Blur Notes (Optional)</div></div>
        <div class="options cols-2">
          <label class="opt selected">
            <input type="radio" name="title_mode" value="auto" checked />
            <div>
              <div class="opt-title">Auto-Generate from Video Content <span class="rec">Recommended</span></div>
              <div class="opt-sub">Automatically craft an on-brand title, subtitle, and CTA from what happens on screen.</div>
            </div>
          </label>
          <label class="opt">
            <input type="radio" name="title_mode" value="custom" />
            <div>
              <div class="opt-title">Use Custom Title / CTA</div>
              <div class="opt-sub">Specify the exact intro title, subtitle, or CTA you want emphasized.</div>
            </div>
          </label>
        </div>

        <div id="customTitleFields" class="grid-2" style="display:none;">
          <div>
            <label class="field-lbl" for="customTitle">Intro Title</label>
            <input type="text" id="customTitle" name="custom_title" placeholder="e.g., SYS-05: AI Voice Receptionist & Live Booking" />
          </div>
          <div>
            <label class="field-lbl" for="customCta">Outro CTA Text</label>
            <input type="text" id="customCta" name="custom_cta" placeholder="e.g., Book a Discovery Call • Test Live on My Portfolio" />
          </div>
        </div>

        <div style="margin-top: 12px;">
          <label class="field-lbl" for="specialNotes">Privacy Blur Targets / Extra Instructions (Optional)</label>
          <textarea id="specialNotes" name="special_notes" rows="2" placeholder="Default: Auto-scrub all personal emails, phone numbers, chat sidebars, Google avatars, File Explorer, browser tabs &amp; taskbar. Add any extra notes here..."></textarea>
        </div>
      </div>

      <div class="footer-bar">
        <div class="footer-inner">
          <div class="footer-status" id="footerStatus">Waiting for raw video in <strong>01_raw_video/</strong>...</div>
          <div class="btn-row">
            <button type="button" class="btn secondary" id="cancelBtn">Cancel</button>
            <button type="submit" class="btn-submit" id="submitBtn" disabled>Save &amp; Start Editing &rarr;</button>
          </div>
        </div>
      </div>
    </form>

    <div class="done-screen" id="doneScreen">
      <div class="done-icon">&#10003;</div>
      <h1 style="font-size:26px; margin-bottom:8px;">Preferences Saved — Editing Starting Now!</h1>
      <p style="color:var(--sub); font-size:15px; margin:0;">You can close this browser tab and return to Antigravity.</p>
      <div class="done-summary" id="doneSummary"></div>
    </div>
  </div>

  <script>
    const state = { videos: [], submitting: false };

    function showError(msg) {
      const el = document.getElementById("errBanner");
      el.textContent = msg;
      el.style.display = msg ? "block" : "none";
    }

    function syncOptionStyles() {
      document.querySelectorAll(".opt").forEach((lbl) => {
        const inp = lbl.querySelector("input[type=radio]");
        if (inp) lbl.classList.toggle("selected", inp.checked);
      });
      const autoYes = document.querySelector('input[name="autopilot"]:checked').value === "yes";
      document.getElementById("manualSection").classList.toggle("autopilot-dim", autoYes);
      document.getElementById("autopilotNote").classList.toggle("show", autoYes);
      if (autoYes) {
        const defaults = {
          video_goal: "client_demo",
          audio_mode: "auto_detect",
          captions_mode: "full_captions_and_callouts",
          pacing_mode: "smart_trim",
          branding_mode: "full_branding",
        };
        Object.entries(defaults).forEach(([k, v]) => {
          const r = document.querySelector(`input[name="${k}"][value="${v}"]`);
          if (r) r.checked = true;
        });
        document.querySelectorAll("#manualSection .opt").forEach((lbl) => {
          const inp = lbl.querySelector("input[type=radio]");
          if (inp) lbl.classList.toggle("selected", inp.checked);
        });
      }
      const isCustomTitle = document.querySelector('input[name="title_mode"]:checked').value === "custom";
      document.getElementById("customTitleFields").style.display = isCustomTitle ? "grid" : "none";
      updateFooter();
    }

    // If user clicks any manual option in Q2-Q6 while Autopilot is Yes, auto-switch Q1 to No
    document.querySelectorAll("#manualSection input[type=radio]").forEach((inp) => {
      inp.addEventListener("change", () => {
        document.querySelector('input[name="autopilot"][value="no"]').checked = true;
        syncOptionStyles();
      });
    });
    document.querySelectorAll('input[name="autopilot"], input[name="title_mode"]').forEach((inp) => {
      inp.addEventListener("change", syncOptionStyles);
    });

    function updateFooter() {
      const btn = document.getElementById("submitBtn");
      const status = document.getElementById("footerStatus");
      const autoYes = document.querySelector('input[name="autopilot"]:checked').value === "yes";
      if (state.videos.length === 0) {
        btn.disabled = true;
        status.innerHTML = 'Waiting for raw video in <strong>01_raw_video/</strong>...';
      } else {
        btn.disabled = state.submitting;
        const chosen = document.getElementById("rawVideoSelect").value || state.videos[0].name;
        status.innerHTML = `Ready: <strong>${chosen}</strong> &bull; Mode: <strong>${autoYes ? "Full Autopilot" : "Custom"}</strong>`;
      }
    }

    async function refreshStatus() {
      try {
        const res = await fetch("/api/status");
        const data = await res.json();
        document.getElementById("projectSubtitle").textContent = `Workspace: ${data.project_name}`;
        document.getElementById("rawDirPath").textContent = data.raw_dir;

        const assetsOk = data.brand_assets.profile_picture && data.brand_assets.cover_photo;
        document.getElementById("assetsDot").className = assetsOk ? "dot" : "dot amber";
        document.getElementById("assetsText").textContent = assetsOk
          ? "Profile & Cover Ready"
          : "Missing Brand Asset(s)";

        state.videos = data.videos || [];
        const vs = document.getElementById("videoStatus");
        const vt = document.getElementById("videoStatusText");
        const sw = document.getElementById("videoSelectWrap");
        const sel = document.getElementById("rawVideoSelect");
        const prevVal = sel.value;

        if (state.videos.length > 0) {
          vs.classList.add("ready");
          vt.innerHTML = `<strong>&#10003; Raw video detected (${state.videos.length})</strong> — ready to edit`;
          sw.style.display = "block";
          sel.innerHTML = "";
          state.videos.forEach((v) => {
            const opt = document.createElement("option");
            opt.value = v.name;
            opt.textContent = `${v.name} (${v.size_mb} MB)`;
            sel.appendChild(opt);
          });
          if (prevVal && state.videos.some((v) => v.name === prevVal)) {
            sel.value = prevVal;
          }
        } else {
          vs.classList.remove("ready");
          vt.innerHTML = 'Waiting for a raw video file inside <code>01_raw_video/</code>...';
          sw.style.display = "none";
          sel.innerHTML = "";
        }
        updateFooter();
      } catch (e) {
        // Ignore transient poll errors after shutdown
      }
    }

    document.getElementById("rawVideoSelect").addEventListener("change", updateFooter);
    document.getElementById("refreshBtn").addEventListener("click", refreshStatus);
    document.getElementById("openFolderBtn").addEventListener("click", async () => {
      await fetch("/api/open-folder", { method: "POST" });
    });

    // Drag-and-drop & Browse streaming upload
    const dz = document.getElementById("dropzone");
    const fi = document.getElementById("fileInput");
    dz.addEventListener("click", () => fi.click());
    dz.addEventListener("dragover", (e) => { e.preventDefault(); dz.classList.add("dragover"); });
    dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
    dz.addEventListener("drop", (e) => {
      e.preventDefault(); dz.classList.remove("dragover");
      if (e.dataTransfer.files && e.dataTransfer.files[0]) uploadFile(e.dataTransfer.files[0]);
    });
    fi.addEventListener("change", () => { if (fi.files && fi.files[0]) uploadFile(fi.files[0]); });

    function uploadFile(file) {
      showError("");
      const pw = document.getElementById("progressWrap");
      const pb = document.getElementById("progressBar");
      pw.style.display = "block";
      pb.style.width = "4%";

      const xhr = new XMLHttpRequest();
      xhr.open("POST", "/api/upload", true);
      xhr.setRequestHeader("X-Filename", encodeURIComponent(file.name));
      xhr.upload.onprogress = (ev) => {
        if (ev.lengthComputable) pb.style.width = `${Math.max(5, Math.round((ev.loaded / ev.total) * 100))}%`;
      };
      xhr.onload = () => {
        pw.style.display = "none";
        if (xhr.status === 200) {
          refreshStatus();
        } else {
          showError("Upload failed: " + xhr.responseText);
        }
      };
      xhr.onerror = () => { pw.style.display = "none"; showError("Upload interrupted. Use 'Open 01_raw_video Folder' to paste directly."); };
      xhr.send(file);
    }

    document.getElementById("cancelBtn").addEventListener("click", async () => {
      await fetch("/api/cancel", { method: "POST" });
      document.getElementById("intakeForm").style.display = "none";
      document.getElementById("doneScreen").style.display = "block";
      document.querySelector(".done-icon").innerHTML = "&times;";
      document.querySelector("#doneScreen h1").textContent = "Intake Cancelled";
      document.querySelector("#doneScreen p").textContent = "You can close this browser tab.";
      document.getElementById("doneSummary").style.display = "none";
    });

    document.getElementById("intakeForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      showError("");
      if (state.videos.length === 0) {
        showError("Please drop a raw video file into 01_raw_video/ before submitting.");
        return;
      }
      state.submitting = true;
      updateFooter();

      const fd = new FormData(e.target);
      const payload = {
        raw_video_filename: document.getElementById("rawVideoSelect").value || state.videos[0].name,
        autopilot: fd.get("autopilot") === "yes",
        video_goal: fd.get("video_goal"),
        audio_mode: fd.get("audio_mode"),
        captions_mode: fd.get("captions_mode"),
        pacing_mode: fd.get("pacing_mode"),
        branding_mode: fd.get("branding_mode"),
        title_mode: fd.get("title_mode"),
        custom_title: (fd.get("custom_title") || "").toString().trim(),
        custom_cta: (fd.get("custom_cta") || "").toString().trim(),
        special_notes: (fd.get("special_notes") || "").toString().trim(),
      };

      try {
        const res = await fetch("/api/submit", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const data = await res.json();
        if (!res.ok) {
          state.submitting = false;
          updateFooter();
          showError(data.error || "Could not save intake form.");
          return;
        }
        clearInterval(pollTimer);
        document.getElementById("intakeForm").style.display = "none";
        document.getElementById("doneScreen").style.display = "block";
        document.getElementById("doneSummary").textContent = JSON.stringify(data.saved, null, 2);
      } catch (err) {
        state.submitting = false;
        updateFooter();
        showError("Failed to submit preferences: " + err.message);
      }
    });

    syncOptionStyles();
    refreshStatus();
    const pollTimer = setInterval(refreshStatus, 2000);
  </script>
</body>
</html>
"""


def run_intake_server(project_dir: Path, port: int = 0, open_browser: bool = True) -> int:
    project_dir = project_dir.resolve()
    raw_dir = project_dir / "01_raw_video"
    assets_dir = project_dir / "02_brand_assets"
    plan_dir = project_dir / "04_captions_and_plan"
    raw_dir.mkdir(parents=True, exist_ok=True)
    plan_dir.mkdir(parents=True, exist_ok=True)

    config_out = plan_dir / "intake_config.json"
    result_state: Dict[str, Optional[int]] = {"exit_code": 0}

    def find_profile_asset() -> Optional[Path]:
        for name in ("profile_picture.jfif", "Profile Picture.jfif", "profile_picture.png"):
            p = assets_dir / name
            if p.exists():
                return p
        return None

    def find_cover_asset() -> Optional[Path]:
        for name in ("cover_photo.jfif", "Cover Photo.jfif", "cover_photo.png"):
            p = assets_dir / name
            if p.exists():
                return p
        return None

    class IntakeHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            return

        def _send_json(self, obj: Dict, status: int = HTTPStatus.OK) -> None:
            body = json.dumps(obj).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path in ("/", "/index.html"):
                body = HTML_PAGE.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            if path == "/assets/profile_picture":
                asset = find_profile_asset()
                if asset is None:
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                raw = asset.read_bytes()
                ctype = "image/png" if asset.suffix.lower() == ".png" else "image/jpeg"
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return

            if path == "/api/status":
                existing = None
                if config_out.exists():
                    try:
                        existing = json.loads(config_out.read_text(encoding="utf-8"))
                    except Exception:
                        existing = None
                self._send_json({
                    "project_name": project_dir.name,
                    "raw_dir": str(raw_dir),
                    "raw_dir_uri": to_file_uri(raw_dir),
                    "videos": list_raw_videos(raw_dir),
                    "brand_assets": {
                        "profile_picture": find_profile_asset() is not None,
                        "cover_photo": find_cover_asset() is not None,
                    },
                    "existing_config": existing,
                })
                return

            self.send_error(HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            path = urlparse(self.path).path

            if path == "/api/open-folder":
                ok = open_folder_in_os(raw_dir)
                self._send_json({"opened": ok, "path": str(raw_dir)})
                return

            if path == "/api/upload":
                fname = sanitize_filename(self.headers.get("X-Filename", "raw_loom.mp4"))
                if Path(fname).suffix.lower() not in VIDEO_EXTS:
                    self._send_json({"error": f"Unsupported video extension for {fname}"}, HTTPStatus.BAD_REQUEST)
                    return
                try:
                    content_len = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    self._send_json({"error": "Invalid Content-Length"}, HTTPStatus.BAD_REQUEST)
                    return
                if content_len <= 0:
                    self._send_json({"error": "Empty upload body"}, HTTPStatus.BAD_REQUEST)
                    return

                dst = raw_dir / fname
                remaining = content_len
                chunk_size = 1024 * 1024
                with open(dst, "wb") as out_f:
                    while remaining > 0:
                        chunk = self.rfile.read(min(chunk_size, remaining))
                        if not chunk:
                            break
                        out_f.write(chunk)
                        remaining -= len(chunk)
                self._send_json({"uploaded": dst.name, "size_mb": round(dst.stat().st_size / (1024 * 1024), 2)})
                return

            if path == "/api/cancel":
                result_state["exit_code"] = 2
                self._send_json({"cancelled": True})
                threading.Timer(0.35, self.server.shutdown).start()
                return

            if path == "/api/submit":
                try:
                    clen = int(self.headers.get("Content-Length", "0"))
                    payload = json.loads(self.rfile.read(clen).decode("utf-8"))
                except Exception as exc:
                    self._send_json({"error": f"Invalid JSON payload: {exc}"}, HTTPStatus.BAD_REQUEST)
                    return

                videos = list_raw_videos(raw_dir)
                if not videos:
                    self._send_json(
                        {"error": "No raw video found inside 01_raw_video/. Drop your recording first."},
                        HTTPStatus.BAD_REQUEST,
                    )
                    return

                chosen = str(payload.get("raw_video_filename") or videos[0]["name"])
                if not (raw_dir / chosen).exists():
                    chosen = videos[0]["name"]

                saved = {
                    "submitted_at_utc": datetime.now(timezone.utc).isoformat(),
                    "project_name": project_dir.name,
                    "raw_video_filename": chosen,
                    "autopilot": bool(payload.get("autopilot", True)),
                    "video_goal": payload.get("video_goal", "client_demo"),
                    "audio_mode": payload.get("audio_mode", "auto_detect"),
                    "captions_mode": payload.get("captions_mode", "full_captions_and_callouts"),
                    "pacing_mode": payload.get("pacing_mode", "smart_trim"),
                    "branding_mode": payload.get("branding_mode", "full_branding"),
                    "title_mode": payload.get("title_mode", "auto"),
                    "custom_title": str(payload.get("custom_title", "")).strip(),
                    "custom_cta": str(payload.get("custom_cta", "")).strip(),
                    "special_notes": str(payload.get("special_notes", "")).strip(),
                }
                config_out.write_text(json.dumps(saved, indent=2), encoding="utf-8")
                result_state["exit_code"] = 0
                self._send_json({"ok": True, "config_path": str(config_out), "saved": saved})
                threading.Timer(0.45, self.server.shutdown).start()
                return

            self.send_error(HTTPStatus.NOT_FOUND)

    server = ThreadingHTTPServer(("127.0.0.1", port), IntakeHandler)
    actual_port = server.server_address[1]
    url = f"http://127.0.0.1:{actual_port}/"

    print(f"INTAKE_URL: {url}", flush=True)
    print(f"RAW_VIDEO_DIR: {raw_dir}", flush=True)
    print(f"RAW_VIDEO_LINK: {to_file_uri(raw_dir)}", flush=True)
    print("Waiting for form submission in your browser...", flush=True)

    if open_browser:
        threading.Timer(0.25, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        result_state["exit_code"] = 2
    finally:
        server.server_close()

    if result_state["exit_code"] == 0 and config_out.exists():
        print(f"INTAKE_SAVED: {config_out}", flush=True)
    else:
        print("INTAKE_CANCELLED", flush=True)
    return int(result_state["exit_code"] or 0)


def main() -> int:
    parser = argparse.ArgumentParser(description="Launch the local GlennBot Loom Video HTML Intake Form.")
    parser.add_argument("--project-dir", required=True, help="Separate local video project root folder.")
    parser.add_argument("--port", type=int, default=0, help="Local HTTP port (0 = auto-pick free port).")
    parser.add_argument("--no-open", action="store_true", help="Do not auto-open the system web browser.")
    args = parser.parse_args()
    return run_intake_server(Path(args.project_dir), port=args.port, open_browser=not args.no_open)


if __name__ == "__main__":
    raise SystemExit(main())
