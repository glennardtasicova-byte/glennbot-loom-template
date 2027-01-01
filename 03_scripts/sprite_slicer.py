#!/usr/bin/env python3
"""
GlennBot Automations — Zero-API Gemini 3D Sprite Sheet Prompt & Auto-Slicer (`sprite_slicer.py`)
================================================================================================
100% Free Local Open-Source Pipeline (OpenCV + NumPy + Pillow — ZERO paid APIs!).

Workflow:
1. Antigravity analyzes a raw Loom video and picks 6 tailored 3D icon slots for that video.
2. `generate_gemini_sprite_prompt(...)` builds a copy-ready prompt for free Gemini web
   (gemini.google.com) to generate ONE single 16:9 3x2 grid sprite sheet of matching 3D glossy
   icons on a pure pitch-black `#000000` background (zero text, zero grid lines).
3. User pastes the prompt in Gemini, downloads the single image, and drops it into the
   GlennBot Loom Studio HTML UI.
4. `slice_sprite_sheet(...)` automatically:
   - Auto-detects background color (pure black, dark navy, white, or chroma green/magenta)
   - Snaps grid cut lines to minimum-energy empty gutters so icons are never clipped
   - Extracts clean RGBA transparency via 4-border flood-fill (preserving dark glass interiors!)
     plus soft anti-aliased edge feathering and neon glow halo preservation
   - Centers each trimmed 3D icon cleanly into a uniform 512x512 RGBA PNG sticker
   - Writes `02_brand_assets/ai_sprites/sprites_manifest.json`
"""

from __future__ import annotations

import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

DEFAULT_SLOTS_GENERIC: List[Dict[str, str]] = [
    {"key": "channel_1", "label": "Primary App / Hub", "desc": "glossy 3D obsidian glass control hub cube with glowing electric cyan circuit lines"},
    {"key": "channel_2", "label": "Messaging / Input", "desc": "glossy 3D translucent electric cyan chat bubble with neon blue lightning spark"},
    {"key": "channel_3", "label": "Automation Trigger", "desc": "glossy 3D glowing neon cyan lightning bolt inside a dark glass hexagonal node"},
    {"key": "ai_core", "label": "AI Intelligence", "desc": "glowing 3D futuristic holographic AI neural brain core with cyan crystal facets"},
    {"key": "data_sync", "label": "Database / Sheet", "desc": "glossy 3D isometric emerald green glass spreadsheet grid cube with luminous cells"},
    {"key": "verified", "label": "Verified Live", "desc": "glossy 3D emerald green glass shield emblem with glowing white checkmark"},
]


