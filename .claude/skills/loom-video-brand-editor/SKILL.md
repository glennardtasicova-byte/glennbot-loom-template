---
name: loom-video-brand-editor
description: End-to-end autonomous Loom video analyzer, timestamped auto-caption generator, and branded video editor powered by the all-in-one GlennBot Loom Studio local HTML UI (studio_app.py). Trigger immediately whenever the user says "Install https://github.com/glennardtasicova-byte/glennbot-loom-template" or asks to edit/brand a Loom video. Handles target folder selection & 6-folder scaffolding, raw video drop-in/upload, Full Autopilot or custom intake, Zero-API Gemini 3D Sprite Sheets, After Effects-style SVG motion graphics, QA privacy-blur gallery, playable 1080p playback, and "+ Edit New Video" looping.
---

# GlennBot Loom Video Brand Editor Skill (Claude Code & Cross-Agent)

> **INSTANT AUTO-LAUNCH TRIGGER RULE (NO EXTRA CHAT QUESTIONS):**
> Whenever the user says **`Install https://github.com/glennardtasicova-byte/glennbot-loom-template`** (or invokes `/loom-video-brand-editor`):
> 1. Ensure the local repo clone exists (current repo root if already inside it, or `<LOCAL_CLONE_DIR>/glennbot-loom-template`; `git clone https://github.com/glennardtasicova-byte/glennbot-loom-template.git` if missing, or fast `git pull --ff-only` if present) and install `requirements.txt` only if a package (`cv2`, `PIL`, `edge_tts`, `faster_whisper`, `playwright`) is missing.
> 2. **IMMEDIATELY launch `studio_app.py --detach`** + start `--wait-intake --after-submission 0` in the background (`run_in_background: true`) with zero preliminary chat questions — reply in 1 short line with the live `STUDIO_URL` (`http://127.0.0.1:<port>/`) and wait!

## 1. Brand Identity, Assets & Zero-Cost Rules
- **Reusable GitHub Template Repo**: `https://github.com/glennardtasicova-byte/glennbot-loom-template`
- **Bundled Brand Assets** (inside `02_brand_assets/` of the repo & auto-copied into every scaffolded project):
  - `profile_picture.jfif` (`1024x1024` square logo — always strict `1:1` circular crop, never stretch).
  - `cover_photo.jfif` (`1024x390` wide banner — proportional scale, feathered top/bottom into `#050B14`).
- **Strict Separation Rule**: NEVER store raw videos, working files, or `.mp4` outputs inside the GitHub repo folder, and NEVER copy `.git/` into a user's project workspace.
- **100% Free Local Stack (Zero Paid APIs)**: `Python 3` + `OpenCV` + `NumPy` + `Pillow` + `Playwright (local Edge/Chrome)` + `edge-tts` (`en-US-AndrewNeural`, `+5%`) + `faster-whisper` (`base.en`, `int8`, FFmpeg 16kHz `f32le` pipe) + `FFmpeg / FFprobe`.
- **Palette & Framing**: Canvas `#050B14`, Glass panels `#0B1324`, Neon Cyan `#00F0FF`, Emerald `#10B981`, Amber `#F59E0B`, White `#F8FAFC`. Crop browser tabs & Windows taskbar BEFORE scaling/zooming, place inside rounded `16px` cyan-bordered viewport with `>=130px` dedicated bottom dark caption strip (`Segoe UI Bold 42px`, active-word `#00F0FF`, zero overlap with Lower Thirds or app UI).
- **Motion Graphics (`ae_svg` default via `motion_fx.py` + `svg_motion.py`)**: Rotating HUD Intro/Outro, kinetic `SvgStingerSpec` chapter bumpers, animated `SvgPipelineSpec` workflow diagrams, `SvgImpactGridSpec` KPI summary cards, silky C2 Smootherstep zoom/pan (zero frame-blending ghosting), `FocusBoxSpec`, `CalloutBadgeSpec`, `ClickRippleSpec`, and live voice waveform pill.
- **Anti-Blurred-Wall Rule**: For messaging/inbox apps with blurred sidebars, apply full left-sidebar `BlurBox` protection AND zoom `1.28x–1.48x` focused right (`fx=0.70..1.00`) so active chat messages stay crisp & large.

