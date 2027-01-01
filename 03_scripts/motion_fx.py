#!/usr/bin/env python3
"""
GlennBot Automations — 100% Local Zero-API Motion Graphics Engine (`motion_fx.py`)
==================================================================================
Pure Python + NumPy + OpenCV + Pillow — ZERO third-party API keys, ZERO paid services.

Provides buttery-smooth SaaS / Screen Studio-style motion graphics primitives:
1. Spring & Cubic-Bezier Easing (`ease_out_expo`, `ease_out_back`, `ease_spring`)
2. Source-to-Viewport Motion Tracking (`project_src_point`, `project_src_rect`) so
   focus boxes, click ripples, and callout pointers stay locked to exact UI elements
   even while smooth sub-pixel camera zooms are active!
3. Animated Spotlight Dimmer + Progressive Stroke Focus Box (`FocusBoxSpec`)
4. Expanding Concentric Click Ripples (`ClickRippleSpec`)
5. Spring-Pop Floating Callout Badges with Animated Pointer Lines (`CalloutBadgeSpec`)
6. Subtle 3D Perspective Tilt-In / Floating Device Frame (`apply_3d_perspective_tilt`)
7. Kinetic Ambient Particle Field & Diagonal Cyan Light-Sheen Sweep (Intro / Outro)
8. Real-Time Audio-Reactive Voice Waveform Visualizer (`AudioEnvelope` + `render_audio_waveform`)
"""

from __future__ import annotations

import math
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# Brand Colors (RGB)
NAVY_CANVAS = (5, 11, 20)     # #050B14
SLATE_GLASS = (11, 19, 36)    # #0B1324
CYAN = (0, 240, 255)          # #00F0FF
EMERALD = (16, 185, 129)      # #10B981
AMBER = (245, 158, 11)        # #F59E0B
WHITE = (248, 250, 252)       # #F8FAFC
SUB_LIGHT = (203, 213, 225)   # #CBD5E1


# ==============================================================================
# 1. PRECISION EASING FUNCTIONS (SMOOTH SPRING & BEZIER PHYSICS)
# ==============================================================================

def clamp01(u: float) -> float:
    return 0.0 if u <= 0.0 else (1.0 if u >= 1.0 else u)


def ease_cosine(u: float) -> float:
    u = clamp01(u)
    return 0.5 - 0.5 * math.cos(math.pi * u)


def ease_smootherstep(u: float) -> float:
    """C2-continuous Perlin Smootherstep (6u^5 - 15u^4 + 10u^3): zero velocity AND zero acceleration kick at ends."""
    u = clamp01(u)
    return u * u * u * (u * (u * 6.0 - 15.0) + 10.0)


def ease_out_cubic(u: float) -> float:
    u = clamp01(u)
    return 1.0 - (1.0 - u) ** 3


def ease_out_expo(u: float) -> float:
    u = clamp01(u)
    return 1.0 if u >= 1.0 else (1.0 - 2.0 ** (-10.0 * u))


def ease_out_back(u: float, overshoot: float = 1.35) -> float:
    """Crisp Screen Studio spring-pop curve with subtle overshoot."""
    u = clamp01(u)
    c3 = overshoot + 1.0
    return 1.0 + c3 * ((u - 1.0) ** 3) + overshoot * ((u - 1.0) ** 2)


def ease_in_out_quint(u: float) -> float:
    u = clamp01(u)
    return 16 * (u ** 5) if u < 0.5 else 1 - ((-2 * u + 2) ** 5) / 2


# ==============================================================================
# 2. MOTION GRAPHICS DATA SPECIFICATIONS
# ==============================================================================

@dataclass
class FocusBoxSpec:
    """
    Animated glowing focus rectangle + optional surrounding spotlight dimmer.
    Coordinates `(x, y, w, h)` are in ORIGINAL source video pixels and are
    automatically motion-tracked through the current crop & zoom transform!
    """
    x: int
    y: int
    w: int
    h: int
    start_u: float = 0.12
    end_u: float = 0.90
    color_rgb: Tuple[int, int, int] = CYAN
    dim_alpha: float = 0.28       # Subtle spotlight dimming outside the focus box (0.0 = no dim)
    radius: int = 12
    thickness: int = 3
    label: Optional[str] = None   # Optional crisp top-left micro-tag above focus box


@dataclass
class ClickRippleSpec:
    """Expanding neon click ripple locked to `(x, y)` in ORIGINAL source pixels."""
    x: int
    y: int
    trigger_u: float = 0.45
    duration_u: float = 0.28
    color_rgb: Tuple[int, int, int] = CYAN
    max_radius: int = 58


@dataclass
class CalloutBadgeSpec:
    """
    Spring-pop floating glass callout badge with animated leader line pointing
    to `(target_x, target_y)` in ORIGINAL source pixels.
    `offset_dx`, `offset_dy` shift the badge center in output 1920x1080 pixels.
    """
    target_x: int
    target_y: int
    title: str
    subtitle: Optional[str] = None
    offset_dx: int = 180
    offset_dy: int = -110
    start_u: float = 0.18
    end_u: float = 0.88
    color_rgb: Tuple[int, int, int] = EMERALD