def generate_gemini_sprite_prompt(
    slots: List[Dict[str, str]],
    project_title: str = "AI Automation Demo",
    cols: int = 3,
    rows: int = 2,
) -> str:
    """
    Generate a strict, copy-paste-ready Gemini image prompt for ONE 16:9 sprite sheet
    containing `cols * rows` consistent 3D glossy SaaS motion-graphics icons.
    """
    total = cols * rows
    padded = list(slots[:total])
    while len(padded) < total:
        padded.append(DEFAULT_SLOTS_GENERIC[len(padded) % len(DEFAULT_SLOTS_GENERIC)])

    row_names = ["Top Row", "Bottom Row"] if rows == 2 else [f"Row {r + 1}" for r in range(rows)]
    col_names = ["Left", "Center", "Right"] if cols == 3 else (["Left", "Right"] if cols == 2 else [f"Column {c + 1}" for c in range(cols)])

    slot_lines = []
    for idx, sl in enumerate(padded):
        r, c = divmod(idx, cols)
        pos_lbl = f"{row_names[r]} - {col_names[c]}"
        slot_lines.append(f"{idx + 1}. ({pos_lbl}) {sl.get('label', f'Icon {idx + 1}')}: {sl.get('desc', sl.get('label', '3D tech icon'))}")

    slots_block = "\n".join(slot_lines)
    return (
        f"Create ONE single 16:9 widescreen ultra-crisp 3D motion-graphics icon sprite sheet for a futuristic SaaS demo video ({project_title}).\n\n"
        f"LAYOUT (STRICT {cols}x{rows} GRID — {total} ISOLATED 3D ICONS TOTAL):\n"
        f"{slots_block}\n\n"
        f"ART STYLE (CONSISTENT ACROSS ALL {total} ICONS):\n"
        f"- High-end Cinema4D / Octane / Apple VisionOS glossy dark obsidian glass & translucent frosted crystal 3D icons.\n"
        f"- Vibrant electric cyan (#00F0FF) and emerald green (#10B981) neon rim lighting and internal glowing accents.\n"
        f"- Consistent subtle front-facing 3D isometric depth, crisp studio specular highlights, ultra-clean edges.\n\n"
        f"CRITICAL TECHNICAL RULES FOR AUTO-SLICING (DO NOT VIOLATE):\n"
        f"1. Background MUST be 100% PURE FLAT SOLID PITCH-BLACK (#000000) everywhere — NO background gradient, NO floor reflections, NO smoke, NO vignette, NO drop shadows bleeding to edges.\n"
        f"2. ABSOLUTELY ZERO text, ZERO letters, ZERO numbers, ZERO captions, ZERO labels anywhere in the image.\n"
        f"3. ABSOLUTELY ZERO grid lines, ZERO dividing lines, ZERO card frames, ZERO boxes around the icons.\n"
        f"4. Center each icon cleanly inside its invisible {cols}x{rows} grid cell with generous empty pitch-black margin separating every icon from its neighbors and from the outer image border."
    )


