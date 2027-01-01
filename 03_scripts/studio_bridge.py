#!/usr/bin/env python3
"""
GlennBot Loom Studio — Live Progress, Log & Delivery Bridge (Zero Dependencies)
===============================================================================
Shared state + append-only event log writer used by:
- studio_app.py (reads state & streams logs + final video to the browser)
- analyze_video.py & loom_engine.py (automatically push live progress & logs)
- Antigravity CLI (pushes high-level milestones and publishes final output)

Files written inside <project_dir>/05_working_files/:
- studio_state.json   : Current phase, stage, progress (0..100), status & final output metadata
- studio_events.jsonl : Timestamped color-coded log lines for the browser console

CLI Examples:
  python studio_bridge.py --project-dir "<P>" --stage analyze --progress 20 --log "Inspecting raw frames..."
  python studio_bridge.py --project-dir "<P>" --stage preview_qa --progress 60 --level success --log "All blurs verified"
  python studio_bridge.py --project-dir "<P>" --publish --video "<P>/06_final_output/Demo.mp4" --loudness "-14.1 LUFS"
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

STAGES = [
    ("intake", "Setup & Intake"),
    ("analyze", "Analyze Raw Video"),
    ("storyboard", "Voiceover & Captions"),
    ("preview_qa", "Preview QA & Blurs"),
    ("render", "Render 1080p30"),
    ("audit", "Final Audit & Ready"),
]


def _now_hms() -> str:
    return datetime.now().strftime("%H:%M:%S")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _atomic_write_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(tmp, path)


class StudioLogger:
    """Thread/process-safe state & log emitter for GlennBot Loom Studio."""

    def __init__(self, project_dir: Path, source: str = "Antigravity"):
        self.project_dir = Path(project_dir).resolve()
        self.source = source
        self.working_dir = self.project_dir / "05_working_files"
        self.state_path = self.working_dir / "studio_state.json"
        self.events_path = self.working_dir / "studio_events.jsonl"

    def read_state(self) -> Dict[str, Any]:
        if self.state_path.exists():
            try:
                return json.loads(self.state_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {
            "project_dir": str(self.project_dir),
            "project_name": self.project_dir.name,
            "phase": "intake",
            "stage": "intake",
            "progress": 0,
            "status_text": "Waiting for project setup & intake submission...",
            "updated_at": _now_iso(),
            "output": None,
        }

    def update_state(
        self,
        *,
        phase: Optional[str] = None,
        stage: Optional[str] = None,
        progress: Optional[int] = None,
        status_text: Optional[str] = None,
        output: Optional[Dict[str, Any]] = None,
        sprite_request: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        state = self.read_state()
        state["project_dir"] = str(self.project_dir)
        state["project_name"] = self.project_dir.name
        if phase is not None:
            state["phase"] = phase
        if stage is not None:
            state["stage"] = stage
        if progress is not None:
            state["progress"] = max(0, min(100, int(progress)))
        if status_text is not None:
            state["status_text"] = status_text
        if output is not None:
            state["output"] = output
        if sprite_request is not None:
            state["sprite_request"] = sprite_request
        state["updated_at"] = _now_iso()
        _atomic_write_json(self.state_path, state)
        return state

    def request_sprite_sheet(
        self,
        *,
        project_title: str,
        slots: List[Dict[str, str]],
        prompt_text: str,
        cols: int = 3,
        rows: int = 2,
    ) -> Dict[str, Any]:
        """Publish a tailored Gemini 3D Sprite Sheet prompt into Tab 2 of GlennBot Loom Studio."""
        st = self.read_state()
        prev = st.get("sprite_request") or {}
        req_id = int(prev.get("req_id", 0)) + 1
        req = {
            "req_id": req_id,
            "status": "waiting",  # waiting -> sliced -> approved | skipped
            "project_title": project_title,
            "cols": int(cols),
            "rows": int(rows),
            "slots": slots,
            "prompt_text": prompt_text,
            "sensitivity": 50,
            "bg_mode": "",
            "source_sheet": "",
            "icons": [],
            "requested_at": _now_iso(),
        }
        self.update_state(
            phase="running",
            stage="storyboard",
            progress=32,
            status_text="Gemini 3D Sprite Prompt ready! Copy from Tab 2, paste in Gemini & drop the generated image (or click Skip).",
            sprite_request=req,
        )
        self.log(
            f"Published Gemini 3D Sprite Sheet prompt #{req_id} ({len(slots)} custom icons). Waiting for upload or Skip in Studio UI...",
            level="agent",
        )
        return req

    def log(self, msg: str, level: str = "info", source: Optional[str] = None) -> Dict[str, Any]:
        self.working_dir.mkdir(parents=True, exist_ok=True)
        entry = {
            "ts": _now_hms(),
            "level": level,
            "source": source or self.source,
            "msg": str(msg),
        }
        with open(self.events_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    def set_stage(self, stage: str, progress: int, status_text: str, level: str = "info") -> None:
        phase = "completed" if stage == "completed" else ("intake" if stage == "intake" else "running")
        self.update_state(phase=phase, stage=stage, progress=progress, status_text=status_text)
        self.log(status_text, level=level)

    def publish_output(
        self,
        video_path: Path,
        *,
        srt_path: Optional[Path] = None,
        thumbnail_path: Optional[Path] = None,
        duration_str: Optional[str] = None,
        resolution: Optional[str] = None,
        loudness: Optional[str] = None,
    ) -> Dict[str, Any]:
        vp = Path(video_path).resolve()
        out_dir = vp.parent
        size_mb = round(vp.stat().st_size / (1024 * 1024), 2) if vp.exists() else 0.0

        # Auto-probe duration/resolution via ffprobe if omitted
        if vp.exists() and (not duration_str or not resolution):
            try:
                pr = subprocess.run(
                    ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(vp)],
                    capture_output=True, text=True, check=True,
                )
                info = json.loads(pr.stdout)
                v = next((s for s in info["streams"] if s.get("codec_type") == "video"), None)
                dur = float(info["format"].get("duration", 0.0))
                if not duration_str and dur > 0:
                    duration_str = f"{int(dur // 60):02d}:{dur % 60:05.2f}"
                if not resolution and v is not None:
                    fps_raw = str(v.get("r_frame_rate", "30/1")).split("/")
                    fps_val = round(float(fps_raw[0]) / float(fps_raw[1])) if len(fps_raw) == 2 and float(fps_raw[1]) else 30
                    resolution = f"{v['width']}x{v['height']} @ {fps_val}fps"
            except Exception:
                pass

        if srt_path is None:
            cand_srt = vp.with_suffix(".srt")
            if cand_srt.exists():
                srt_path = cand_srt
        if thumbnail_path is None:
            cand_thumb = out_dir / "thumbnail.png"
            if cand_thumb.exists():
                thumbnail_path = cand_thumb

        out_meta = {
            "video_path": str(vp),
            "video_name": vp.name,
            "output_dir": str(out_dir),
            "srt_path": str(srt_path.resolve()) if (srt_path and Path(srt_path).exists()) else None,
            "thumbnail_path": str(thumbnail_path.resolve()) if (thumbnail_path and Path(thumbnail_path).exists()) else None,
            "duration_str": duration_str or "—",
            "resolution": resolution or "1920x1080 @ 30fps",
            "size_mb": size_mb,
            "loudness": loudness or "-14.0 LUFS",
            "published_at": _now_iso(),
        }
        self.update_state(
            phase="completed",
            stage="audit",
            progress=100,
            status_text=f"Render complete & audited: {vp.name} ({size_mb:.2f} MB)",
            output=out_meta,
        )
        self.log(f"Published final video -> {vp.name} ({size_mb:.2f} MB, {out_meta['duration_str']}, {out_meta['loudness']})", level="success")
        return out_meta

    def read_events(self, since: int = 0) -> List[Dict[str, Any]]:
        if not self.events_path.exists():
            return []
        out: List[Dict[str, Any]] = []
        try:
            with open(self.events_path, "r", encoding="utf-8") as f:
                for idx, line in enumerate(f):
                    if idx < since:
                        continue
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        item = json.loads(line)
                        item["idx"] = idx
                        out.append(item)
                    except Exception:
                        continue
        except Exception:
            pass
        return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Push live stage/log/publish updates to GlennBot Loom Studio.")
    parser.add_argument("--project-dir", required=True, help="Local Loom video project root folder.")
    parser.add_argument("--source", default="Antigravity", help="Log source label (default: Antigravity).")
    parser.add_argument("--level", default="info", choices=["info", "success", "warn", "error", "agent"], help="Log severity.")
    parser.add_argument("--stage", default=None, choices=["intake", "analyze", "storyboard", "preview_qa", "render", "audit", "completed"])
    parser.add_argument("--progress", type=int, default=None, help="Overall progress percentage (0-100).")
    parser.add_argument("--status", default=None, help="Short status text displayed in progress bar.")
    parser.add_argument("--log", default=None, help="Log message to append to live console.")
    parser.add_argument("--error", default=None, help="Mark pipeline in error state with message.")
    parser.add_argument("--publish", action="store_true", help="Publish final rendered video to Tab 3 player.")
    parser.add_argument("--video", default=None, help="Path to final .mp4 (for --publish).")
    parser.add_argument("--srt", default=None, help="Optional path to .srt (for --publish).")
    parser.add_argument("--thumb", default=None, help="Optional path to thumbnail.png (for --publish).")
    parser.add_argument("--duration", default=None, help="Duration label (e.g. 01:44.05).")
    parser.add_argument("--resolution", default=None, help="Resolution label (e.g. 1920x1080 @ 30fps).")
    parser.add_argument("--loudness", default=None, help="Loudness label (e.g. -14.1 LUFS).")
    parser.add_argument("--request-sprites", default=None, help="Path to JSON file with 3D icon slots to publish Gemini prompt into Studio Tab 2.")
    parser.add_argument("--project-title", default="AI Automation Demo", help="Video title embedded in generated Gemini sprite prompt.")
    parser.add_argument("--cols", type=int, default=3, help="Sprite grid columns (default 3).")
    parser.add_argument("--rows", type=int, default=2, help="Sprite grid rows (default 2).")
    args = parser.parse_args()

    logger = StudioLogger(Path(args.project_dir), source=args.source)

    if args.request_sprites:
        from sprite_slicer import generate_gemini_sprite_prompt

        slots_data = json.loads(Path(args.request_sprites).read_text(encoding="utf-8"))
        prompt_text = generate_gemini_sprite_prompt(slots_data, project_title=args.project_title, cols=args.cols, rows=args.rows)
        req = logger.request_sprite_sheet(
            project_title=args.project_title,
            slots=slots_data,
            prompt_text=prompt_text,
            cols=args.cols,
            rows=args.rows,
        )
        print(f"SPRITE_REQ_ID: {req['req_id']}", flush=True)
        return 0

    if args.error:
        logger.update_state(phase="error", status_text=args.error)
        logger.log(args.error, level="error")
        return 0

    if args.publish:
        if not args.video:
            raise SystemExit("--publish requires --video <path/to/final.mp4>")
        logger.publish_output(
            Path(args.video),
            srt_path=Path(args.srt) if args.srt else None,
            thumbnail_path=Path(args.thumb) if args.thumb else None,
            duration_str=args.duration,
            resolution=args.resolution,
            loudness=args.loudness,
        )
        return 0

    if args.stage is not None or args.progress is not None or args.status is not None:
        phase = "completed" if args.stage == "completed" else ("intake" if args.stage == "intake" else "running")
        logger.update_state(phase=phase, stage=args.stage, progress=args.progress, status_text=args.status or args.log)

    if args.log:
        logger.log(args.log, level=args.level)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