@dataclass
class Tilt3DSpec:
    """Subtle Screen Studio 3D perspective tilt on the rounded studio viewport."""
    max_yaw_deg: float = 2.6      # Gentle Y-axis horizontal perspective angle
    max_pitch_deg: float = 1.1    # Subtle X-axis vertical perspective angle
    mode: str = "auto_follow"     # "auto_follow" | "enter_settle" | "off"


@dataclass
class SpritePopupSpec:
    """
    Floating, spring-popping 3D Gemini transparent PNG sticker composited directly
    over any screen-demo clip with neon glow halo, levitation bob, and optional label pill.
    - Set `anchor="top_left" | "bottom_right" | "top_right"` OR set `target_x, target_y` (source pixels)
      with `offset_dx, offset_dy` to motion-track a UI element!
    """
    sprite_path: Optional[Path]
    label: Optional[str] = None
    size: int = 122
    anchor: Optional[str] = None  # None -> use target_x/target_y; else "top_left" | "bottom_right" | "bottom_left"
    target_x: int = 640
    target_y: int = 360
    offset_dx: int = 160
    offset_dy: int = -120
    start_u: float = 0.14
    end_u: float = 0.90
    color_rgb: Tuple[int, int, int] = CYAN


# ==============================================================================
# 3. SOURCE-TO-VIEWPORT MOTION-TRACKING PROJECTION
# ==============================================================================

def project_src_point(
    src_x: float,
    src_y: float,
    *,
    crop_x: int,
    crop_y: int,
    crop_w: int,
    crop_h: int,
    zoom: float,
    fx: float,
    fy: float,
    box_x: int,
    box_y: int,
    box_w: int,
    box_h: int,
) -> Tuple[float, float]:
    """
    Map an original raw-video pixel `(src_x, src_y)` into 1920x1080 viewport space using
    the exact C-infinity fixed-point zoom transform (`vx0 = (crop_w - view_w) * fx`).
    Zero boundary-clamp discontinuities across the entire zoom/pan curve!
    """
    z = max(1.0, zoom)
    view_w = crop_w / z
    view_h = crop_h / z
    vx0 = (crop_w - view_w) * clamp01(fx)
    vy0 = (crop_h - view_h) * clamp01(fy)
    cx = src_x - crop_x
    cy = src_y - crop_y
    ox = box_x + (cx - vx0) * (box_w / view_w)
    oy = box_y + (cy - vy0) * (box_h / view_h)
    return ox, oy


def project_src_rect(
    x: int,
    y: int,
    w: int,
    h: int,
    **proj_kwargs,
) -> Tuple[float, float, float, float]:
    x0, y0 = project_src_point(x, y, **proj_kwargs)
    x1, y1 = project_src_point(x + w, y + h, **proj_kwargs)
    return x0, y0, max(2.0, x1 - x0), max(2.0, y1 - y0)


# ==============================================================================
# 4. FAST ALPHA BLIT & SOFT COMPOSITING HELPERS
# ==============================================================================

def _alpha_blit_pil(dst_bgr: np.ndarray, overlay_pil: Image.Image, x: int = 0, y: int = 0, opacity: float = 1.0) -> None:
    if opacity <= 0.002:
        return
    arr = np.array(overlay_pil.convert("RGBA"))
    H, W = dst_bgr.shape[:2]
    sh, sw = arr.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(W, x + sw), min(H, y + sh)
    if x1 <= x0 or y1 <= y0:
        return
    sx0, sy0 = x0 - x, y0 - y
    sub = arr[sy0 : sy0 + (y1 - y0), sx0 : sx0 + (x1 - x0)]
    a = (sub[:, :, 3:4].astype(np.float32) / 255.0) * opacity
    bgr = sub[:, :, [2, 1, 0]].astype(np.float32)
    roi = dst_bgr[y0:y1, x0:x1].astype(np.float32)
    dst_bgr[y0:y1, x0:x1] = np.clip(roi * (1.0 - a) + bgr * a, 0, 255).astype(np.uint8)


# ==============================================================================
# 5. KINETIC AMBIENT PARTICLES & DIAGONAL CYAN LIGHT-SHEEN SWEEP
# ==============================================================================

