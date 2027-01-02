# CLAUDE.md — GlennBot Loom Video Brand Editor Studio

This repository powers the **100% Free Local GlennBot Loom Studio** — turning raw Loom screen recordings into studio-polished `1920x1080` branded SaaS product demos with After Effects-style SVG motion graphics, Zero-API Gemini 3D Sprite Sheets, privacy-blur QA, and `-14 LUFS` audio mastering. Works natively with **Claude Code** and **Antigravity**.

## Instant Auto-Launch Rule (Zero Preliminary Chat Questions)
Whenever the user asks to launch GlennBot Loom Studio, edit/brand a Loom video here, or runs `Install https://github.com/glennardtasicova-byte/glennbot-loom-template`:
1. Do **NOT** ask intake questions in chat — the local HTML Studio UI handles target folder selection, 6-folder scaffolding, raw video drop-in/upload, Full Autopilot or custom intake, and live logs.
2. Verify Python dependencies only if missing (`cv2`, `PIL`, `edge_tts`, `faster_whisper`, `playwright`): `pip install -r requirements.txt`.
3. Launch the Studio UI detached (returns immediately with `STUDIO_URL` & `STUDIO_PID` and stays alive across Intake -> Live Logs -> Playable 1080p Video!):
   ```bash
   python -u 03_scripts/studio_app.py --detach --session-file "/tmp/loom_studio_session.json"
   ```
   *(On Windows, use a temp session path such as `%TEMP%\loom_studio_session.json` or `$env:TEMP\loom_studio_session.json`.)*
4. Start the passive intake waiter in the background (`run_in_background: true`):
   ```bash
   python -u 03_scripts/studio_app.py --wait-intake --after-submission 0 --session-file "<SESSION_JSON>" --timeout 1800
   ```
5. Reply in **1 short line** with the live `STUDIO_URL` (`http://127.0.0.1:<port>/`) so the user can pick a separate local folder, drop their raw recording, and click **Save & Start Editing**.

## Core Rules
- **100% Free Local Open-Source Stack Only:** Zero paid APIs, zero API keys (`Python 3`, `OpenCV`, `NumPy`, `Pillow`, `Playwright`, `edge-tts`, `faster-whisper`, `FFmpeg/FFprobe`).
- **Strict Separation Rule:** Never put raw videos, working files, or `.mp4` outputs inside this GitHub repository, and never copy `.git/` into a user's project workspace.
- **Log Source:** Pass `--source Claude` when calling `studio_bridge.py` so live Tab 2 console logs show `[Claude]`.
- **Mandatory Visual QA:** Use your built-in **Read** tool to inspect `05_working_files/inspect/`, `05_working_files/qa_previews/clip_boundaries_sheet_*.png` (`START / MID / END` per clip!), and `05_working_files/qa_final/contact_sheet_*.png` to guarantee zero PII leaks, zero taskbar hover previews, zero File Explorer flashes, and crisp captions.
- **Keep Server Alive:** Never kill the detached `studio_app.py` process after finishing — Tab 3 needs it for `HTTP 206` 1080p streaming and the `+ Edit New Video` loop! Re-arm `--wait-intake --after-submission <CURRENT_SUBMISSION_ID>` in the background after delivery.

See `.claude/skills/loom-video-brand-editor/SKILL.md` for the full brand palette, typography, Zero-API Gemini 3D Sprite Sheet Studio handshake, motion graphics choreography, and render checklist.
