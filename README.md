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

### 2. Scaffold a Separate Local Video Workspace (No `.git` Copied)
Create a clean standalone working directory outside this repository:

```bash
python 03_scripts/scaffold_project.py --target "/path/to/separate/My_Loom_Demo"
```

This creates all 6 fixed folders, copies `02_brand_assets/` (`profile_picture.jfif` and `cover_photo.jfif`), and copies `intake_form.py`, `analyze_video.py`, and `loom_engine.py` into `<target>/03_scripts/` without copying `.git/`.

### 3. Open the Interactive HTML Intake Form (Drop Video + Pick Preferences)
Launch the zero-dependency local GlennBot intake UI in your browser:

```bash
python "<target>/03_scripts/intake_form.py" --project-dir "<target>"
```

- Click **Open `01_raw_video` Folder** (or drag & drop your recording directly in the form).
- Choose **Bahala Ka Na (Full Autopilot)** or customize Goal, Audio/VO, Captions, Pacing, Branding, and Privacy Blur notes.
- Click **Save & Start Editing** — saves `04_captions_and_plan/intake_config.json` and shuts down cleanly.

### 4. Analyze Raw Frames
Run the automated inspector to probe streams, detect audio/silence, and export pixel-grid keyframes (`05_working_files/inspect/`) for exact cut boundaries and privacy blur boxes:

```bash
python "<target>/03_scripts/analyze_video.py" --project-dir "<target>" --interval 2.0
```

### 5. Build & Render With `loom_engine.py`
Write a concise `<target>/03_scripts/build_demo.py` defining your `ChapterSpec`, `BeatSpec`, `MicroClip`, `BlurBox`, `IntroSpec`, and `OutroSpec`, then run:

```bash
# Stage A: Preview QA (generates VO/captions + 1-frame PNGs for every blur & scene)
python "<target>/03_scripts/build_demo.py" --preview-qa

# Stage B: Full 1080p30 Render + automated ffprobe / ebur128 / every-2s contact-sheet audit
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