class AmbientParticleField:
    """Deterministic, silky-smooth floating bokeh particles for Intro & Outro cards."""

    def __init__(self, width: int = 1920, height: int = 1080, count: int = 30, seed: int = 404):
        rng = np.random.default_rng(seed)
        self.w = width
        self.h = height
        self.x0 = rng.uniform(0.04, 0.96, size=count) * width
        self.y0 = rng.uniform(0.05, 0.95, size=count) * height
        self.speed_y = rng.uniform(14.0, 38.0, size=count)
        self.sway_amp = rng.uniform(8.0, 26.0, size=count)
        self.sway_freq = rng.uniform(0.35, 0.95, size=count)
        self.phase = rng.uniform(0.0, 2 * math.pi, size=count)
        self.radius = rng.uniform(2.0, 5.2, size=count)
        self.base_alpha = rng.uniform(0.16, 0.44, size=count)
        self.is_emerald = rng.random(size=count) < 0.30

    def render_onto(self, frame_bgr: np.ndarray, t: float, intensity: float = 1.0) -> None:
        if intensity <= 0.01:
            return
        H, W = frame_bgr.shape[:2]
        # Render into a compact additive glow buffer at 1/2 resolution for speed + natural silky bloom
        sw, sh = W // 2, H // 2
        glow = np.zeros((sh, sw, 3), dtype=np.float32)

        for i in range(len(self.x0)):
            px = (self.x0[i] + math.sin(t * self.sway_freq[i] + self.phase[i]) * self.sway_amp[i]) * 0.5
            py = ((self.y0[i] - t * self.speed_y[i]) % H) * 0.5
            twinkle = 0.65 + 0.35 * math.sin(t * 2.1 + self.phase[i] * 2.0)
            alpha = self.base_alpha[i] * twinkle * intensity
            col_bgr = (129, 185, 16) if self.is_emerald[i] else (255, 240, 0)
            r = max(1, int(round(self.radius[i] * 0.65)))
            ix, iy = int(round(px)), int(round(py))
            if 0 <= ix < sw and 0 <= iy < sh:
                cv2.circle(glow, (ix, iy), r, (col_bgr[0] * alpha, col_bgr[1] * alpha, col_bgr[2] * alpha), -1, cv2.LINE_AA)

        glow_blur = cv2.GaussianBlur(glow, (0, 0), sigmaX=4.5, sigmaY=4.5)
        combined = cv2.resize(glow * 0.7 + glow_blur * 1.15, (W, H), interpolation=cv2.INTER_LINEAR)
        np.clip(frame_bgr.astype(np.float32) + combined, 0, 255, out=combined)
        frame_bgr[:] = combined.astype(np.uint8)


def apply_sheen_sweep(
    frame_bgr: np.ndarray,
    cx: int,
    cy: int,
    w: int,
    h: int,
    u: float,
    color_bgr: Tuple[int, int, int] = (255, 245, 140),
    strength: float = 0.24,
) -> None:
    """Apply a crisp diagonal cyan/white light-sheen glide across a logo badge or CTA pill."""
    if u <= 0.0 or u >= 1.0 or strength <= 0.005:
        return
    H, W = frame_bgr.shape[:2]
    x0, y0 = max(0, cx - w // 2), max(0, cy - h // 2)
    x1, y1 = min(W, cx + w // 2), min(H, cy + h // 2)
    if x1 <= x0 + 4 or y1 <= y0 + 4:
        return
    rw, rh = x1 - x0, y1 - y0
    yy, xx = np.mgrid[0:rh, 0:rw].astype(np.float32)
    # Elliptical soft clip so sheen stays cleanly on the element
    ex = (xx - rw * 0.5) / max(1.0, rw * 0.48)
    ey = (yy - rh * 0.5) / max(1.0, rh * 0.48)
    ell = np.clip(1.0 - (ex * ex + ey * ey), 0.0, 1.0) ** 0.55

    pos = -0.35 + 1.70 * ease_cosine(u)
    diag = (xx / max(1.0, rw)) * 0.85 + (yy / max(1.0, rh)) * 0.25
    band = np.exp(-0.5 * ((diag - pos) / 0.11) ** 2)
    env = math.sin(math.pi * u)
    mask = (band * ell * env * strength)[:, :, None]

    roi = frame_bgr[y0:y1, x0:x1].astype(np.float32)
    tint = np.array(color_bgr, dtype=np.float32)[None, None, :]
    frame_bgr[y0:y1, x0:x1] = np.clip(roi + tint * mask, 0, 255).astype(np.uint8)


# ==============================================================================
# 6. SUBTLE 3D PERSPECTIVE TILT (SCREEN STUDIO FLOATING VIEWPORT)
# ==============================================================================

def compute_3d_tilt_homography(w: int, h: int, yaw_deg: float, pitch_deg: float = 0.0) -> np.ndarray:
    """
    Build a continuous, zero-snap 3x3 perspective homography around viewport center `(w/2, h/2)`.
    `scale_in` scales smoothly from `1.0` at 0 deg (zero sudden pop/snap!).
    """
    if abs(yaw_deg) < 1e-5 and abs(pitch_deg) < 1e-5:
        return np.eye(3, dtype=np.float64)

    f = float(max(w, h)) * 2.6
    cx, cy = w * 0.5, h * 0.5
    ry = math.radians(yaw_deg)
    rx = math.radians(pitch_deg)

    cy_r, sy_r = math.cos(ry), math.sin(ry)
    cx_r, sx_r = math.cos(rx), math.sin(rx)
    Ry = np.array([[cy_r, 0, sy_r], [0, 1, 0], [-sy_r, 0, cy_r]], dtype=np.float64)
    Rx = np.array([[1, 0, 0], [0, cx_r, -sx_r], [0, sx_r, cx_r]], dtype=np.float64)
    R = Rx @ Ry

    # Continuous scale-in proportional to actual angle (1.0 at 0 deg -> ~0.992 at 2.5 deg: ZERO pop!)
    ang_mag = min(1.0, (abs(yaw_deg) + abs(pitch_deg)) / 3.0)
    scale_in = 1.0 - 0.008 * ang_mag

    src_pts = np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], dtype=np.float32)
    dst_pts = []
    for px, py in src_pts:
        v = np.array([(px - cx) * scale_in, (py - cy) * scale_in, 0.0], dtype=np.float64)
        rv = R @ v
        z = f + rv[2]
        dst_pts.append([cx + rv[0] * (f / z), cy + rv[1] * (f / z)])
    return cv2.getPerspectiveTransform(src_pts, np.array(dst_pts, dtype=np.float32)).astype(np.float64)


