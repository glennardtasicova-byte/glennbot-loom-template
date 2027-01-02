# GlennBot Loom Video Brand Editor Template

Fixed 6-folder project template, bundled **GlennBot Automations** brand assets, and a 100% free local Python video-automation engine for turning raw Loom screen recordings into studio-polished `1920x1080 @ 30fps` product demos.

> **Important Separation Rule:** Keep this GitHub repository clean (code, folder blueprint, and brand assets only). Always scaffold a **separate local project folder** outside this repository for your raw Loom recordings (`01_raw_video/`) and final rendered `.mp4` exports (`06_final_output/`).

---

## Fixed Folder Structure

```text
<PROJECT_ROOT>/
├── 01_raw_video/               # Drop raw Loom recording(s) here (local only, gitignored)
├── 02_brand_assets/            # Bundled profile_picture.jfif & cover_photo.jfif
├── 03_scripts/                 # Reusable analyzer, scaffolder, and studio render engine
├── 04_captions_and_plan/       # Generated .ass/.srt captions, transcripts & edit_plan.json
├── 05_working_files/           # Inspect grids, temp audio/chapters, QA previews (gitignored)
└── 06_final_output/            # Final 1080p30 .mp4, soft .srt, and 1080p thumbnail.png
```

---

## 100% Free Local Stack (Zero Paid APIs)

- **Python 3** + **OpenCV** + **NumPy** + **Pillow** + **FFmpeg / FFprobe**
- **100% Local Zero-API Motion Graphics (`03_scripts/motion_fx.py` + `03_scripts/svg_motion.py` + `03_scripts/sprite_slicer.py`)** — After Effects-style rotating vector HUD intro/outro, kinetic SVG chapter/channel stinger bumpers (`SvgStingerSpec`), animated SVG architecture pipeline diagrams (`SvgPipelineSpec`), 3–4 card animated KPI impact dashboards (`SvgImpactGridSpec`), transparent RGBA metric/toast overlays (via local Edge/Playwright), glowing viewport progress bar, silky C2 Smootherstep zoom/pan (zero frame-blending ghosting), subtle 3D tilt, spotlight focus boxes, click ripples, floating callout badges, live voice waveform pill, spring-pop `.ass` captions, and `30fps / 60fps` output
- **Zero-API Gemini 3D Sprite Sheet Studio (Built into HTML GUI)** — After analyzing your raw video, Antigravity publishes a tailored copy-paste prompt in Tab 2 for free Gemini web (`gemini.google.com`) to generate 1 consistent `3×2` 3D glossy icon sprite sheet; drop that 1 image back into the HTML UI and `sprite_slicer.py` auto-slices gutters, extracts clean RGBA transparency with neon glow preservation, previews all 6 icons on a checkerboard, and animates them across Stingers, Pipeline Nodes, KPI Cards & Screen Popups (`SpritePopupSpec`)!
- **Automated Anti-Leak QA Guards** — `analyze_video.py` samples up to `180` pixel-grid frames (with `--start`/`--end` fine boundary inspection), `--preview-qa` generates `clip_boundaries_sheet_*.png` showing exact **START / MID / END** frames of every clip to catch taskbar hover previews & File Explorer leaks before rendering, and final audit samples every `1.0s`
- **`edge-tts`** — Free Microsoft Neural TTS (`en-US-AndrewNeural`, `WordBoundary` timestamps) for silent demos
- **`faster-whisper`** — Local CPU word-level transcription & alignment (`word_timestamps=True`)
- **Procedural Audio (`numpy` + `wave`)** — Synthesized dark-tech ambient BGM, glass UI chimes, and transition whooshes, mastered with FFmpeg `sidechaincompress` ducking + `-14 LUFS` `loudnorm`

---

## Quick Start

### 1. Install Dependencies
Make sure `ffmpeg` and `ffprobe` are on your `PATH`, then install Python packages:

```bash
pip install -r requirements.txt
```

### 2. Launch the All-in-One GlennBot Loom Studio UI (Recommended)
Works natively with **Antigravity**, **Claude Code** (via bundled `CLAUDE.md` + `.claude/skills/loom-video-brand-editor/SKILL.md`), or standalone CLI — stays open across the entire lifecycle (**Target Folder Picker → Raw Video Drop-in → Intake Form → Live Progress & Logs → Built-In Playable 1080p Video Player + Copy Path / Open Folder**):

```bash
# Foreground (standalone / Antigravity daemon)
python 03_scripts/studio_app.py

# Detached background launcher (recommended for Claude Code / CLI agents — prints STUDIO_URL & PID and returns immediately!)
python 03_scripts/studio_app.py --detach
```

1. **Tab 1 — Setup & Intake:** Browse or paste a **separate local folder** outside this GitHub repo → click **Initialize 6 Folders** (scaffolds all 6 fixed folders + copies brand assets & scripts without `.git/`) → drop or upload your raw recording into `01_raw_video/` → pick **Full Autopilot** or custom Q2–Q7 options → click **Save & Start Editing**.
2. **Tab 2 — Live Logs & QA:** Watch real-time progress across all 6 stages, live Antigravity & Python/FFmpeg console logs (`studio_bridge.py`), and the clickable Privacy Blur QA Frame Gallery.
3. **Tab 3 — Final Video & Export:** Play the rendered `1920x1080 @ 30fps` video right inside the browser (`HTTP/1.1` + `HEAD` + chunked `206` byte-range streaming with automatic browser-safe H.264 verification), check duration/size/`-14 LUFS` badges, click **Copy Video Path** / **Copy Folder Path** / **Open & Highlight Video in Folder**, or click **`+ Edit New Video`** to reset back to Step 1 and reload the UI for your next video.

### 3. CLI / Scripted Usage (Optional)
You can also invoke each modular script directly:

```bash
# Scaffold a separate local video workspace (no .git copied)
python 03_scripts/scaffold_project.py --target "/path/to/separate/My_Loom_Demo"

# Analyze raw frames & export pixel-grid keyframes (pushes live logs to Studio UI)
python "<target>/03_scripts/analyze_video.py" --project-dir "<target>" --interval 2.0

# Push custom milestones or publish final video to the live Studio UI
python "<target>/03_scripts/studio_bridge.py" --project-dir "<target>" --stage storyboard --progress 40 --log "Authored edit plan"

# Build & render with loom_engine.py (automatically streams progress + publishes video to Tab 3!)
python "<target>/03_scripts/build_demo.py" --preview-qa
python "<target>/03_scripts/build_demo.py" --full
```

---

## Brand Identity Defaults (`loom_engine.py`)

| Element | Default Specification |
| :--- | :--- |
| **Canvas & Panels** | `#050B14` dark navy backdrop + `#0B1324` glass overlays |
| **Accents** | `#00F0FF` neon cyan (borders, active caption word), `#10B981` emerald (verified/live), `#F59E0B` amber |
| **Typography** | `Segoe UI` (fallback `DejaVu Sans` / `Arial`), bold `42px` `.ass` captions inside dedicated bottom dark strip (`MarginV=50`) |
| **Framing** | Chrome-cropped rounded `16px` viewport, `54px` circular top-right watermark, step pills, animated bottom-left lower thirds |
| **Export & Audio** | `1920x1080 @ 30fps`, H.264 (`crf 18`, `yuv420p`, `+faststart`), AAC `192k 48kHz stereo`, `-14 LUFS` / `-1.5 dBTP` |