## 2. Step-by-Step Autonomous Execution Flow

### Step 1 — Launch Persistent HTML Studio UI (`--detach`) & Wait for Tab 1 Intake
```bash
# 1) Launch detached server (prints STUDIO_URL & STUDIO_PID, exits 0 immediately!)
python -u "<REPO_DIR>/03_scripts/studio_app.py" --detach --session-file "<SESSION_JSON>"

# 2) Run intake waiter in the background (Claude Code: run_in_background=true)
python -u "<REPO_DIR>/03_scripts/studio_app.py" --wait-intake --after-submission 0 --session-file "<SESSION_JSON>" --timeout 1800
```
- Stream milestones to Tab 2 via:
  ```bash
  python "<PROJECT_ROOT>/03_scripts/studio_bridge.py" --project-dir "<PROJECT_ROOT>" --source Claude --level agent --stage <analyze|storyboard|preview_qa|render|audit> --progress <0..100> --log "<Milestone>"
  ```

### Step 2 — Deep Frame & Audio Analysis (`analyze_video.py`)
- Run `<PROJECT_ROOT>/03_scripts/analyze_video.py --project-dir "<PROJECT_ROOT>" --interval 1.8` (plus `--start`/`--end --interval 0.5` near app switches, taskbar hovers, or file upload dialogs).
- Visually inspect extracted pixel-grid contact sheets (`05_working_files/inspect/`) with the **Read** tool to map exact clean cuts, privacy blur coordinates, and zoom focus targets.

### Step 3 — Optional Zero-API Gemini 3D Sprite Sheet Studio
When `enable_sprite_sheet: true` in `04_captions_and_plan/intake_config.json`:
1. Write `<PROJECT_ROOT>/04_captions_and_plan/sprite_slots.json` (6 icons tailored to this recording) and push to Tab 2:
   ```bash
   python "<PROJECT_ROOT>/03_scripts/studio_bridge.py" --project-dir "<PROJECT_ROOT>" --source Claude --request-sprites "<PROJECT_ROOT>/04_captions_and_plan/sprite_slots.json" --project-title "<Title>" --cols 3 --rows 2
   ```
2. Wait in the background (`run_in_background: true`) for user Approval or Skip:
   ```bash
   python -u "<REPO_DIR>/03_scripts/studio_app.py" --wait-sprites --project-dir "<PROJECT_ROOT>" --req-id <SPRITE_REQ_ID> --timeout 1800
   ```
3. Load `sprites = load_project_sprites(project_dir)` in `build_demo.py` (falls back cleanly to vector SVGs if skipped).

### Step 4 — Author `build_demo.py`, Preview QA (`--preview-qa`), Full Render (`--full`) & Deliver
1. Author `<PROJECT_ROOT>/03_scripts/build_demo.py` importing `loom_engine.py`.
2. Run `--preview-qa` FIRST and inspect EVERY `05_working_files/qa_previews/clip_boundaries_sheet_*.png` (`START / MID / END` per clip) and SVG preview PNG with the **Read** tool. Trim any boundary showing taskbar hover previews, File Explorer, or unopen modals!
3. Run `--full` (`1920x1080`, H.264 `crf 18`, `-14 LUFS`, soft `.srt`, `thumbnail.png`, auto-published to **Tab 3**!). Inspect `05_working_files/qa_final/contact_sheet_*.png` (`every 1.0s`).
4. **Keep the detached `studio_app.py` server running** and re-arm `--wait-intake --after-submission <CURRENT_SUBMISSION_ID>` in the background so **`+ Edit New Video`** works seamlessly!