def apply_3d_perspective_tilt(
    viewport_bgr: np.ndarray,
    yaw_deg: float,
    pitch_deg: float = 0.0,
    bg_bgr: Tuple[int, int, int] = (20, 11, 5),
) -> Tuple[np.ndarray, np.ndarray]:
    """Apply smooth single-angle 3D perspective tilt using INTER_CUBIC with zero snap at 0 deg."""
    h, w = viewport_bgr.shape[:2]
    if abs(yaw_deg) < 1e-4 and abs(pitch_deg) < 1e-4:
        return viewport_bgr, np.ones((h, w, 1), dtype=np.float32)

    H_mat = compute_3d_tilt_homography(w, h, yaw_deg, pitch_deg)
    warped = cv2.warpPerspective(
        viewport_bgr, H_mat, (w, h),
        flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=bg_bgr,
    )
    ones = np.full((h, w), 255, dtype=np.uint8)
    mask = cv2.warpPerspective(ones, H_mat, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    return warped, (mask.astype(np.float32) / 255.0)[:, :, None]


def compute_subtle_tilt_angles(u: float, zoom: float, fx: float, fy: float, spec: Tilt3DSpec) -> Tuple[float, float]:
    """
    Compute silky C2-continuous 3D tilt angles with ZERO direction-reversal wobble.
    - "enter_settle": gentle one-way settle to flat 0 deg during first 35% of clip.
    - "auto_follow": single smooth bell curve tilted gently toward focal side (never reverses direction!).
    """
    if spec.mode == "off":
        return 0.0, 0.0
    if spec.mode == "enter_settle":
        p = 1.0 - ease_smootherstep(min(1.0, u / 0.35))
        return spec.max_yaw_deg * p, spec.max_pitch_deg * p

    # Single smooth C2 bell (0 -> 1 -> 0) aligned purely with zoom focus — zero reversal wobble!
    u_c = clamp01(u)
    bell = ease_smootherstep(min(1.0, u_c * 2.0)) if u_c <= 0.5 else ease_smootherstep(min(1.0, (1.0 - u_c) * 2.0))
    zoom_weight = min(1.0, max(0.0, (zoom - 1.0) / 0.14))
    dir_x = (0.5 - fx) * 2.0
    dir_y = (fy - 0.5) * 2.0
    return spec.max_yaw_deg * bell * zoom_weight * dir_x, spec.max_pitch_deg * bell * zoom_weight * dir_y


# ==============================================================================
# 7. SPOTLIGHT FOCUS BOX, CLICK RIPPLES & SPRING CALLOUT BADGES
# ==============================================================================

def render_focus_box(
    frame_bgr: np.ndarray,
    spec: FocusBoxSpec,
    u: float,
    proj_kwargs: Dict,
    font_loader: Callable[[str, int], ImageFont.FreeTypeFont],
) -> None:
    """Draw spotlight dimmer + glowing animated rounded focus box tracked to source coords."""
    if u < spec.start_u or u > spec.end_u:
        return
    span = max(0.05, spec.end_u - spec.start_u)
    local_u = (u - spec.start_u) / span
    t_in = min(0.22, 0.12 / span)
    t_out = min(0.20, 0.10 / span)

    if local_u < t_in:
        alpha = ease_out_cubic(local_u / max(1e-4, t_in))
        draw_prog = ease_out_expo(local_u / max(1e-4, t_in))
    elif local_u > 1.0 - t_out:
        alpha = ease_cosine((1.0 - local_u) / max(1e-4, t_out))
        draw_prog = 1.0
    else:
        alpha = 1.0
        draw_prog = 1.0

    bx, by, bw, bh = proj_kwargs["box_x"], proj_kwargs["box_y"], proj_kwargs["box_w"], proj_kwargs["box_h"]
    rx, ry, rw, rh = project_src_rect(spec.x, spec.y, spec.w, spec.h, **proj_kwargs)
    # Clamp cleanly inside viewport frame
    x0 = max(bx + 6, int(round(rx)))
    y0 = max(by + 6, int(round(ry)))
    x1 = min(bx + bw - 6, int(round(rx + rw)))
    y1 = min(by + bh - 6, int(round(ry + rh)))
    if x1 <= x0 + 12 or y1 <= y0 + 12:
        return

    # 1) Subtle viewport spotlight dim outside the rounded focus box
    if spec.dim_alpha > 0.01:
        dim_k = spec.dim_alpha * alpha
        vp = frame_bgr[by : by + bh, bx : bx + bw].astype(np.float32)
        mask_im = Image.new("L", (bw, bh), 255)
        ImageDraw.Draw(mask_im).rounded_rectangle(
            [x0 - bx, y0 - by, x1 - bx, y1 - by], radius=spec.radius, fill=0,
        )
        mask_im = mask_im.filter(ImageFilter.GaussianBlur(6))
        dim_mask = (np.array(mask_im, dtype=np.float32) / 255.0)[:, :, None] * dim_k
        frame_bgr[by : by + bh, bx : bx + bw] = np.clip(vp * (1.0 - dim_mask), 0, 255).astype(np.uint8)

    # 2) Glowing rounded stroke + crisp corner accent brackets
    pad = 26
    ow, oh = (x1 - x0) + pad * 2, (y1 - y0) + pad * 2
    layer = Image.new("RGBA", (ow, oh), (0, 0, 0, 0))
    glow = Image.new("RGBA", (ow, oh), (0, 0, 0, 0))
    col = spec.color_rgb

    # Subtle animated expand-in scale (1.06 -> 1.00) during draw_prog
    inset = int(round((1.0 - draw_prog) * 10))
    gx0, gy0 = pad - inset, pad - inset
    gx1, gy1 = pad + (x1 - x0) + inset, pad + (y1 - y0) + inset

    ImageDraw.Draw(glow).rounded_rectangle([gx0, gy0, gx1, gy1], radius=spec.radius, outline=(*col, 165), width=spec.thickness + 5)
    glow = glow.filter(ImageFilter.GaussianBlur(7))
    layer = Image.alpha_composite(layer, glow)

    dr = ImageDraw.Draw(layer)
    dr.rounded_rectangle([gx0, gy0, gx1, gy1], radius=spec.radius, outline=(*col, 245), width=spec.thickness)

    # Crisp brighter corner ticks
    blen = min(22, (x1 - x0) // 4, (y1 - y0) // 4)
    w_tick = spec.thickness + 2
    for (cx0, cy0, dx, dy) in [
        (gx0, gy0, 1, 1), (gx1, gy0, -1, 1), (gx0, gy1, 1, -1), (gx1, gy1, -1, -1),
    ]:
        dr.line([(cx0, cy0), (cx0 + dx * blen, cy0)], fill=(*WHITE, 235), width=w_tick)
        dr.line([(cx0, cy0), (cx0, cy0 + dy * blen)], fill=(*WHITE, 235), width=w_tick)

    _alpha_blit_pil(frame_bgr, layer, x0 - pad, y0 - pad, opacity=alpha)

    # 3) Optional crisp floating label pill perched cleanly on top-left of focus box
    if spec.label:
        f = font_loader("bold", 16)
        dummy = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
        bb = dummy.textbbox((0, 0), spec.label, font=f)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        pw, ph = tw + 24, th + 16
        tag = Image.new("RGBA", (pw + 8, ph + 8), (0, 0, 0, 0))
        tdr = ImageDraw.Draw(tag)
        tdr.rounded_rectangle([4, 4, 4 + pw, 4 + ph], radius=7, fill=(*SLATE_GLASS, 242), outline=(*col, 225), width=2)
        tdr.text((16 - bb[0], 4 + (ph - th) // 2 - bb[1]), spec.label, font=f, fill=(*WHITE, 255))
        ty = max(by + 10, y0 - ph - 10)
        _alpha_blit_pil(frame_bgr, tag, x0 - 4, ty - 4, opacity=alpha)


def render_click_ripple(
    frame_bgr: np.ndarray,
    spec: ClickRippleSpec,
    u: float,
    proj_kwargs: Dict,
) -> None:
    """Draw dual concentric expanding cyan/emerald click ripple rings."""
    if u < spec.trigger_u or u > spec.trigger_u + spec.duration_u:
        return
    p = clamp01((u - spec.trigger_u) / max(1e-4, spec.duration_u))
    px, py = project_src_point(spec.x, spec.y, **proj_kwargs)
    cx, cy = int(round(px)), int(round(py))

    rad_max = spec.max_radius
    pad = rad_max + 20
    sz = pad * 2
    layer = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
    col = spec.color_rgb

    # Outer primary ripple
    r1 = int(round(6 + (rad_max - 6) * ease_out_expo(p)))
    a1 = int(round(240 * ((1.0 - p) ** 1.6)))
    if a1 > 4:
        g1 = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
        ImageDraw.Draw(g1).ellipse([pad - r1, pad - r1, pad + r1, pad + r1], outline=(*col, a1), width=4)
        layer = Image.alpha_composite(layer, g1.filter(ImageFilter.GaussianBlur(3)))
        ImageDraw.Draw(layer).ellipse([pad - r1, pad - r1, pad + r1, pad + r1], outline=(*WHITE, int(a1 * 0.85)), width=2)

    # Secondary delayed echo ring
    if p > 0.16:
        p2 = clamp01((p - 0.16) / 0.84)
        r2 = int(round(4 + (rad_max * 0.72) * ease_out_expo(p2)))
        a2 = int(round(190 * ((1.0 - p2) ** 1.7)))
        if a2 > 4:
            ImageDraw.Draw(layer).ellipse([pad - r2, pad - r2, pad + r2, pad + r2], outline=(*col, a2), width=2)

    # Brief bright center click tap pulse
    if p < 0.35:
        pc = 1.0 - (p / 0.35)
        rc = int(round(10 * (0.6 + 0.4 * pc)))
        ImageDraw.Draw(layer).ellipse([pad - rc, pad - rc, pad + rc, pad + rc], fill=(*col, int(185 * pc)))

    _alpha_blit_pil(frame_bgr, layer, cx - pad, cy - pad, opacity=1.0)


def render_callout_badge(
    frame_bgr: np.ndarray,
    spec: CalloutBadgeSpec,
    u: float,
    proj_kwargs: Dict,
    font_loader: Callable[[str, int], ImageFont.FreeTypeFont],
) -> None:
    """Draw animated leader line + spring-pop glass callout badge locked to a UI target."""
    if u < spec.start_u or u > spec.end_u:
        return
    span = max(0.05, spec.end_u - spec.start_u)
    local_u = (u - spec.start_u) / span
    t_in, t_out = min(0.24, 0.14 / span), min(0.18, 0.10 / span)

    if local_u < t_in:
        p_in = local_u / max(1e-4, t_in)
        alpha = ease_out_cubic(p_in)
        line_p = ease_out_expo(min(1.0, p_in * 1.25))
        scale = 0.80 + 0.20 * ease_out_back(p_in, overshoot=1.25)
    elif local_u > 1.0 - t_out:
        p_out = (1.0 - local_u) / max(1e-4, t_out)
        alpha = ease_cosine(p_out)
        line_p = 1.0
        scale = 0.92 + 0.08 * alpha
    else:
        alpha, line_p, scale = 1.0, 1.0, 1.0

    tx, ty = project_src_point(spec.target_x, spec.target_y, **proj_kwargs)
    bx, by, bw, bh = proj_kwargs["box_x"], proj_kwargs["box_y"], proj_kwargs["box_w"], proj_kwargs["box_h"]

    # Build crisp badge card via Pillow
    f_t = font_loader("bold", 19)
    f_s = font_loader("semibold", 14)
    dummy = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    tw = dummy.textbbox((0, 0), spec.title, font=f_t)[2]
    sw = dummy.textbbox((0, 0), spec.subtitle, font=f_s)[2] if spec.subtitle else 0
    card_w = max(tw, sw) + 46
    card_h = 62 if spec.subtitle else 42
    pad = 14
    fw, fh = card_w + pad * 2, card_h + pad * 2

    card_cx = max(bx + card_w // 2 + 16, min(bx + bw - card_w // 2 - 16, int(round(tx + spec.offset_dx))))
    card_cy = max(by + card_h // 2 + 16, min(by + bh - card_h // 2 - 16, int(round(ty + spec.offset_dy))))

    # 1) Animated leader line from target dot -> badge edge
    col = spec.color_rgb
    ex = tx + (card_cx - tx) * line_p
    ey = ty + (card_cy - ty) * line_p
    l_x0 = int(max(0, min(tx, card_cx) - 24))
    l_y0 = int(max(0, min(ty, card_cy) - 24))
    l_x1 = int(min(frame_bgr.shape[1], max(tx, card_cx) + 24))
    l_y1 = int(min(frame_bgr.shape[0], max(ty, card_cy) + 24))
    if l_x1 > l_x0 + 4 and l_y1 > l_y0 + 4:
        line_im = Image.new("RGBA", (l_x1 - l_x0, l_y1 - l_y0), (0, 0, 0, 0))
        ldr = ImageDraw.Draw(line_im)
        p0 = (tx - l_x0, ty - l_y0)
        p1 = (ex - l_x0, ey - l_y0)
        ldr.line([p0, p1], fill=(*col, 225), width=3)
        ldr.ellipse([p0[0] - 6, p0[1] - 6, p0[0] + 6, p0[1] + 6], fill=(*col, 255), outline=(*WHITE, 255), width=2)
        _alpha_blit_pil(frame_bgr, line_im, l_x0, l_y0, opacity=alpha)

    # 2) Glass badge with subtle spring scale
    badge = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
    sh = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([pad, pad + 4, pad + card_w, pad + card_h + 4], radius=12, fill=(0, 0, 0, 175))
    badge = Image.alpha_composite(badge, sh.filter(ImageFilter.GaussianBlur(8)))

    dr = ImageDraw.Draw(badge)
    dr.rounded_rectangle([pad, pad, pad + card_w, pad + card_h], radius=12, fill=(*SLATE_GLASS, 240), outline=(*col, 225), width=2)
    dr.ellipse([pad + 14, pad + (18 if spec.subtitle else 15), pad + 24, pad + (28 if spec.subtitle else 25)], fill=(*col, 255))
    dr.text((pad + 34, pad + (10 if spec.subtitle else 8)), spec.title, font=f_t, fill=(*WHITE, 255))
    if spec.subtitle:
        dr.text((pad + 34, pad + 35), spec.subtitle, font=f_s, fill=(*SUB_LIGHT, 235))

    if abs(scale - 1.0) > 0.005:
        nw, nh = max(8, int(round(fw * scale))), max(8, int(round(fh * scale)))
        badge = badge.resize((nw, nh), Image.Resampling.LANCZOS)
        _alpha_blit_pil(frame_bgr, badge, card_cx - nw // 2, card_cy - nh // 2, opacity=alpha)
    else:
        _alpha_blit_pil(frame_bgr, badge, card_cx - fw // 2, card_cy - fh // 2, opacity=alpha)


# ==============================================================================
# 8. AUDIO-REACTIVE VOICE WAVEFORM VISUALIZER (SYNCED TO REAL VO WAV)
# ==============================================================================

class AudioWaveformSampler:
    """Computes smooth per-frame multi-bar speech energy directly from the mastered VO WAV."""

    def __init__(self, wav_path: Path, n_bars: int = 16):
        self.n_bars = n_bars
        self.sr = 48000
        self.mono = np.zeros(1, dtype=np.float32)
        if wav_path.is_file():
            with wave.open(str(wav_path), "rb") as wf:
                self.sr = wf.getframerate()
                nch = wf.getnchannels()
                raw = wf.readframes(wf.getnframes())
            arr = np.frombuffer(raw, dtype=np.int16).reshape(-1, nch).astype(np.float32) / 32768.0
            self.mono = arr.mean(axis=1)

    def sample_bars(self, global_t: float) -> np.ndarray:
        center = int(round(global_t * self.sr))
        win = int(self.sr * 0.045)
        s0 = max(0, center - win // 2)
        s1 = min(len(self.mono), s0 + win)
        if s1 - s0 < 64:
            return np.full(self.n_bars, 0.12, dtype=np.float32)
        seg = self.mono[s0:s1]
        rms = float(np.sqrt(np.mean(seg * seg)))
        level = min(1.0, rms * 5.2)
        # Spectrum distribution across bars for crisp organic voice pulse
        spec = np.abs(np.fft.rfft(seg * np.hanning(len(seg))))
        bins = np.array_split(spec[2 : min(len(spec), 160)], self.n_bars)
        vals = np.array([float(np.mean(b)) if len(b) else 0.0 for b in bins], dtype=np.float32)
        vmax = float(np.max(vals)) + 1e-6
        shape = 0.25 + 0.75 * (vals / vmax)
        # Mirrored arch weight so center bars peak naturally
        idx = np.linspace(-1.0, 1.0, self.n_bars, dtype=np.float32)
        arch = np.exp(-1.1 * idx * idx)
        return np.clip(0.10 + level * shape * arch * 1.15, 0.08, 1.0)


def render_audio_waveform(
    frame_bgr: np.ndarray,
    bars: np.ndarray,
    x: int = 1660,
    y: int = 964,
    pill_w: int = 196,
    pill_h: int = 44,
) -> None:
    """Render a sleek mirrored neon-cyan/emerald live voice equalizer pill in the bottom-right bezel."""
    im = Image.new("RGBA", (pill_w, pill_h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    dr.rounded_rectangle([0, 0, pill_w - 1, pill_h - 1], radius=pill_h // 2, fill=(*SLATE_GLASS, 218), outline=(*CYAN, 110), width=1)
    n = len(bars)
    inner_w = pill_w - 32
    step = inner_w / max(1, n)
    bar_w = max(3, int(step * 0.56))
    mid_y = pill_h // 2
    max_half = (pill_h - 16) // 2

    for i, val in enumerate(bars):
        bh = max(2, int(round(float(val) * max_half)))
        bx = 16 + int(round(i * step + (step - bar_w) * 0.5))
        t_col = i / max(1, n - 1)
        col = (
            int(CYAN[0] * (1 - t_col) + EMERALD[0] * t_col),
            int(CYAN[1] * (1 - t_col) + EMERALD[1] * t_col),
            int(CYAN[2] * (1 - t_col) + EMERALD[2] * t_col),
            245,
        )
        dr.rounded_rectangle([bx, mid_y - bh, bx + bar_w, mid_y + bh], radius=bar_w // 2, fill=col)

    _alpha_blit_pil(frame_bgr, im, x, y, opacity=0.95)


# ==============================================================================
# 9. ANIMATED 3D GEMINI SPRITE POPUP OVERLAY (`SpritePopupSpec`)
# ==============================================================================

_SPRITE_PIL_CACHE: Dict[str, Image.Image] = {}


def render_sprite_popup(
    frame_bgr: np.ndarray,
    spec: SpritePopupSpec,
    u: float,
    proj_kwargs: Dict,
    font_loader: Callable[[str, int], ImageFont.FreeTypeFont],
) -> None:
    """Composite a spring-popping, gently bobbing 3D transparent Gemini icon onto a screen frame."""
    if spec.sprite_path is None:
        return
    sp_path = Path(spec.sprite_path)
    if not sp_path.is_file():
        return
    if u < spec.start_u or u > spec.end_u:
        return

    span = max(0.05, spec.end_u - spec.start_u)
    local_u = (u - spec.start_u) / span
    t_in, t_out = min(0.24, 0.14 / span), min(0.18, 0.10 / span)
    if local_u < t_in:
        p = local_u / max(1e-4, t_in)
        alpha = ease_out_cubic(p)
        scale = 0.45 + 0.55 * ease_out_back(p, overshoot=1.35)
    elif local_u > 1.0 - t_out:
        p = (1.0 - local_u) / max(1e-4, t_out)
        alpha = ease_cosine(p)
        scale = 0.85 + 0.15 * alpha
    else:
        alpha, scale = 1.0, 1.0

    bx, by, bw, bh = proj_kwargs["box_x"], proj_kwargs["box_y"], proj_kwargs["box_w"], proj_kwargs["box_h"]
    if spec.anchor == "top_left":
        cx, cy = bx + 98, by + 112
    elif spec.anchor == "bottom_right":
        cx, cy = bx + bw - 118, by + bh - 122
    elif spec.anchor == "bottom_left":
        cx, cy = bx + 118, by + bh - 122
    else:
        tx, ty = project_src_point(spec.target_x, spec.target_y, **proj_kwargs)
        cx = int(round(max(bx + 86, min(bx + bw - 86, tx + spec.offset_dx))))
        cy = int(round(max(by + 86, min(by + bh - 98, ty + spec.offset_dy))))

    # Gentle continuous 3D levitation bob
    bob_y = int(round(math.sin(local_u * 2.0 * math.pi * 1.4) * 7.0))
    cy += bob_y

    cache_key = f"{sp_path}:{spec.size}"
    base_icon = _SPRITE_PIL_CACHE.get(cache_key)
    if base_icon is None:
        raw_im = Image.open(sp_path).convert("RGBA")
        raw_im.thumbnail((spec.size, spec.size), Image.Resampling.LANCZOS)
        # Pre-bake sleek dark circular neon halo behind the 3D icon so it pops on both light and dark UIs
        pad = 24
        fw, fh = spec.size + pad * 2, spec.size + pad * 2
        card = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
        glow = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([pad - 4, pad - 4, pad + spec.size + 4, pad + spec.size + 4], fill=(*spec.color_rgb, 90))
        card = Image.alpha_composite(card, glow.filter(ImageFilter.GaussianBlur(14)))
        ImageDraw.Draw(card).ellipse(
            [pad, pad, pad + spec.size, pad + spec.size],
            fill=(*SLATE_GLASS, 215), outline=(*spec.color_rgb, 210), width=2,
        )
        ix = pad + (spec.size - raw_im.width) // 2
        iy = pad + (spec.size - raw_im.height) // 2
        card.paste(raw_im, (ix, iy), raw_im)
        _SPRITE_PIL_CACHE[cache_key] = card
        base_icon = card

    nw = max(12, int(round(base_icon.width * scale)))
    nh = max(12, int(round(base_icon.height * scale)))
    icon_draw = base_icon.resize((nw, nh), Image.Resampling.LANCZOS) if abs(scale - 1.0) > 0.01 else base_icon
    _alpha_blit_pil(frame_bgr, icon_draw, cx - nw // 2, cy - nh // 2, opacity=alpha)

    if spec.label:
        f = font_loader("bold", 15)
        dummy = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
        bb = dummy.textbbox((0, 0), spec.label, font=f)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        pw, ph = tw + 24, th + 14
        pill = Image.new("RGBA", (pw + 8, ph + 8), (0, 0, 0, 0))
        dr = ImageDraw.Draw(pill)
        dr.rounded_rectangle([4, 4, 4 + pw, 4 + ph], radius=ph // 2, fill=(*SLATE_GLASS, 240), outline=(*spec.color_rgb, 220), width=2)
        dr.text((16 - bb[0], 4 + (ph - th) // 2 - bb[1]), spec.label, font=f, fill=(*WHITE, 255))
        _alpha_blit_pil(frame_bgr, pill, cx - (pw + 8) // 2, cy + spec.size // 2 + 4, opacity=alpha)