def _sample_border_bg(bgr: np.ndarray) -> Tuple[np.ndarray, float, str]:
    """Detect dominant background BGR color, luma, and mode ('dark' | 'light' | 'chroma')."""
    h, w = bgr.shape[:2]
    b = max(4, min(14, min(h, w) // 40))
    strips = np.concatenate([
        bgr[:b, :, :].reshape(-1, 3),
        bgr[-b:, :, :].reshape(-1, 3),
        bgr[:, :b, :].reshape(-1, 3),
        bgr[:, -b:, :].reshape(-1, 3),
    ], axis=0)
    bg_bgr = np.median(strips, axis=0).astype(np.float32)
    luma = float(0.114 * bg_bgr[0] + 0.587 * bg_bgr[1] + 0.299 * bg_bgr[2])
    sat = float(np.max(bg_bgr) - np.min(bg_bgr))
    if luma < 44.0 and sat < 35.0:
        mode = "dark"
    elif luma > 212.0 and sat < 35.0:
        mode = "light"
    else:
        mode = "chroma"
    return bg_bgr, luma, mode


def _find_gutter_cuts(fg_energy: np.ndarray, count: int) -> List[int]:
    """Snap grid cut coordinates to lowest-energy empty gutters around ideal splits."""
    length = len(fg_energy)
    cuts = [0]
    cell = length / float(count)
    # Smooth 1D energy profile to avoid snapping to a 1px crack inside an icon
    k = max(3, int(cell * 0.04) | 1)
    kernel = np.ones(k, dtype=np.float32) / k
    smooth = np.convolve(fg_energy.astype(np.float32), kernel, mode="same")

    for i in range(1, count):
        ideal = int(round(i * cell))
        win = max(6, int(round(cell * 0.14)))
        lo = max(cuts[-1] + int(cell * 0.45), ideal - win)
        hi = min(length - int(cell * 0.45), ideal + win)
        if hi > lo:
            # Slight tie-breaker favoring proximity to ideal grid center when gutter is completely flat zero
            xs = np.arange(lo, hi, dtype=np.float32)
            tie = ((xs - ideal) / max(1.0, float(win))) ** 2 * 1e-3
            best = lo + int(np.argmin(smooth[lo:hi] + tie))
            cuts.append(best)
        else:
            cuts.append(ideal)
    cuts.append(length)
    return cuts


def _extract_cell_rgba(
    cell_img: np.ndarray,
    bg_bgr: np.ndarray,
    bg_mode: str,
    sensitivity: int = 50,
    out_size: int = 512,
) -> np.ndarray:
    """
    Convert one raw sprite cell into a cleanly trimmed, centered, anti-aliased RGBA (BGRA uint8)
    icon sticker while preserving opaque dark-glass interiors and neon edge glow.
    """
    # If uploaded sheet ALREADY has real alpha transparency, honor it directly!
    if cell_img.ndim == 3 and cell_img.shape[2] == 4:
        alpha_ch = cell_img[:, :, 3]
        if int(np.min(alpha_ch)) < 15 and int(np.max(alpha_ch)) > 235:
            return _trim_and_center_bgra(cell_img, out_size=out_size)
        cell_bgr = cell_img[:, :, :3].copy()
    else:
        cell_bgr = cell_img.copy()

    h, w = cell_bgr.shape[:2]
    # Also estimate local cell border background so slight gradients across the sheet are handled cleanly
    b = max(3, min(10, min(h, w) // 25))
    local_strips = np.concatenate([
        cell_bgr[:b, :, :].reshape(-1, 3),
        cell_bgr[-b:, :, :].reshape(-1, 3),
        cell_bgr[:, :b, :].reshape(-1, 3),
        cell_bgr[:, -b:, :].reshape(-1, 3),
    ], axis=0)
    local_bg = np.median(local_strips, axis=0).astype(np.float32)
    # Blend global + local bg if local border is close to global bg
    if float(np.linalg.norm(local_bg - bg_bgr)) < 38.0:
        ref_bg = 0.5 * bg_bgr + 0.5 * local_bg
    else:
        ref_bg = bg_bgr

    # Per-pixel Euclidean color distance to background
    diff = cell_bgr.astype(np.float32) - ref_bg[None, None, :]
    dist = np.sqrt(np.sum(diff * diff, axis=2))

    # Sensitivity (0..100, default 50) -> bg distance threshold
    sens = max(0, min(100, int(sensitivity)))
    if bg_mode == "dark":
        # Lower sensitivity = keep more subtle dark glow; higher = cut closer to bright edge
        thresh = 16.0 + (sens / 100.0) * 44.0  # default 50 -> 38.0
    elif bg_mode == "light":
        thresh = 20.0 + (sens / 100.0) * 52.0  # default 50 -> 46.0
    else:
        thresh = 30.0 + (sens / 100.0) * 70.0  # default 50 -> 65.0

    bg_cand = (dist <= thresh).astype(np.uint8)

    # Border-connected flood fill: ONLY outer connected background becomes transparent!
    # Any dark glass interior completely surrounded by the icon's glowing shell stays 100% solid opaque!
    num_lbls, labels = cv2.connectedComponents(bg_cand, connectivity=4)
    border_labels = set(
        np.concatenate([
            labels[0, :], labels[-1, :], labels[:, 0], labels[:, -1],
        ]).tolist()
    )
    border_labels.discard(0)
    outer_bg = np.isin(labels, list(border_labels)) if border_labels else np.zeros((h, w), dtype=bool)
    fg_hard = (~outer_bg).astype(np.uint8)

    # Remove tiny stray noise specks (< 0.35% of cell area) from hard foreground
    n_fg, fg_lbls, fg_stats, _ = cv2.connectedComponentsWithStats(fg_hard, connectivity=8)
    min_area = max(16, int(h * w * 0.0035))
    clean_fg = np.zeros((h, w), dtype=np.uint8)
    for lid in range(1, n_fg):
        if fg_stats[lid, cv2.CC_STAT_AREA] >= min_area:
            clean_fg[fg_lbls == lid] = 1

    # Fallback if threshold ate the entire icon: retry with gentler threshold
    if int(clean_fg.sum()) < max(32, int(h * w * 0.005)):
        bg_cand2 = (dist <= max(10.0, thresh * 0.45)).astype(np.uint8)
        _, lbl2 = cv2.connectedComponents(bg_cand2, connectivity=4)
        b2 = set(np.concatenate([lbl2[0, :], lbl2[-1, :], lbl2[:, 0], lbl2[:, -1]]).tolist())
        b2.discard(0)
        clean_fg = (~np.isin(lbl2, list(b2))).astype(np.uint8)

    # Smooth anti-aliased alpha matte + glow preservation
    alpha_f = clean_fg.astype(np.float32)

    if bg_mode == "dark":
        # Recover silky translucent neon glow right outside the hard icon silhouette (up to 16px halo)
        dil = cv2.dilate(clean_fg, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25)))
        halo_zone = (dil > 0) & (clean_fg == 0)
        glow_a = np.clip((dist - max(6.0, thresh * 0.25)) / max(18.0, thresh * 1.15), 0.0, 1.0) ** 1.35
        alpha_f[halo_zone] = np.maximum(alpha_f[halo_zone], glow_a[halo_zone] * 0.88)
        # Soft feather along silhouette edge
        alpha_f = cv2.GaussianBlur(alpha_f, (0, 0), sigmaX=1.1, sigmaY=1.1)
        alpha_f = np.where(clean_fg > 0, np.maximum(alpha_f, 0.94), alpha_f)
        # Mild un-premultiplication in semi-transparent glow zone so neon colors stay vivid (not muddy gray)
        rgb_out = cell_bgr.astype(np.float32)
        semi = (alpha_f > 0.03) & (alpha_f < 0.92)
        if np.any(semi):
            a_safe = np.maximum(alpha_f[semi, None], 0.22)
            rgb_out[semi] = np.clip((rgb_out[semi] - ref_bg[None, :] * (1.0 - a_safe)) / a_safe, 0, 255)
    elif bg_mode == "light":
        # Slight 1px erode + soft feather to eliminate white fringe halos on dark studio canvas
        eroded = cv2.erode(clean_fg, np.ones((3, 3), np.uint8), iterations=1)
        alpha_f = cv2.GaussianBlur(eroded.astype(np.float32), (0, 0), sigmaX=1.0, sigmaY=1.0)
        rgb_out = cell_bgr.astype(np.float32)
        # Edge color decontamination away from white background
        semi = (alpha_f > 0.05) & (alpha_f < 0.95)
        if np.any(semi):
            a_safe = np.maximum(alpha_f[semi, None], 0.35)
            rgb_out[semi] = np.clip((rgb_out[semi] - ref_bg[None, :] * (1.0 - a_safe)) / a_safe, 0, 255)
    else:
        # Chroma-keyed solid background (e.g. green/magenta): clean spill suppression + soft edge
        eroded = cv2.erode(clean_fg, np.ones((3, 3), np.uint8), iterations=1)
        alpha_f = cv2.GaussianBlur(eroded.astype(np.float32), (0, 0), sigmaX=1.1, sigmaY=1.1)
        rgb_out = cell_bgr.astype(np.float32)
        # Despill dominant chroma channel on translucent edges
        dom_ch = int(np.argmax(ref_bg))
        other_chs = [c for c in (0, 1, 2) if c != dom_ch]
        edge_zone = (alpha_f > 0.02) & (alpha_f < 0.96)
        if np.any(edge_zone):
            cap_val = np.maximum(rgb_out[edge_zone, other_chs[0]], rgb_out[edge_zone, other_chs[1]])
            rgb_out[edge_zone, dom_ch] = np.minimum(rgb_out[edge_zone, dom_ch], cap_val * 1.08)

    alpha_u8 = np.clip(alpha_f * 255.0, 0, 255).astype(np.uint8)
    alpha_u8[alpha_u8 < 6] = 0
    bgra = np.concatenate([np.clip(rgb_out, 0, 255).astype(np.uint8), alpha_u8[:, :, None]], axis=2)
    return _trim_and_center_bgra(bgra, out_size=out_size)


def _trim_and_center_bgra(bgra: np.ndarray, out_size: int = 512, margin_frac: float = 0.09) -> np.ndarray:
    """Tightly crop transparent borders and center icon into a crisp uniform `out_size x out_size` RGBA PNG."""
    alpha = bgra[:, :, 3]
    # Use strong pixels (>= 28) to define bounding box so faint dust doesn't throw off centering
    mask = alpha >= 28
    if not np.any(mask):
        mask = alpha > 4
    if not np.any(mask):
        return np.zeros((out_size, out_size, 4), dtype=np.uint8)

    ys = np.where(np.any(mask, axis=1))[0]
    xs = np.where(np.any(mask, axis=0))[0]
    # Include soft glow padding around tight core box
    pad_px = 8
    y0 = max(0, int(ys[0]) - pad_px)
    y1 = min(bgra.shape[0], int(ys[-1]) + 1 + pad_px)
    x0 = max(0, int(xs[0]) - pad_px)
    x1 = min(bgra.shape[1], int(xs[-1]) + 1 + pad_px)
    crop = bgra[y0:y1, x0:x1]

    ch, cw = crop.shape[:2]
    max_dim = int(round(out_size * (1.0 - 2.0 * margin_frac)))
    scale = min(max_dim / max(1.0, float(cw)), max_dim / max(1.0, float(ch)))
    nw = max(1, int(round(cw * scale)))
    nh = max(1, int(round(ch * scale)))
    interp = cv2.INTER_AREA if scale < 1.0 else cv2.INTER_CUBIC
    resized = cv2.resize(crop, (nw, nh), interpolation=interp)

    canvas = np.zeros((out_size, out_size, 4), dtype=np.uint8)
    ox = (out_size - nw) // 2
    oy = (out_size - nh) // 2
    canvas[oy : oy + nh, ox : ox + nw] = resized
    return canvas


def slice_sprite_sheet(
    sheet_path: Path,
    out_dir: Path,
    slots: Optional[List[Dict[str, str]]] = None,
    cols: int = 3,
    rows: int = 2,
    sensitivity: int = 50,
    out_size: int = 512,
) -> Dict[str, Any]:
    """
    Slice ONE Gemini-generated sprite sheet into `cols * rows` crisp transparent 512x512 RGBA PNGs.
    Returns manifest dictionary and writes `sprites_manifest.json` into `out_dir`.
    """
    sheet_p = Path(sheet_path).resolve()
    if not sheet_p.is_file():
        raise FileNotFoundError(f"Sprite sheet image not found: {sheet_p}")

    img = cv2.imread(str(sheet_p), cv2.IMREAD_UNCHANGED)
    if img is None:
        raise RuntimeError(f"Could not decode image: {sheet_p}")

    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    bgr = img[:, :, :3]
    bg_bgr, bg_luma, bg_mode = _sample_border_bg(bgr)

    # Build foreground energy map for smart gutter snapping
    diff = bgr.astype(np.float32) - bg_bgr[None, None, :]
    dist = np.sqrt(np.sum(diff * diff, axis=2))
    fg_bin = (dist > 28.0).astype(np.float32)
    col_cuts = _find_gutter_cuts(fg_bin.mean(axis=0), cols)
    row_cuts = _find_gutter_cuts(fg_bin.mean(axis=1), rows)

    total = cols * rows
    use_slots = list((slots or DEFAULT_SLOTS_GENERIC)[:total])
    while len(use_slots) < total:
        use_slots.append({"key": f"icon_{len(use_slots) + 1:02d}", "label": f"Icon {len(use_slots) + 1}"})

    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    for old_png in out_dir.glob("sprite_*.png"):
        old_png.unlink(missing_ok=True)

    items: List[Dict[str, Any]] = []
    for idx in range(total):
        r, c = divmod(idx, cols)
        y0, y1 = row_cuts[r], row_cuts[r + 1]
        x0, x1 = col_cuts[c], col_cuts[c + 1]
        cell = img[y0:y1, x0:x1]
        bgra = _extract_cell_rgba(cell, bg_bgr, bg_mode, sensitivity=sensitivity, out_size=out_size)

        sl = use_slots[idx]
        safe_key = "".join(ch if (ch.isalnum() or ch in ("_", "-")) else "_" for ch in str(sl.get("key", f"icon_{idx + 1:02d}")).lower()).strip("_") or f"icon_{idx + 1:02d}"
        fname = f"sprite_{idx + 1:02d}_{safe_key}.png"
        fpath = out_dir / fname
        cv2.imwrite(str(fpath), bgra)

        opaque_ratio = float(np.mean(bgra[:, :, 3] > 24))
        items.append({
            "index": idx + 1,
            "key": safe_key,
            "label": str(sl.get("label", safe_key)),
            "filename": fname,
            "path": str(fpath),
            "opaque_pct": round(opaque_ratio * 100.0, 1),
        })

    manifest = {
        "source_sheet": str(sheet_p),
        "cols": cols,
        "rows": rows,
        "bg_mode": bg_mode,
        "bg_luma": round(bg_luma, 1),
        "sensitivity": int(sensitivity),
        "out_size": int(out_size),
        "sliced_at": datetime.now(timezone.utc).isoformat(),
        "icons": items,
    }
    (out_dir / "sprites_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def load_project_sprites(project_dir: Path) -> Dict[str, Path]:
    """
    Convenience loader for `build_demo.py`: returns `{key: Path(...)}` for all sliced
    transparent 3D icons inside `<project_dir>/02_brand_assets/ai_sprites/`, or `{}` if none.
    """
    manifest_p = Path(project_dir) / "02_brand_assets" / "ai_sprites" / "sprites_manifest.json"
    if not manifest_p.is_file():
        return {}
    try:
        data = json.loads(manifest_p.read_text(encoding="utf-8"))
    except Exception:
        return {}
    out: Dict[str, Path] = {}
    for item in data.get("icons", []):
        k = str(item.get("key", "")).strip()
        p = Path(item.get("path", ""))
        if not p.is_file():
            p = manifest_p.parent / str(item.get("filename", ""))
        if k and p.is_file():
            out[k] = p
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Auto-slice a Gemini 3D icon sprite sheet into transparent RGBA PNGs.")
    parser.add_argument("--sheet", required=True, help="Path to uploaded Gemini sprite sheet PNG/JPG.")
    parser.add_argument("--out-dir", required=True, help="Output directory for sliced RGBA PNGs.")
    parser.add_argument("--cols", type=int, default=3)
    parser.add_argument("--rows", type=int, default=2)
    parser.add_argument("--sensitivity", type=int, default=50, help="Background removal sensitivity (0..100).")
    parser.add_argument("--slots-json", default=None, help="Optional JSON file listing slot keys & labels.")
    args = parser.parse_args()

    slots = None
    if args.slots_json:
        slots = json.loads(Path(args.slots_json).read_text(encoding="utf-8"))

    manifest = slice_sprite_sheet(
        Path(args.sheet), Path(args.out_dir),
        slots=slots, cols=args.cols, rows=args.rows, sensitivity=args.sensitivity,
    )
    print(f"Sliced {len(manifest['icons'])} transparent 3D sprites ({manifest['bg_mode']} bg, sens={manifest['sensitivity']}) -> {args.out_dir}")
    for ic in manifest["icons"]:
        print(f"  [{ic['index']}] {ic['key']}: {ic['filename']} (coverage={ic['opaque_pct']}%)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
