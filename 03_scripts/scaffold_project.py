#!/usr/bin/env python3
"""
Scaffold a clean, separate local Loom video workspace from glennbot-loom-template.

Enforces clean separation:
- Never copies .git/ into the target video workspace.
- Refuses to scaffold inside the GitHub template repository itself so raw videos
  and rendered outputs always stay in a separate local directory.

Usage:
  python 03_scripts/scaffold_project.py --target "/path/to/separate/My_Loom_Demo"
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path
from urllib.parse import quote

FIXED_FOLDERS = [
    "01_raw_video",
    "02_brand_assets",
    "03_scripts",
    "04_captions_and_plan",
    "05_working_files",
    "06_final_output",
]

SCRIPTS_TO_COPY = [
    "studio_bridge.py",
    "studio_app.py",
    "sprite_slicer.py",
    "motion_fx.py",
    "svg_motion.py",
    "intake_form.py",
    "analyze_video.py",
    "loom_engine.py",
]


def to_file_uri(path: Path) -> str:
    posix = path.resolve().as_posix()
    if not posix.startswith("/"):
        posix = "/" + posix
    return "file://" + quote(posix, safe="/:")


def scaffold_workspace(target_dir: Path, template_root: Path, overwrite_scripts: bool = False) -> Path:
    target = target_dir.resolve()
    tpl = template_root.resolve()

    if target == tpl or tpl in target.parents:
        raise ValueError(
            f"Target workspace '{target}' is inside the GitHub template repository '{tpl}'. "
            "Always choose a SEPARATE local folder outside the GitHub repo for raw videos."
        )

    for folder in FIXED_FOLDERS:
        (target / folder).mkdir(parents=True, exist_ok=True)

    # Copy bundled brand assets (Profile Picture & Cover Photo)
    src_assets = tpl / "02_brand_assets"
    dst_assets = target / "02_brand_assets"
    copied_assets = []
    if src_assets.exists():
        for item in sorted(src_assets.iterdir()):
            if item.is_file() and item.name != ".gitkeep":
                dst = dst_assets / item.name
                if not dst.exists():
                    shutil.copy2(item, dst)
                copied_assets.append(dst.name)

    # Copy reusable scripts (never copies .git or scaffold_project.py)
    src_scripts = tpl / "03_scripts"
    dst_scripts = target / "03_scripts"
    copied_scripts = []
    for script_name in SCRIPTS_TO_COPY:
        s_file = src_scripts / script_name
        d_file = dst_scripts / script_name
        if s_file.exists() and (overwrite_scripts or not d_file.exists()):
            shutil.copy2(s_file, d_file)
            copied_scripts.append(script_name)

    raw_dir = target / "01_raw_video"
    print(f"Scaffolded clean Loom workspace -> {target}")
    print(f"  Fixed folders : {', '.join(FIXED_FOLDERS)}")
    print(f"  Brand assets  : {', '.join(copied_assets) if copied_assets else '(none found)'}")
    print(f"  Scripts copied: {', '.join(copied_scripts) if copied_scripts else '(already present)'}")
    print(f"  Raw video drop: {raw_dir}")
    print(f"  Clickable link: {to_file_uri(raw_dir)}")
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description="Scaffold a separate local Loom video project workspace.")
    parser.add_argument("--target", required=True, help="Separate local folder path for the new video project.")
    parser.add_argument(
        "--overwrite-scripts",
        action="store_true",
        help="Overwrite analyze_video.py / loom_engine.py if already present in target.",
    )
    args = parser.parse_args()

    template_root = Path(__file__).resolve().parent.parent
    try:
        scaffold_workspace(Path(args.target), template_root, overwrite_scripts=args.overwrite_scripts)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
