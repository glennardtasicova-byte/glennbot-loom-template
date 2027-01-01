#!/usr/bin/env python3
"""
GlennBot Automations — 100% Local After Effects-Style SVG Motion Engine (`svg_motion.py`)
=========================================================================================
ZERO third-party API keys, ZERO paid services, ZERO browser downloads on Windows
(uses Playwright driving the already-installed local Microsoft Edge / Chrome).

Renders deterministic, frame-exact (`window.renderAt(t, dur)`) 1920x1080 vector
animations at 30fps or 60fps:
1. Kinetic Vector HUD Intro (`render_svg_intro_frames` / single PNG)
   - Counter-rotating glowing SVG HUD telemetry rings around circular GlennBot logo
   - Animated SVG circuit traces (`stroke-dashoffset` draw-on + traveling light pulses)
   - Masked clip-path kinetic typography reveal + diagonal glass sheen
2. Kinetic Vector HUD Outro (`render_svg_outro_frames` / single PNG)
   - Pulsing SVG radar ripples + rotating orbital arcs + glowing glass CTA pill
3. Animated SVG Workflow / Architecture Pipeline Diagram (`SvgPipelineSpec`)
   - Glassmorphic nodes spring-pop in sequentially
   - Curved Bezier connectors draw smoothly (`stroke-dashoffset`)
   - Glowing cyan/emerald data packets travel along each Bezier curve (`getPointAtLength`)
   - Each node triggers an emerald completion halo + animated SVG checkmark draw-on
   - Bottom rolling odometer metric badge (e.g., `0.000s -> 0.918s`)
4. Transparent RGBA Vector Overlay Stickers (`SvgMetricSpec` / `SvgToastSpec`)
   - Rolling numeric metric counter with animated circular SVG progress ring
   - Animated SVG checkmark toast composited directly over screen-demo clips!
"""

from __future__ import annotations

import base64
import json
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

OUT_W, OUT_H = 1920, 1080


# ==============================================================================
# 1. DATA SPECIFICATIONS
# ==============================================================================

@dataclass
class SvgPipelineNode:
    title: str
    subtitle: str
    icon: str = "bolt"  # "webhook" | "check" | "code" | "mail" | "sheet" | "ai" | "chat" | "bolt"
    sprite_path: Optional[Path] = None  # Optional 3D Gemini transparent PNG sprite (replaces 2D vector icon!)


@dataclass
class SvgPipelineSpec:
    """Full-bleed 1920x1080 After Effects-style animated SVG workflow diagram chapter."""
    eyebrow: str
    title: str
    nodes: List[SvgPipelineNode]
    metric_prefix: str = ""
    metric_target: float = 0.918
    metric_decimals: int = 3
    metric_suffix: str = "s"
    metric_label: str = "END-TO-END EXECUTION"
    footer_note: str = "GLENNBOT AUTOMATIONS  •  100% AUTOMATED WORKFLOW"


@dataclass
class SvgStingerSpec:
    """
    Full-bleed 1920x1080 After Effects-style kinetic chapter/channel bumper (~1.6s–2.4s).
    Features giant kinetic watermark index (`01`, `02`, `03`), animated vector icon medallion
    (or floating 3D Gemini sprite PNG!) with orbital HUD rings, neon laser line sweep, and masked kinetic typography reveal.
    """
    index_label: str               # e.g. "01", "02", "03"
    eyebrow: str                   # e.g. "LIVE CHANNEL 01 OF 03"
    title: str                     # e.g. "Facebook Messenger"
    subtitle: str                  # e.g. "Live Webhook Trigger • Context-Aware Gemini AI"
    icon: str = "chat"             # "messenger" | "instagram" | "whatsapp" | "ai" | "webhook" | "sheet" | "bolt" | "chat"
    accent: str = "#00F0FF"        # Primary neon glow color
    accent2: str = "#10B981"       # Secondary gradient accent
    sprite_path: Optional[Path] = None  # Optional 3D Gemini transparent PNG sprite


@dataclass
class SvgImpactCard:
    """Single animated KPI card inside `SvgImpactGridSpec`."""
    target_value: float
    title: str
    subtitle: str
    prefix: str = ""
    suffix: str = ""
    decimals: int = 0
    icon: str = "bolt"
    accent: str = "#00F0FF"
    sprite_path: Optional[Path] = None  # Optional 3D Gemini transparent PNG sprite


@dataclass
class SvgImpactGridSpec:
    """
    Full-bleed 1920x1080 After Effects-style animated KPI & Results Dashboard (3–4 cards).
    Features staggered spring-pop glass cards, radial SVG progress rings, rolling odometers,
    emerald verified checkmarks, and a glowing data-pulse ribbon.
    """
    eyebrow: str
    title: str
    cards: List[SvgImpactCard]
    footer_note: str = "GLENNBOT AUTOMATIONS  •  PRODUCTION RESULTS VERIFIED LIVE"


@dataclass
class SvgMetricOverlaySpec:
    """
    Transparent RGBA rolling odometer + circular SVG ring + checkmark badge
    composited cleanly over any screen-demo clip.
    """
    label: str
    target_value: float
    prefix: str = ""
    suffix: str = ""
    decimals: int = 0
    subtitle: str = "Verified Live"
    pos: str = "bottom_right"  # "bottom_right" | "top_left" | "bottom_left"
    start_u: float = 0.12
    end_u: float = 0.92
    accent: str = "#00F0FF"    # "#00F0FF" cyan or "#10B981" emerald


@dataclass
class SvgCheckToastSpec:
    """Transparent RGBA glassmorphic checkmark toast with SVG stroke-dashoffset draw-on."""
    title: str
    subtitle: str = ""
    pos: str = "top_left"      # "top_left" | "bottom_right"
    start_u: float = 0.18
    end_u: float = 0.88
    accent: str = "#10B981"


def _file_to_data_uri(path: Optional[Path]) -> str:
    if path is None or not path.is_file():
        return ""
    ext = path.suffix.lower()
    mime = "image/png" if ext == ".png" else ("image/webp" if ext == ".webp" else "image/jpeg")
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def is_svg_renderer_available() -> bool:
    try:
        import playwright  # noqa: F401
        return True
    except Exception:
        return False


# ==============================================================================
# 2. DETERMINISTIC HEADLESS BROWSER SESSION (LOCAL EDGE / CHROME, ZERO API KEYS)
# ==============================================================================

class HeadlessSvgRenderer:
    """
    Manages a single fast local Microsoft Edge (or Chrome/Chromium) headless instance
    via Playwright + CDP screenshot capture for frame-accurate 1920x1080 rendering.
    """

    def __init__(self, width: int = OUT_W, height: int = OUT_H):
        self.width = width
        self.height = height
        self._pw = None
        self._browser = None
        self._context = None
        self._page = None
        self._cdp = None

    def __enter__(self) -> "HeadlessSvgRenderer":
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        launch_errors = []
        for channel in ("msedge", "chrome", None):
            try:
                kwargs = {
                    "headless": True,
                    "args": [
                        "--disable-gpu-sandbox",
                        "--no-sandbox",
                        "--disable-dev-shm-usage",
                        "--hide-scrollbars",
                        "--force-device-scale-factor=1",
                    ],
                }
                if channel is not None:
                    kwargs["channel"] = channel
                self._browser = self._pw.chromium.launch(**kwargs)
                break
            except Exception as exc:
                launch_errors.append(f"{channel}: {exc}")
        if self._browser is None:
            raise RuntimeError("Could not launch local Edge/Chrome via Playwright:\n" + "\n".join(launch_errors))

        self._context = self._browser.new_context(viewport={"width": self.width, "height": self.height}, device_scale_factor=1)
        self._page = self._context.new_page()
        self._cdp = self._context.new_cdp_session(self._page)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            if self._context:
                self._context.close()
        except Exception:
            pass
        try:
            if self._browser:
                self._browser.close()
        except Exception:
            pass
        try:
            if self._pw:
                self._pw.stop()
        except Exception:
            pass

    def load_html(self, html: str, transparent: bool = False) -> None:
        assert self._page is not None and self._cdp is not None
        self._page.goto("about:blank")
        self._page.set_content(html, wait_until="load")
        if transparent:
            self._cdp.send("Emulation.setDefaultBackgroundColorOverride", {"color": {"r": 0, "g": 0, "b": 0, "a": 0}})
        else:
            self._cdp.send("Emulation.setDefaultBackgroundColorOverride", {"color": {"r": 5, "g": 11, "b": 20, "a": 1}})

    def capture_bgr(self, t: float, dur: float) -> np.ndarray:
        assert self._page is not None and self._cdp is not None
        self._page.evaluate(f"window.renderAt({t:.6f}, {dur:.6f})")
        res = self._cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": 95, "fromSurface": True})
        buf = np.frombuffer(base64.b64decode(res["data"]), dtype=np.uint8)
        bgr = cv2.imdecode(buf, cv2.IMREAD_COLOR)
        if bgr is None:
            raise RuntimeError("Failed decoding CDP JPEG frame")
        return bgr

    def capture_bgra(self, t: float, dur: float) -> np.ndarray:
        """Capture true transparent RGBA frame (returned as BGRA uint8) for overlaying on live screen video."""
        assert self._page is not None and self._cdp is not None
        self._page.evaluate(f"window.renderAt({t:.6f}, {dur:.6f})")
        res = self._cdp.send("Page.captureScreenshot", {"format": "png", "fromSurface": True})
        buf = np.frombuffer(base64.b64decode(res["data"]), dtype=np.uint8)
        bgra = cv2.imdecode(buf, cv2.IMREAD_UNCHANGED)
        if bgra is None:
            raise RuntimeError("Failed decoding CDP transparent PNG frame")
        if bgra.shape[2] == 3:
            alpha = np.full((bgra.shape[0], bgra.shape[1], 1), 255, dtype=np.uint8)
            bgra = np.concatenate([bgra, alpha], axis=2)
        return bgra


# ==============================================================================
# 3. AFTER EFFECTS-STYLE INLINE HTML + SVG TEMPLATES
# ==============================================================================

_SHARED_JS_EASING = r"""
  const clamp = (v, lo=0, hi=1) => Math.max(lo, Math.min(hi, v));
  const easeOutCubic = u => 1 - Math.pow(1 - clamp(u), 3);
  const easeOutExpo = u => (u >= 1 ? 1 : (u <= 0 ? 0 : 1 - Math.pow(2, -10 * u)));
  const easeCosine = u => 0.5 - 0.5 * Math.cos(Math.PI * clamp(u));
  const easeOutBack = (u, s=1.45) => {
    const x = clamp(u) - 1;
    return 1 + (s + 1) * x * x * x + s * x * x;
  };
"""


def build_svg_intro_or_outro_html(
    kind: str,
    profile_img: Path,
    cover_img: Path,
    *,
    eyebrow: str = "",
    title: str = "",
    subtitle: str = "",
    meta: str = "",
    cta: str = "",
) -> str:
    prof_uri = _file_to_data_uri(profile_img)
    cov_uri = _file_to_data_uri(cover_img)
    cfg_json = json.dumps({
        "kind": kind,
        "eyebrow": eyebrow,
        "title": title,
        "subtitle": subtitle,
        "meta": meta,
        "cta": cta,
    })

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1920px; height: 1080px; overflow: hidden;
    background: #050B14;
    font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
    color: #F8FAFC;
  }}
  #stage {{
    position: relative; width: 1920px; height: 1080px; overflow: hidden;
    background: #050B14;
  }}
  #coverLayer {{
    position: absolute; inset: -40px;
    background: url("{cov_uri}") center 44% / 102% auto no-repeat;
    opacity: 0.44;
    transform-origin: 50% 48%;
    filter: saturate(1.12);
  }}
  #vignette {{
    position: absolute; inset: 0;
    background:
      radial-gradient(640px 420px at 50% 42%, rgba(0, 240, 255, 0.14), transparent 72%),
      radial-gradient(660px 450px at 50% 50%, rgba(5, 11, 20, 0.99) 42%, rgba(5, 11, 20, 0.44) 80%, rgba(5, 11, 20, 0.88) 100%),
      linear-gradient(180deg, rgba(5, 11, 20, 0.92) 0%, transparent 18%, transparent 80%, rgba(5, 11, 20, 0.96) 100%);
  }}
  #gridOverlay {{
    position: absolute; inset: 0;
    background-image:
      linear-gradient(rgba(0, 240, 255, 0.04) 1px, transparent 1px),
      linear-gradient(90deg, rgba(0, 240, 255, 0.04) 1px, transparent 1px);
    background-size: 64px 64px;
    mask-image: radial-gradient(ellipse 75% 70% at 50% 48%, black 35%, transparent 100%);
  }}
  svg#fxSvg {{
    position: absolute; inset: 0; width: 1920px; height: 1080px; pointer-events: none;
  }}
  #heroCenter {{
    position: absolute; left: 0; right: 0; top: 0; bottom: 130px;
    display: flex; flex-direction: column; align-items: center; justify-content: center;
    text-align: center; padding: 0 90px;
  }}
  #logoWrap {{
    position: relative; width: 214px; height: 214px; margin-bottom: 34px;
    display: flex; align-items: center; justify-content: center;
  }}
  #logoImg {{
    width: 184px; height: 184px; border-radius: 50%; object-fit: cover;
    border: 3px solid #00F0FF;
    box-shadow: 0 0 36px rgba(0, 240, 255, 0.42), 0 14px 34px rgba(0,0,0,0.7);
    position: relative; z-index: 2;
  }}
  #logoSheen {{
    position: absolute; inset: 15px; border-radius: 50%; overflow: hidden; z-index: 3; pointer-events: none;
  }}
  #logoSheenBar {{
    position: absolute; top: -40%; left: -80%; width: 52%; height: 180%;
    background: linear-gradient(90deg, transparent, rgba(255,255,255,0.48), transparent);
    transform: rotate(24deg);
  }}
  #eyebrow {{
    display: inline-flex; align-items: center; gap: 10px;
    padding: 8px 24px; border-radius: 999px;
    font-size: 21px; font-weight: 800; letter-spacing: 0.11em; text-transform: uppercase;
    color: #00F0FF; background: rgba(0, 240, 255, 0.09);
    border: 1.5px solid rgba(0, 240, 255, 0.65);
    box-shadow: 0 0 22px rgba(0, 240, 255, 0.18);
    margin-bottom: 24px;
  }}
  .titleMask {{ overflow: hidden; padding: 6px 14px; margin-bottom: 18px; }}
  #headline {{
    font-size: 56px; font-weight: 900; letter-spacing: -0.015em; line-height: 1.12;
    text-shadow: 0 6px 24px rgba(0, 0, 0, 0.72);
    max-width: 1680px;
  }}
  #dividerWrap {{ width: 320px; height: 4px; margin: 8px auto 26px; overflow: hidden; border-radius: 999px; background: rgba(255,255,255,0.08); }}
  #dividerBar {{ width: 100%; height: 100%; background: linear-gradient(90deg, #00F0FF, #10B981); transform-origin: center; }}
  #subtitle {{ font-size: 26px; font-weight: 600; color: #CBD5E1; max-width: 1620px; margin-bottom: 22px; }}
  #meta {{ font-size: 19px; font-weight: 700; letter-spacing: 0.12em; color: #94A3B8; text-transform: uppercase; }}
  #ctaPill {{
    position: relative; overflow: hidden;
    display: inline-flex; align-items: center; gap: 14px;
    padding: 18px 40px; border-radius: 999px;
    background: rgba(11, 19, 36, 0.94); border: 2px solid #00F0FF;
    box-shadow: 0 0 34px rgba(0, 240, 255, 0.30), 0 14px 36px rgba(0,0,0,0.65);
    font-size: 26px; font-weight: 800; color: #F8FAFC; margin-top: 8px;
  }}
  #ctaDot {{ width: 12px; height: 12px; border-radius: 50%; background: #10B981; box-shadow: 0 0 14px #10B981; }}
  #ctaSheen {{
    position: absolute; top: -40%; left: -60%; width: 30%; height: 180%;
    background: linear-gradient(90deg, transparent, rgba(0, 240, 255, 0.38), rgba(255,255,255,0.42), transparent);
    transform: rotate(22deg);
  }}
  #fadeMask {{ position: absolute; inset: 0; background: #050B14; opacity: 0; pointer-events: none; z-index: 20; }}
</style>
</head>
<body>
<div id="stage">
  <div id="coverLayer"></div>
  <div id="vignette"></div>
  <div id="gridOverlay"></div>

  <!-- Vector HUD Rings, Animated Circuit Traces & Particles -->
  <svg id="fxSvg" viewBox="0 0 1920 1080">
    <defs>
      <filter id="neonGlow" x="-40%" y="-40%" width="180%" height="180%">
        <feGaussianBlur stdDeviation="4" result="b" />
        <feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge>
      </filter>
      <linearGradient id="traceGradL" x1="100%" y1="0%" x2="0%" y2="0%">
        <stop offset="0%" stop-color="#00F0FF" stop-opacity="0.85" />
        <stop offset="100%" stop-color="#10B981" stop-opacity="0.08" />
      </linearGradient>
      <linearGradient id="traceGradR" x1="0%" y1="0%" x2="100%" y2="0%">
        <stop offset="0%" stop-color="#00F0FF" stop-opacity="0.85" />
        <stop offset="100%" stop-color="#10B981" stop-opacity="0.08" />
      </linearGradient>
    </defs>

    <!-- Animated Circuit Traces Left & Right -->
    <g id="circuits" filter="url(#neonGlow)" fill="none" stroke-width="2" stroke-linecap="round">
      <path id="cL1" d="M 810 285 L 640 285 L 590 235 L 340 235" stroke="url(#traceGradL)" />
      <path id="cL2" d="M 800 315 L 605 315 L 560 360 L 290 360" stroke="url(#traceGradL)" />
      <path id="cR1" d="M 1110 285 L 1280 285 L 1330 235 L 1580 235" stroke="url(#traceGradR)" />
      <path id="cR2" d="M 1120 315 L 1315 315 L 1360 360 L 1630 360" stroke="url(#traceGradR)" />
    </g>
    <!-- Glowing Energy Pulses riding circuit traces -->
    <g id="pulses" filter="url(#neonGlow)">
      <circle id="pL1" r="4.5" fill="#00F0FF" />
      <circle id="pL2" r="4" fill="#10B981" />
      <circle id="pR1" r="4.5" fill="#00F0FF" />
      <circle id="pR2" r="4" fill="#10B981" />
    </g>

    <!-- Counter-Rotating Tech HUD Rings centered around Logo (cx=960, cy will match logo) -->
    <g id="hudGroup" transform="translate(960, 290)">
      <circle id="sonar1" r="105" fill="none" stroke="#00F0FF" stroke-width="2" opacity="0" />
      <circle id="sonar2" r="105" fill="none" stroke="#10B981" stroke-width="1.8" opacity="0" />
      <g id="ringOuter">
        <circle r="134" fill="none" stroke="#00F0FF" stroke-opacity="0.42" stroke-width="2" stroke-dasharray="56 20 14 20" />
        <circle r="146" fill="none" stroke="#10B981" stroke-opacity="0.28" stroke-width="1.5" stroke-dasharray="8 16" />
      </g>
      <g id="ringInner" filter="url(#neonGlow)">
        <circle r="114" fill="none" stroke="#00F0FF" stroke-opacity="0.88" stroke-width="2.5" stroke-dasharray="95 45 25 45" />
      </g>
    </g>

    <g id="particleGroup"></g>
  </svg>

  <div id="heroCenter">
    <div id="logoWrap">
      <img id="logoImg" src="{prof_uri}" alt="GlennBot Automations" />
      <div id="logoSheen"><div id="logoSheenBar"></div></div>
    </div>
    <div id="eyebrow"></div>
    <div class="titleMask"><div id="headline"></div></div>
    <div id="dividerWrap"><div id="dividerBar"></div></div>
    <div id="subtitle"></div>
    <div id="meta"></div>
    <div id="ctaPill" style="display:none;"><span id="ctaDot"></span><span id="ctaText"></span><div id="ctaSheen"></div></div>
  </div>
  <div id="fadeMask"></div>
</div>

<script>
  const CFG = {cfg_json};
  {_SHARED_JS_EASING}

  // Populate text content & layout mode
  const isIntro = CFG.kind === "intro";
  document.getElementById("eyebrow").textContent = CFG.eyebrow;
  document.getElementById("eyebrow").style.display = CFG.eyebrow ? "inline-flex" : "none";
  document.getElementById("headline").textContent = CFG.title;
  if (!isIntro) document.getElementById("headline").style.fontSize = "48px";
  document.getElementById("subtitle").textContent = CFG.subtitle;
  document.getElementById("meta").textContent = CFG.meta;
  document.getElementById("meta").style.display = (isIntro && CFG.meta) ? "block" : "none";
  if (!isIntro && CFG.cta) {{
    document.getElementById("ctaPill").style.display = "inline-flex";
    document.getElementById("ctaText").textContent = CFG.cta;
  }}

  // Align SVG HUD rings & circuits exactly to the rendered logo center
  const lr = document.getElementById("logoWrap").getBoundingClientRect();
  const logoCy = Math.round(lr.top + lr.height / 2);
  document.getElementById("hudGroup").setAttribute("transform", `translate(960, ${{logoCy}})`);
  document.getElementById("circuits").setAttribute("transform", `translate(0, ${{logoCy - 300}})`);
  document.getElementById("pulses").setAttribute("transform", `translate(0, ${{logoCy - 300}})`);

  // Prepare circuit stroke lengths
  const traces = ["cL1", "cL2", "cR1", "cR2"].map((id, idx) => {{
    const el = document.getElementById(id);
    const len = el.getTotalLength();
    el.style.strokeDasharray = len;
    el.style.strokeDashoffset = len;
    return {{ el, len, pulse: document.getElementById(["pL1","pL2","pR1","pR2"][idx]), delay: idx % 2 === 0 ? 0.15 : 0.30 }};
  }});

  // Deterministic bokeh SVG particles
  const pGroup = document.getElementById("particleGroup");
  const particles = [];
  let seed = 1337;
  const rnd = () => {{ seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; }};
  for (let i = 0; i < 28; i++) {{
    const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    const r = 2 + rnd() * 3.8;
    const isEm = rnd() < 0.32;
    c.setAttribute("r", r.toFixed(1));
    c.setAttribute("fill", isEm ? "#10B981" : "#00F0FF");
    c.setAttribute("filter", "url(#neonGlow)");
    pGroup.appendChild(c);
    particles.push({{ el: c, x0: 80 + rnd()*1760, y0: 60 + rnd()*960, sy: 18 + rnd()*34, amp: 10 + rnd()*22, freq: 0.5 + rnd()*1.1, ph: rnd()*6.28, a: 0.18 + rnd()*0.38 }});
  }}

  window.renderAt = function(t, dur) {{
    const u = clamp(t / Math.max(0.01, dur));
    const kb = isIntro ? (1.00 + 0.055 * u) : (1.055 - 0.055 * u);
    document.getElementById("coverLayer").style.transform = `scale(${{kb.toFixed(4)}})`;

    // Logo spring scale & HUD rings rotation
    const logoP = easeOutBack(clamp(t / 0.65), 1.35);
    document.getElementById("logoWrap").style.transform = `scale(${{(0.75 + 0.25 * logoP).toFixed(4)}})`;
    document.getElementById("logoWrap").style.opacity = easeOutCubic(t / 0.40);

    const hudFade = easeOutCubic(t / 0.55);
    document.getElementById("hudGroup").setAttribute("opacity", hudFade.toFixed(3));
    document.getElementById("ringOuter").setAttribute("transform", `rotate(${{(t * 18).toFixed(2)}})`);
    document.getElementById("ringInner").setAttribute("transform", `rotate(${{(-t * 32).toFixed(2)}})`);

    // Concentric radar sonar pulse
    const s1 = (t * 0.45) % 1;
    const s2 = ((t + 1.1) * 0.45) % 1;
    document.getElementById("sonar1").setAttribute("r", (108 + 95 * easeOutExpo(s1)).toFixed(1));
    document.getElementById("sonar1").setAttribute("opacity", ((1 - s1) * 0.52 * hudFade).toFixed(3));
    document.getElementById("sonar2").setAttribute("r", (108 + 95 * easeOutExpo(s2)).toFixed(1));
    document.getElementById("sonar2").setAttribute("opacity", ((1 - s2) * 0.42 * hudFade).toFixed(3));

    // Circuit traces draw-on + traveling pulses
    traces.forEach((tr) => {{
      const dp = easeOutExpo(clamp((t - tr.delay) / 0.95));
      tr.el.style.strokeDashoffset = (tr.len * (1 - dp)).toFixed(1);
      const pu = ((t - tr.delay) * 0.65) % 1;
      if (t > tr.delay && dp > 0.2) {{
        const pt = tr.el.getPointAtLength(tr.len * clamp(pu));
        tr.pulse.setAttribute("cx", pt.x.toFixed(1));
        tr.pulse.setAttribute("cy", pt.y.toFixed(1));
        tr.pulse.setAttribute("opacity", (Math.sin(Math.PI * clamp(pu)) * 0.95).toFixed(3));
      }} else {{
        tr.pulse.setAttribute("opacity", "0");
      }}
    }});

    // Logo sheen sweep (0.7s..1.7s)
    const lsU = clamp((t - 0.70) / 0.95);
    document.getElementById("logoSheenBar").style.left = `${{(-85 + 240 * easeCosine(lsU)).toFixed(1)}}%`;
    document.getElementById("logoSheenBar").style.opacity = (Math.sin(Math.PI * lsU)).toFixed(3);

    // Kinetic text reveals
    const eyP = easeOutCubic((t - 0.16) / 0.40);
    document.getElementById("eyebrow").style.opacity = eyP;
    document.getElementById("eyebrow").style.transform = `translateY(${{((1 - eyP) * 18).toFixed(1)}}px)`;

    const hlP = easeOutExpo((t - 0.28) / 0.55);
    document.getElementById("headline").style.opacity = clamp(hlP * 1.4);
    document.getElementById("headline").style.transform = `translateY(${{((1 - hlP) * 58).toFixed(1)}}px)`;

    const dvP = easeOutExpo((t - 0.46) / 0.55);
    document.getElementById("dividerBar").style.transform = `scaleX(${{dvP.toFixed(4)}})`;

    const subP = easeOutCubic((t - 0.52) / 0.45);
    document.getElementById("subtitle").style.opacity = subP;
    document.getElementById("subtitle").style.transform = `translateY(${{((1 - subP) * 16).toFixed(1)}}px)`;

    const mP = easeOutCubic((t - 0.68) / 0.45);
    document.getElementById("meta").style.opacity = mP;

    if (!isIntro) {{
      const ctaP = easeOutBack(clamp((t - 0.62) / 0.55), 1.3);
      document.getElementById("ctaPill").style.opacity = easeOutCubic((t - 0.62) / 0.35);
      document.getElementById("ctaPill").style.transform = `scale(${{(0.85 + 0.15 * ctaP).toFixed(4)}})`;
      const csU = clamp((t - 1.35) / 1.05);
      document.getElementById("ctaSheen").style.left = `${{(-65 + 210 * easeCosine(csU)).toFixed(1)}}%`;
      document.getElementById("ctaSheen").style.opacity = Math.sin(Math.PI * csU).toFixed(3);
    }}

    // Floating particles
    particles.forEach((p) => {{
      const x = p.x0 + Math.sin(t * p.freq + p.ph) * p.amp;
      const y = ((p.y0 - t * p.sy) % 1080 + 1080) % 1080;
      const tw = 0.6 + 0.4 * Math.sin(t * 2.2 + p.ph);
      p.el.setAttribute("cx", x.toFixed(1));
      p.el.setAttribute("cy", y.toFixed(1));
      p.el.setAttribute("opacity", (p.a * tw).toFixed(3));
    }});

    // Edge fade-in / fade-out
    let fade = 0;
    if (isIntro && t < 0.32) fade = 1 - easeCosine(t / 0.32);
    if (!isIntro && t > dur - 0.70) fade = 1 - easeCosine((dur - t) / 0.70);
    document.getElementById("fadeMask").style.opacity = clamp(fade).toFixed(3);
  }};
</script>
</body>
</html>
"""


_SVG_ICON_PATHS: Dict[str, str] = {
    "webhook": '<path d="M18 16.98h-5.99c-1.1 0-1.95.94-2.48 1.9A4 4 0 0 1 2 17c.01-.7.2-1.4.57-2"/><path d="m6 17 3.13-5.78c.53-.97.1-2.18-.5-3.1a4 4 0 1 1 6.89-4.06"/><path d="m12 6 3.13 5.73C15.66 12.7 16.9 13 18 13a4 4 0 0 1 0 8"/>',
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "code": '<polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/>',
    "mail": '<rect width="20" height="16" x="2" y="4" rx="2"/><path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/>',
    "sheet": '<rect width="18" height="18" x="3" y="3" rx="2"/><path d="M3 9h18"/><path d="M3 15h18"/><path d="M9 3v18"/>',
    "ai": '<path d="M12 2a4 4 0 0 1 4 4v2h2a4 4 0 0 1 0 8h-2v2a4 4 0 0 1-8 0v-2H6a4 4 0 0 1 0-8h2V6a4 4 0 0 1 4-4Z"/><circle cx="12" cy="12" r="2.2"/>',
    "chat": '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
    "bolt": '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
    "messenger": '<path d="M12 2C6.48 2 2 6.14 2 11.25c0 2.9 1.45 5.49 3.72 7.18V22l3.42-1.88c.91.25 1.87.38 2.86.38 5.52 0 10-4.14 10-9.25S17.52 2 12 2z"/><polyline points="7.5 13.5 10.7 10.1 13.2 12.6 16.5 9.2"/>',
    "instagram": '<rect width="18" height="18" x="3" y="3" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17.4" cy="6.6" r="1"/>',
    "whatsapp": '<path d="M3 21l1.65-3.8A8.5 8.5 0 1 1 8.8 19.85L3 21z"/><path d="M9.5 9.2c.2-.4.5-.5.8-.5h.6c.2 0 .4.1.5.4l.7 1.7c.1.3 0 .5-.1.7l-.5.6c-.1.1-.2.3-.1.5.4.8 1.2 1.6 2 2 .2.1.4 0 .5-.1l.6-.5c.2-.2.5-.2.7-.1l1.7.7c.3.1.4.3.4.5v.6c0 .3-.2.6-.5.8-.6.4-1.6.5-2.7.1-1.9-.7-3.9-2.7-4.6-4.6-.4-1.1-.3-2.1.1-2.7z"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15.5 14"/>',
    "layers": '<polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 12 12 17 22 12"/><polyline points="2 17 12 22 22 17"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><line x1="3" y1="12" x2="21" y2="12"/><path d="M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>',
}


def build_svg_pipeline_html(spec: SvgPipelineSpec, profile_img: Optional[Path] = None) -> str:
    """After Effects-style animated SVG workflow architecture explainer (3 to 5 nodes)."""
    prof_uri = _file_to_data_uri(profile_img)
    nodes_data = [
        {
            "title": nd.title,
            "subtitle": nd.subtitle,
            "icon_svg": _SVG_ICON_PATHS.get(nd.icon, _SVG_ICON_PATHS["bolt"]),
            "sprite_uri": _file_to_data_uri(nd.sprite_path),
        }
        for nd in spec.nodes[:5]
    ]
    cfg_json = json.dumps({
        "eyebrow": spec.eyebrow,
        "title": spec.title,
        "nodes": nodes_data,
        "metric_prefix": spec.metric_prefix,
        "metric_target": spec.metric_target,
        "metric_decimals": spec.metric_decimals,
        "metric_suffix": spec.metric_suffix,
        "metric_label": spec.metric_label,
        "footer_note": spec.footer_note,
    })

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1920px; height: 1080px; overflow: hidden;
    background: #050B14;
    font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
    color: #F8FAFC;
  }}
  #stage {{
    position: relative; width: 1920px; height: 1080px; overflow: hidden;
    background:
      radial-gradient(960px 560px at 50% 44%, rgba(0, 240, 255, 0.13), transparent 72%),
      linear-gradient(rgba(0, 240, 255, 0.035) 1px, transparent 1px),
      linear-gradient(90deg, rgba(0, 240, 255, 0.035) 1px, transparent 1px),
      #050B14;
    background-size: 100% 100%, 64px 64px, 64px 64px, 100% 100%;
  }}
  #header {{
    position: absolute; top: 76px; left: 90px; right: 90px;
    display: flex; align-items: center; justify-content: space-between;
  }}
  #eyebrow {{
    display: inline-flex; align-items: center; gap: 10px;
    padding: 7px 20px; border-radius: 999px; font-size: 18px; font-weight: 800;
    letter-spacing: 0.10em; text-transform: uppercase; color: #00F0FF;
    background: rgba(0, 240, 255, 0.10); border: 1.5px solid rgba(0, 240, 255, 0.6);
    margin-bottom: 14px;
  }}
  #title {{ font-size: 46px; font-weight: 900; letter-spacing: -0.015em; }}
  #wmBadge {{
    width: 66px; height: 66px; border-radius: 50%; object-fit: cover;
    border: 2px solid #00F0FF; box-shadow: 0 0 22px rgba(0, 240, 255, 0.35);
    display: {"block" if prof_uri else "none"};
  }}
  svg#pipeSvg {{ position: absolute; inset: 0; width: 1920px; height: 1080px; }}
  #metricBar {{
    position: absolute; left: 50%; top: 744px; transform: translateX(-50%);
    display: inline-flex; align-items: center; gap: 22px;
    padding: 18px 38px; border-radius: 18px;
    background: rgba(11, 19, 36, 0.94); border: 2px solid rgba(16, 185, 129, 0.72);
    box-shadow: 0 0 36px rgba(16, 185, 129, 0.22), 0 18px 44px rgba(0,0,0,0.65);
  }}
  #metricVal {{
    font-family: Consolas, "Cascadia Code", monospace;
    font-size: 42px; font-weight: 900; color: #10B981;
    min-width: 155px; text-align: right;
  }}
  #metricLbl {{ font-size: 14px; font-weight: 800; letter-spacing: 0.12em; color: #94A3B8; text-transform: uppercase; }}
  #metricSub {{ font-size: 18px; font-weight: 700; color: #F8FAFC; margin-top: 2px; }}
</style>
</head>
<body>
<div id="stage">
  <div id="header">
    <div>
      <div id="eyebrow"></div>
      <div id="title"></div>
    </div>
    <img id="wmBadge" src="{prof_uri}" alt="" />
  </div>

  <svg id="pipeSvg" viewBox="0 0 1920 1080">
    <defs>
      <filter id="glow" x="-40%" y="-40%" width="180%" height="180%">
        <feGaussianBlur stdDeviation="5" result="b" />
        <feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge>
      </filter>
      <linearGradient id="lineGrad" x1="0%" y1="0%" x2="100%" y2="0%">
        <stop offset="0%" stop-color="#00F0FF" />
        <stop offset="100%" stop-color="#10B981" />
      </linearGradient>
    </defs>
    <g id="connectors"></g>
    <g id="packets" filter="url(#glow)"></g>
    <g id="nodesGroup"></g>
  </svg>

  <div id="metricBar">
    <svg width="46" height="46" viewBox="0 0 46 46">
      <circle cx="23" cy="23" r="20" fill="rgba(16,185,129,0.14)" stroke="rgba(16,185,129,0.35)" stroke-width="2.5" />
      <circle id="mRing" cx="23" cy="23" r="20" fill="none" stroke="#10B981" stroke-width="3" stroke-linecap="round" transform="rotate(-90 23 23)" stroke-dasharray="126" stroke-dashoffset="126" />
      <path id="mCheck" d="M 14 23.5 L 20.5 30 L 32.5 17" fill="none" stroke="#F8FAFC" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="32" stroke-dashoffset="32" />
    </svg>
    <div id="metricVal">0</div>
    <div>
      <div id="metricLbl"></div>
      <div id="metricSub"></div>
    </div>
  </div>
</div>

<script>
  const CFG = {cfg_json};
  {_SHARED_JS_EASING}

  document.getElementById("eyebrow").textContent = CFG.eyebrow;
  document.getElementById("title").textContent = CFG.title;
  document.getElementById("metricLbl").textContent = CFG.metric_label;
  document.getElementById("metricSub").textContent = CFG.footer_note;

  const N = CFG.nodes.length;
  const cardW = N >= 5 ? 270 : 310;
  const cardH = 220;
  const marginX = N >= 5 ? 115 : 150;
  const spanW = 1920 - marginX * 2 - cardW;
  const stepX = N > 1 ? spanW / (N - 1) : 0;
  const baseY = 472;

  const ns = "http://www.w3.org/2000/svg";
  const connG = document.getElementById("connectors");
  const packG = document.getElementById("packets");
  const nodeG = document.getElementById("nodesGroup");

  const nodeEls = [];
  const edgeEls = [];

  CFG.nodes.forEach((nd, i) => {{
    const cx = marginX + i * stepX + cardW / 2;
    const cy = baseY + (i % 2 === 1 ? -28 : 24);
    const x = cx - cardW / 2;
    const y = cy - cardH / 2;

    const iconInner = nd.sprite_uri
      ? `<image class="spriteImg" href="${{nd.sprite_uri}}" x="${{-cardW/2 + 20}}" y="${{-cardH/2 + 16}}" width="72" height="72" preserveAspectRatio="xMidYMid meet" />`
      : `<rect x="${{-cardW/2 + 24}}" y="${{-cardH/2 + 22}}" width="60" height="60" rx="16"
              fill="rgba(0,240,255,0.12)" stroke="#00F0FF" stroke-opacity="0.6" stroke-width="1.8" class="iconBg" />
         <g transform="translate(${{-cardW/2 + 40}}, ${{-cardH/2 + 38}}) scale(1.18)" fill="none" stroke="#00F0FF" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" class="iconPath">
           ${{nd.icon_svg}}
         </g>`;

    const g = document.createElementNS(ns, "g");
    g.setAttribute("transform", `translate(${{cx}}, ${{cy}})`);
    g.innerHTML = `
      <g class="cardInner">
        <rect x="${{-cardW/2}}" y="${{-cardH/2}}" width="${{cardW}}" height="${{cardH}}" rx="22"
              fill="#0B1324" fill-opacity="0.94" stroke="#00F0FF" stroke-opacity="0.45" stroke-width="2" class="cardBox" />
        ${{iconInner}}
        <text x="${{-cardW/2 + 24}}" y="22" fill="#F8FAFC" font-size="24" font-weight="800">${{nd.title}}</text>
        <text x="${{-cardW/2 + 24}}" y="52" fill="#94A3B8" font-size="16.5" font-weight="600">${{nd.subtitle}}</text>
        <text x="${{cardW/2 - 26}}" y="${{-cardH/2 + 42}}" text-anchor="end" fill="#64748B" font-size="14" font-weight="800">0${{i+1}}</text>
        <!-- Node emerald verified checkmark pill -->
        <g class="nodeDone" opacity="0">
          <circle cx="${{cardW/2 - 32}}" cy="${{cardH/2 - 32}}" r="16" fill="rgba(16,185,129,0.22)" stroke="#10B981" stroke-width="2" />
          <path class="chkPath" d="M ${{cardW/2 - 39}} ${{cardH/2 - 32}} L ${{cardW/2 - 34}} ${{cardH/2 - 27}} L ${{cardW/2 - 25}} ${{cardH/2 - 37}}"
                fill="none" stroke="#10B981" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="24" stroke-dashoffset="24" />
        </g>
      </g>
    `;
    nodeG.appendChild(g);
    nodeEls.push({{ g, cx, cy, x, y, inner: g.querySelector(".cardInner"), box: g.querySelector(".cardBox"), doneG: g.querySelector(".nodeDone"), chk: g.querySelector(".chkPath"), sprite: g.querySelector(".spriteImg") }});
  }});

  for (let i = 0; i < N - 1; i++) {{
    const a = nodeEls[i], b = nodeEls[i + 1];
    const x1 = a.cx + cardW / 2, y1 = a.cy;
    const x2 = b.cx - cardW / 2, y2 = b.cy;
    const mx = (x1 + x2) / 2;
    const d = `M ${{x1}} ${{y1}} C ${{mx}} ${{y1}}, ${{mx}} ${{y2}}, ${{x2}} ${{y2}}`;

    const bgPath = document.createElementNS(ns, "path");
    bgPath.setAttribute("d", d);
    bgPath.setAttribute("fill", "none");
    bgPath.setAttribute("stroke", "rgba(0,240,255,0.16)");
    bgPath.setAttribute("stroke-width", "4");
    connG.appendChild(bgPath);

    const fgPath = document.createElementNS(ns, "path");
    fgPath.setAttribute("d", d);
    fgPath.setAttribute("fill", "none");
    fgPath.setAttribute("stroke", "url(#lineGrad)");
    fgPath.setAttribute("stroke-width", "4");
    fgPath.setAttribute("stroke-linecap", "round");
    fgPath.setAttribute("filter", "url(#glow)");
    const len = fgPath.getTotalLength();
    fgPath.style.strokeDasharray = len;
    fgPath.style.strokeDashoffset = len;
    connG.appendChild(fgPath);

    const dot = document.createElementNS(ns, "circle");
    dot.setAttribute("r", "7");
    dot.setAttribute("fill", "#00F0FF");
    dot.setAttribute("opacity", "0");
    packG.appendChild(dot);

    edgeEls.push({{ fg: fgPath, len, dot }});
  }}

  window.renderAt = function(t, dur) {{
    const u = clamp(t / Math.max(0.01, dur));
    const headP = easeOutCubic(t / 0.45);
    document.getElementById("header").style.opacity = headP;
    document.getElementById("header").style.transform = `translateY(${{((1 - headP) * 20).toFixed(1)}}px)`;

    // Staggered spring-in for all pipeline nodes (0.15s..1.1s)
    nodeEls.forEach((nd, i) => {{
      const t0 = 0.15 + i * 0.14;
      const p = clamp((t - t0) / 0.48);
      const sc = 0.78 + 0.22 * easeOutBack(p, 1.35);
      nd.inner.setAttribute("transform", `scale(${{sc.toFixed(4)}})`);
      nd.inner.setAttribute("opacity", easeOutCubic(p).toFixed(3));
    }});

    // Sequential Bezier draw-on + flowing glowing packet wave (starts at 0.75s)
    const waveStart = 0.75;
    const stepDur = Math.max(0.32, (dur - 1.55) / Math.max(1, N));
    nodeEls.forEach((nd, i) => {{
      const arriveT = waveStart + i * stepDur;
      const doneP = clamp((t - arriveT) / 0.35);
      if (doneP > 0) {{
        nd.box.setAttribute("stroke", "#10B981");
        nd.box.setAttribute("stroke-opacity", (0.45 + 0.50 * doneP).toFixed(2));
        nd.doneG.setAttribute("opacity", easeOutCubic(doneP).toFixed(3));
        nd.chk.style.strokeDashoffset = (24 * (1 - easeOutExpo(doneP))).toFixed(1);
      }} else {{
        nd.box.setAttribute("stroke", "#00F0FF");
        nd.box.setAttribute("stroke-opacity", "0.45");
        nd.doneG.setAttribute("opacity", "0");
      }}
      if (nd.sprite) {{
        const bob = Math.sin(t * 3.0 + i * 1.1) * 4.5;
        nd.sprite.setAttribute("transform", `translate(0, ${{bob.toFixed(2)}})`);
      }}
    }});

    edgeEls.forEach((ed, i) => {{
      const eStart = waveStart + i * stepDur;
      const ep = clamp((t - eStart) / stepDur);
      ed.fg.style.strokeDashoffset = (ed.len * (1 - easeOutCubic(ep))).toFixed(1);
      if (ep > 0.02 && ep < 0.99) {{
        const pt = ed.fg.getPointAtLength(ed.len * easeCosine(ep));
        ed.dot.setAttribute("cx", pt.x.toFixed(1));
        ed.dot.setAttribute("cy", pt.y.toFixed(1));
        ed.dot.setAttribute("opacity", "1");
      }} else {{
        ed.dot.setAttribute("opacity", "0");
      }}
    }});

    // Rolling odometer metric card
    const mStart = waveStart + 0.35;
    const mIn = easeOutBack(clamp((t - mStart) / 0.50), 1.25);
    const mBar = document.getElementById("metricBar");
    mBar.style.opacity = easeOutCubic((t - mStart) / 0.35);
    mBar.style.transform = `translateX(-50%) scale(${{(0.84 + 0.16 * mIn).toFixed(4)}})`;

    const rollP = easeOutExpo(clamp((t - mStart) / Math.max(0.8, dur - mStart - 0.55)));
    const curVal = CFG.metric_target * rollP;
    document.getElementById("metricVal").textContent = `${{CFG.metric_prefix}}${{curVal.toFixed(CFG.metric_decimals)}}${{CFG.metric_suffix}}`;
    document.getElementById("mRing").style.strokeDashoffset = (126 * (1 - rollP)).toFixed(1);
    const chkP = easeOutExpo(clamp((rollP - 0.65) / 0.35));
    document.getElementById("mCheck").style.strokeDashoffset = (32 * (1 - chkP)).toFixed(1);
  }};
</script>
</body>
</html>
"""


def build_svg_stinger_html(spec: SvgStingerSpec, profile_img: Optional[Path] = None) -> str:
    """
    After Effects-style kinetic chapter/channel bumper (~1.6s–2.4s).
    Features giant kinetic watermark number, neon speed-lines, orbital icon medallion
    (using either crisp 3D Gemini sprite PNG or built-in vector icon), masked kinetic title reveal, and laser underline sweep.
    """
    prof_uri = _file_to_data_uri(profile_img)
    sprite_uri = _file_to_data_uri(spec.sprite_path)
    icon_svg = _SVG_ICON_PATHS.get(spec.icon, _SVG_ICON_PATHS["chat"])
    medallion_center_html = (
        f'<img id="sprite3d" src="{sprite_uri}" style="position:absolute; width:146px; height:146px; object-fit:contain; filter:drop-shadow(0 0 22px {spec.accent}AA) drop-shadow(0 12px 24px rgba(0,0,0,0.7)); z-index:3;" />'
        if sprite_uri else ""
    )
    svg_glyph_style = ' style="display:none;"' if sprite_uri else ""
    cfg_json = json.dumps({
        "index_label": spec.index_label,
        "eyebrow": spec.eyebrow,
        "title": spec.title,
        "subtitle": spec.subtitle,
        "accent": spec.accent,
        "accent2": spec.accent2,
        "has_sprite": bool(sprite_uri),
    })

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1920px; height: 1080px; overflow: hidden;
    background: #050B14;
    font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
    color: #F8FAFC;
  }}
  #stage {{
    position: relative; width: 1920px; height: 1080px; overflow: hidden;
    background:
      radial-gradient(880px 520px at 36% 45%, {spec.accent}24, transparent 70%),
      radial-gradient(760px 440px at 74% 52%, {spec.accent2}1C, transparent 72%),
      linear-gradient(rgba(0, 240, 255, 0.038) 1px, transparent 1px),
      linear-gradient(90deg, rgba(0, 240, 255, 0.038) 1px, transparent 1px),
      #050B14;
    background-size: 100% 100%, 100% 100%, 64px 64px, 64px 64px, 100% 100%;
  }}
  svg#fxSvg {{ position: absolute; inset: 0; width: 1920px; height: 1080px; }}
  #bgIndex {{
    position: absolute; right: 110px; top: 120px;
    font-size: 380px; font-weight: 900; line-height: 0.9;
    letter-spacing: -0.05em;
    color: transparent;
    -webkit-text-stroke: 3px {spec.accent}3A;
    text-shadow: 0 0 60px {spec.accent}22;
    user-select: none;
  }}
  #wmBadge {{
    position: absolute; top: 52px; right: 64px;
    width: 58px; height: 58px; border-radius: 50%; object-fit: cover;
    border: 2px solid #00F0FF; box-shadow: 0 0 20px rgba(0, 240, 255, 0.35);
    display: {"block" if prof_uri else "none"};
  }}
  #contentRow {{
    position: absolute; left: 160px; right: 160px; top: 245px;
    display: flex; align-items: center; gap: 62px;
  }}
  #iconCard {{
    position: relative; width: 224px; height: 224px; flex-shrink: 0;
    display: flex; align-items: center; justify-content: center;
  }}
  #textCol {{ flex: 1; min-width: 0; }}
  #eyebrow {{
    display: inline-flex; align-items: center; gap: 12px;
    padding: 9px 24px; border-radius: 999px;
    font-size: 20px; font-weight: 800; letter-spacing: 0.13em; text-transform: uppercase;
    color: {spec.accent};
    background: rgba(11, 19, 36, 0.90);
    border: 2px solid {spec.accent}AA;
    box-shadow: 0 0 26px {spec.accent}30;
    margin-bottom: 24px;
  }}
  #eyDot {{ width: 11px; height: 11px; border-radius: 50%; background: {spec.accent2}; box-shadow: 0 0 12px {spec.accent2}; }}
  .maskBox {{ overflow: hidden; padding: 4px 0; }}
  #title {{
    font-size: 78px; font-weight: 900; letter-spacing: -0.025em; line-height: 1.06;
    text-shadow: 0 10px 30px rgba(0, 0, 0, 0.72);
    margin-bottom: 22px;
  }}
  #laserWrap {{
    width: 640px; height: 6px; border-radius: 999px; overflow: hidden;
    background: rgba(255, 255, 255, 0.08); margin-bottom: 24px;
  }}
  #laserBar {{
    width: 100%; height: 100%;
    background: linear-gradient(90deg, {spec.accent}, {spec.accent2});
    transform-origin: left center;
    box-shadow: 0 0 20px {spec.accent};
  }}
  #subtitle {{
    font-size: 30px; font-weight: 600; color: #CBD5E1; line-height: 1.3;
    max-width: 1180px;
  }}
</style>
</head>
<body>
<div id="stage">
  <div id="bgIndex"></div>
  <img id="wmBadge" src="{prof_uri}" alt="" />

  <svg id="fxSvg" viewBox="0 0 1920 1080">
    <defs>
      <filter id="glow" x="-40%" y="-40%" width="180%" height="180%">
        <feGaussianBlur stdDeviation="5" result="b" />
        <feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge>
      </filter>
      <linearGradient id="speedGrad" x1="0%" y1="0%" x2="100%" y2="0%">
        <stop offset="0%" stop-color="{spec.accent}" stop-opacity="0" />
        <stop offset="55%" stop-color="{spec.accent}" stop-opacity="0.85" />
        <stop offset="100%" stop-color="{spec.accent2}" stop-opacity="0" />
      </linearGradient>
    </defs>
    <!-- Kinetic horizontal speed streaks -->
    <g id="speedLines" filter="url(#glow)">
      <rect id="sl1" x="-500" y="168" width="520" height="3" rx="2" fill="url(#speedGrad)" />
      <rect id="sl2" x="-680" y="758" width="680" height="3.5" rx="2" fill="url(#speedGrad)" />
      <rect id="sl3" x="-420" y="810" width="420" height="2" rx="1" fill="url(#speedGrad)" />
    </g>
    <g id="sparks"></g>
  </svg>

  <div id="contentRow">
    <div id="iconCard">
      <svg width="224" height="224" viewBox="0 0 224 224">
        <defs>
          <filter id="iglow" x="-40%" y="-40%" width="180%" height="180%">
            <feGaussianBlur stdDeviation="5" result="b" />
            <feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge>
          </filter>
        </defs>
        <circle id="ping" cx="112" cy="112" r="78" fill="none" stroke="{spec.accent}" stroke-width="2.5" opacity="0" />
        <g id="orbitOuter" transform="translate(112, 112)">
          <circle r="102" fill="none" stroke="{spec.accent}" stroke-opacity="0.45" stroke-width="2.5" stroke-dasharray="68 24 16 24" />
        </g>
        <g id="orbitInner" transform="translate(112, 112)" filter="url(#iglow)">
          <circle r="86" fill="rgba(11,19,36,0.92)" stroke="{spec.accent}" stroke-width="3" stroke-dasharray="130 34" />
        </g>
        <g id="iconGlyph"{svg_glyph_style} transform="translate(64, 64) scale(4.0)" fill="none" stroke="#F8FAFC" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" filter="url(#iglow)">
          {icon_svg}
        </g>
      </svg>
      {medallion_center_html}
    </div>
    <div id="textCol">
      <div id="eyebrow"><span id="eyDot"></span><span id="eyText"></span></div>
      <div class="maskBox"><div id="title"></div></div>
      <div id="laserWrap"><div id="laserBar"></div></div>
      <div class="maskBox"><div id="subtitle"></div></div>
    </div>
  </div>
</div>

<script>
  const CFG = {cfg_json};
  {_SHARED_JS_EASING}

  document.getElementById("bgIndex").textContent = CFG.index_label;
  document.getElementById("eyText").textContent = CFG.eyebrow;
  document.getElementById("title").textContent = CFG.title;
  document.getElementById("subtitle").textContent = CFG.subtitle;

  const spG = document.getElementById("sparks");
  const sparks = [];
  let seed = 909;
  const rnd = () => {{ seed = (seed * 16807) % 2147483647; return (seed - 1) / 2147483646; }};
  for (let i = 0; i < 20; i++) {{
    const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    c.setAttribute("r", (2.0 + rnd() * 3.5).toFixed(1));
    c.setAttribute("fill", rnd() < 0.4 ? CFG.accent2 : CFG.accent);
    c.setAttribute("filter", "url(#glow)");
    spG.appendChild(c);
    sparks.push({{ el: c, x0: rnd()*1920, y0: 90 + rnd()*760, vx: 90 + rnd()*180, ph: rnd()*6.28, a: 0.22 + rnd()*0.45 }});
  }}

  window.renderAt = function(t, dur) {{
    const u = clamp(t / Math.max(0.01, dur));

    // Giant kinetic watermark index glide
    const idxP = easeOutExpo(clamp(t / 0.55));
    document.getElementById("bgIndex").style.opacity = (0.85 * idxP).toFixed(3);
    document.getElementById("bgIndex").style.transform = `translateX(${{((1 - idxP) * 140 - u * 28).toFixed(1)}}px)`;

    // Orbital icon medallion pop & continuous spin
    const icP = easeOutBack(clamp(t / 0.45), 1.45);
    document.getElementById("iconCard").style.transform = `scale(${{(0.55 + 0.45 * icP).toFixed(4)}})`;
    document.getElementById("iconCard").style.opacity = easeOutCubic(t / 0.28).toFixed(3);
    document.getElementById("orbitOuter").setAttribute("transform", `translate(112, 112) rotate(${{(t * 48).toFixed(2)}})`);
    document.getElementById("orbitInner").setAttribute("transform", `translate(112, 112) rotate(${{(-t * 72).toFixed(2)}})`);

    const pU = clamp((t - 0.14) / 0.85);
    document.getElementById("ping").setAttribute("r", (82 + 46 * easeOutExpo(pU)).toFixed(1));
    document.getElementById("ping").setAttribute("opacity", ((1 - pU) * 0.85).toFixed(3));
    const sp3d = document.getElementById("sprite3d");
    if (sp3d) {{
      const bobY = Math.sin(t * 3.4) * 6.5;
      const rock = Math.sin(t * 2.2) * 3.2;
      sp3d.style.transform = `translateY(${{bobY.toFixed(2)}}px) rotate(${{rock.toFixed(2)}}deg)`;
    }}

    // Kinetic text reveals
    const eyP = easeOutExpo(clamp((t - 0.08) / 0.34));
    document.getElementById("eyebrow").style.opacity = eyP.toFixed(3);
    document.getElementById("eyebrow").style.transform = `translateX(${{((1 - eyP) * -44).toFixed(1)}}px)`;

    const tiP = easeOutExpo(clamp((t - 0.15) / 0.42));
    document.getElementById("title").style.opacity = clamp(tiP * 1.4).toFixed(3);
    document.getElementById("title").style.transform = `translateY(${{((1 - tiP) * 84).toFixed(1)}}px)`;

    const laP = easeOutExpo(clamp((t - 0.24) / 0.48));
    document.getElementById("laserBar").style.transform = `scaleX(${{laP.toFixed(4)}})`;

    const subP = easeOutCubic(clamp((t - 0.30) / 0.38));
    document.getElementById("subtitle").style.opacity = subP.toFixed(3);
    document.getElementById("subtitle").style.transform = `translateY(${{((1 - subP) * 32).toFixed(1)}}px)`;

    // Speed lines sweeping cleanly left -> right
    const s1 = easeOutCubic(clamp(t / 1.10));
    const s2 = easeOutCubic(clamp((t - 0.12) / 1.25));
    const s3 = easeOutCubic(clamp((t - 0.22) / 1.15));
    document.getElementById("sl1").setAttribute("x", (-520 + 2650 * s1).toFixed(1));
    document.getElementById("sl2").setAttribute("x", (-680 + 2800 * s2).toFixed(1));
    document.getElementById("sl3").setAttribute("x", (-420 + 2500 * s3).toFixed(1));

    // Floating horizontal motion sparks
    sparks.forEach((sp) => {{
      const x = (sp.x0 + t * sp.vx) % 1920;
      const y = sp.y0 + Math.sin(t * 3.0 + sp.ph) * 8;
      sp.el.setAttribute("cx", x.toFixed(1));
      sp.el.setAttribute("cy", y.toFixed(1));
      sp.el.setAttribute("opacity", (sp.a * (0.6 + 0.4 * Math.sin(t * 4.0 + sp.ph))).toFixed(3));
    }});
  }};
</script>
</body>
</html>
"""


def build_svg_impact_grid_html(spec: SvgImpactGridSpec, profile_img: Optional[Path] = None) -> str:
    """
    After Effects-style animated KPI & Results Dashboard (3 or 4 cards) with
    radial SVG progress rings, rolling odometers, emerald checkmarks, and pulse ribbon.
    """
    prof_uri = _file_to_data_uri(profile_img)
    cards_data = [
        {
            "target": c.target_value,
            "prefix": c.prefix,
            "suffix": c.suffix,
            "decimals": c.decimals,
            "title": c.title,
            "subtitle": c.subtitle,
            "accent": c.accent,
            "icon_svg": _SVG_ICON_PATHS.get(c.icon, _SVG_ICON_PATHS["bolt"]),
            "sprite_uri": _file_to_data_uri(c.sprite_path),
        }
        for c in spec.cards[:4]
    ]
    cfg_json = json.dumps({
        "eyebrow": spec.eyebrow,
        "title": spec.title,
        "cards": cards_data,
        "footer_note": spec.footer_note,
    })

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1920px; height: 1080px; overflow: hidden;
    background: #050B14;
    font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
    color: #F8FAFC;
  }}
  #stage {{
    position: relative; width: 1920px; height: 1080px; overflow: hidden;
    background:
      radial-gradient(960px 560px at 50% 42%, rgba(0, 240, 255, 0.14), transparent 72%),
      radial-gradient(740px 420px at 50% 72%, rgba(16, 185, 129, 0.11), transparent 72%),
      linear-gradient(rgba(0, 240, 255, 0.035) 1px, transparent 1px),
      linear-gradient(90deg, rgba(0, 240, 255, 0.035) 1px, transparent 1px),
      #050B14;
    background-size: 100% 100%, 100% 100%, 64px 64px, 64px 64px, 100% 100%;
  }}
  #header {{
    position: absolute; top: 72px; left: 96px; right: 96px;
    display: flex; align-items: center; justify-content: space-between;
  }}
  #eyebrow {{
    display: inline-flex; align-items: center; gap: 10px;
    padding: 7px 22px; border-radius: 999px; font-size: 18px; font-weight: 800;
    letter-spacing: 0.11em; text-transform: uppercase; color: #00F0FF;
    background: rgba(0, 240, 255, 0.10); border: 1.5px solid rgba(0, 240, 255, 0.65);
    margin-bottom: 14px;
  }}
  #title {{ font-size: 48px; font-weight: 900; letter-spacing: -0.02em; }}
  #wmBadge {{
    width: 66px; height: 66px; border-radius: 50%; object-fit: cover;
    border: 2px solid #00F0FF; box-shadow: 0 0 24px rgba(0, 240, 255, 0.36);
    display: {"block" if prof_uri else "none"};
  }}
  #cardsRow {{
    position: absolute; top: 274px; left: 96px; right: 96px;
    display: grid; grid-template-columns: repeat({len(cards_data)}, 1fr); gap: 32px;
  }}
  .kpiCard {{
    position: relative; padding: 34px 30px 36px; border-radius: 24px;
    background: rgba(11, 19, 36, 0.94);
    border: 2px solid rgba(0, 240, 255, 0.38);
    box-shadow: 0 20px 52px rgba(0, 0, 0, 0.62);
    display: flex; flex-direction: column; align-items: flex-start;
    overflow: hidden;
  }}
  .cardTop {{ width: 100%; display: flex; align-items: center; justify-content: space-between; margin-bottom: 24px; }}
  .kpiVal {{
    font-family: Consolas, "Cascadia Code", monospace;
    font-size: 64px; font-weight: 900; line-height: 1.0; margin-bottom: 14px;
    letter-spacing: -0.02em;
  }}
  .kpiTitle {{ font-size: 25px; font-weight: 800; color: #F8FAFC; margin-bottom: 8px; }}
  .kpiSub {{ font-size: 18px; font-weight: 600; color: #94A3B8; line-height: 1.35; }}
  #footerRibbon {{
    position: absolute; left: 96px; right: 96px; top: 752px;
    display: flex; align-items: center; justify-content: center; gap: 16px;
    padding: 16px 32px; border-radius: 16px;
    background: rgba(11, 19, 36, 0.90); border: 1.5px solid rgba(16, 185, 129, 0.55);
    box-shadow: 0 0 28px rgba(16, 185, 129, 0.18);
  }}
  #footDot {{ width: 12px; height: 12px; border-radius: 50%; background: #10B981; box-shadow: 0 0 14px #10B981; }}
  #footTxt {{ font-size: 19px; font-weight: 800; letter-spacing: 0.10em; color: #E2E8F0; text-transform: uppercase; }}
</style>
</head>
<body>
<div id="stage">
  <div id="header">
    <div>
      <div id="eyebrow"></div>
      <div id="title"></div>
    </div>
    <img id="wmBadge" src="{prof_uri}" alt="" />
  </div>
  <div id="cardsRow"></div>
  <div id="footerRibbon"><span id="footDot"></span><span id="footTxt"></span></div>
</div>

<script>
  const CFG = {cfg_json};
  {_SHARED_JS_EASING}

  document.getElementById("eyebrow").textContent = CFG.eyebrow;
  document.getElementById("title").textContent = CFG.title;
  document.getElementById("footTxt").textContent = CFG.footer_note;

  const row = document.getElementById("cardsRow");
  const cardEls = [];
  CFG.cards.forEach((c, idx) => {{
    const el = document.createElement("div");
    el.className = "kpiCard";
    el.style.borderColor = c.accent + "70";
    const centerGraphic = c.sprite_uri
      ? `<image class="cardSprite" href="${{c.sprite_uri}}" x="14" y="14" width="50" height="50" preserveAspectRatio="xMidYMid meet" />`
      : `<g transform="translate(23, 23) scale(1.33)" fill="none" stroke="${{c.accent}}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${{c.icon_svg}}</g>`;
    el.innerHTML = `
      <div class="cardTop">
        <svg width="78" height="78" viewBox="0 0 78 78">
          <circle cx="39" cy="39" r="34" fill="${{c.accent}}18" stroke="rgba(255,255,255,0.12)" stroke-width="3" />
          <circle class="ringProg" cx="39" cy="39" r="34" fill="none" stroke="${{c.accent}}" stroke-width="3.6"
                  stroke-linecap="round" transform="rotate(-90 39 39)" stroke-dasharray="214" stroke-dashoffset="214" />
          ${{centerGraphic}}
        </svg>
        <svg width="36" height="36" viewBox="0 0 36 36" class="chkWrap" opacity="0">
          <circle cx="18" cy="18" r="15" fill="rgba(16,185,129,0.20)" stroke="#10B981" stroke-width="2" />
          <path class="chkPath" d="M 11 18.5 L 16 23.5 L 25.5 13.5" fill="none" stroke="#10B981" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="24" stroke-dashoffset="24" />
        </svg>
      </div>
      <div class="kpiVal" style="color:${{c.accent}}">0</div>
      <div class="kpiTitle">${{c.title}}</div>
      <div class="kpiSub">${{c.subtitle}}</div>
    `;
    row.appendChild(el);
    cardEls.push({{
      el, cfg: c,
      ring: el.querySelector(".ringProg"),
      val: el.querySelector(".kpiVal"),
      chkW: el.querySelector(".chkWrap"),
      chkP: el.querySelector(".chkPath"),
      sprite: el.querySelector(".cardSprite"),
    }});
  }});

  window.renderAt = function(t, dur) {{
    const hp = easeOutCubic(t / 0.40);
    document.getElementById("header").style.opacity = hp.toFixed(3);
    document.getElementById("header").style.transform = `translateY(${{((1 - hp) * 20).toFixed(1)}}px)`;

    cardEls.forEach((cd, i) => {{
      const t0 = 0.16 + i * 0.16;
      const inP = clamp((t - t0) / 0.50);
      const sc = 0.80 + 0.20 * easeOutBack(inP, 1.32);
      const ty = (1 - easeOutCubic(inP)) * 34;
      cd.el.style.opacity = easeOutCubic(inP).toFixed(3);
      cd.el.style.transform = `translateY(${{ty.toFixed(1)}}px) scale(${{sc.toFixed(4)}})`;

      const rollP = easeOutExpo(clamp((t - (t0 + 0.10)) / 1.15));
      const cur = cd.cfg.target * rollP;
      cd.val.textContent = `${{cd.cfg.prefix}}${{cur.toFixed(cd.cfg.decimals)}}${{cd.cfg.suffix}}`;
      cd.ring.style.strokeDashoffset = (214 * (1 - rollP)).toFixed(1);

      const cp = easeOutExpo(clamp((t - (t0 + 0.72)) / 0.36));
      cd.chkW.setAttribute("opacity", cp.toFixed(3));
      cd.chkP.style.strokeDashoffset = (24 * (1 - cp)).toFixed(1);
      if (cd.sprite) {{
        const bob = Math.sin(t * 3.1 + i * 1.3) * 3.2;
        cd.sprite.setAttribute("transform", `translate(0, ${{bob.toFixed(2)}})`);
      }}
    }});

    const fp = easeOutCubic(clamp((t - 0.85) / 0.45));
    const fr = document.getElementById("footerRibbon");
    fr.style.opacity = fp.toFixed(3);
    fr.style.transform = `translateY(${{((1 - fp) * 22).toFixed(1)}}px)`;
  }};
</script>
</body>
</html>
"""


def build_svg_overlay_html(spec: SvgMetricOverlaySpec | SvgCheckToastSpec) -> str:
    """Transparent 1920x1080 RGBA vector sticker (rolling metric counter OR animated SVG checkmark toast)."""
    if isinstance(spec, SvgMetricOverlaySpec):
        cfg = {
            "kind": "metric",
            "label": spec.label,
            "target": spec.target_value,
            "prefix": spec.prefix,
            "suffix": spec.suffix,
            "decimals": spec.decimals,
            "subtitle": spec.subtitle,
            "pos": spec.pos,
            "accent": spec.accent,
        }
    else:
        cfg = {
            "kind": "toast",
            "title": spec.title,
            "subtitle": spec.subtitle,
            "pos": spec.pos,
            "accent": spec.accent,
        }

    cfg_json = json.dumps(cfg)
    pos_css = {
        "bottom_right": "right: 92px; bottom: 158px;",
        "top_left": "left: 92px; top: 82px;",
        "bottom_left": "left: 92px; bottom: 162px;",
    }.get(cfg["pos"], "right: 92px; bottom: 158px;")

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1920px; height: 1080px; overflow: hidden;
    background: transparent !important;
    font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
    color: #F8FAFC;
  }}
  #card {{
    position: absolute; {pos_css}
    display: inline-flex; align-items: center; gap: 18px;
    padding: 16px 26px; border-radius: 16px;
    background: rgba(11, 19, 36, 0.94);
    border: 2px solid {cfg["accent"]};
    box-shadow: 0 0 30px rgba(0, 240, 255, 0.24), 0 16px 38px rgba(0, 0, 0, 0.65);
  }}
  #val {{ font-family: Consolas, monospace; font-size: 36px; font-weight: 900; color: {cfg["accent"]}; line-height: 1.0; }}
  #lbl {{ font-size: 12px; font-weight: 800; letter-spacing: 0.11em; text-transform: uppercase; color: #94A3B8; margin-bottom: 3px; }}
  #sub {{ font-size: 15px; font-weight: 600; color: #CBD5E1; margin-top: 3px; }}
  #tTitle {{ font-size: 21px; font-weight: 800; color: #F8FAFC; }}
</style>
</head>
<body>
<div id="card">
  <svg width="50" height="50" viewBox="0 0 50 50">
    <circle cx="25" cy="25" r="21" fill="rgba(16,185,129,0.12)" stroke="rgba(255,255,255,0.16)" stroke-width="3" />
    <circle id="ring" cx="25" cy="25" r="21" fill="none" stroke="{cfg["accent"]}" stroke-width="3.2" stroke-linecap="round" transform="rotate(-90 25 25)" stroke-dasharray="132" stroke-dashoffset="132" />
    <path id="chk" d="M 15.5 25.5 L 22 32 L 35 18.5" fill="none" stroke="#F8FAFC" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="34" stroke-dashoffset="34" />
  </svg>
  <div id="textWrap"></div>
</div>
<script>
  const CFG = {cfg_json};
  {_SHARED_JS_EASING}
  const tw = document.getElementById("textWrap");
  if (CFG.kind === "metric") {{
    tw.innerHTML = `<div id="lbl">${{CFG.label}}</div><div id="val">0</div><div id="sub">${{CFG.subtitle}}</div>`;
  }} else {{
    tw.innerHTML = `<div id="tTitle">${{CFG.title}}</div>${{CFG.subtitle ? `<div id="sub">${{CFG.subtitle}}</div>` : ""}}`;
  }}
  const card = document.getElementById("card");
  window.renderAt = function(t, dur) {{
    const u = clamp(t / Math.max(0.01, dur));
    let alpha = 1, sc = 1;
    if (u < 0.22) {{
      const p = u / 0.22;
      alpha = easeOutCubic(p);
      sc = 0.80 + 0.20 * easeOutBack(p, 1.35);
    }} else if (u > 0.84) {{
      const p = (1 - u) / 0.16;
      alpha = easeCosine(p);
      sc = 0.90 + 0.10 * alpha;
    }}
    card.style.opacity = alpha.toFixed(3);
    card.style.transform = `scale(${{sc.toFixed(4)}})`;
    const rp = easeOutExpo(clamp(u / 0.62));
    document.getElementById("ring").style.strokeDashoffset = (132 * (1 - rp)).toFixed(1);
    document.getElementById("chk").style.strokeDashoffset = (34 * (1 - easeOutExpo(clamp((u - 0.16) / 0.34)))).toFixed(1);
    if (CFG.kind === "metric") {{
      const cur = CFG.target * rp;
      document.getElementById("val").textContent = `${{CFG.prefix}}${{cur.toFixed(CFG.decimals)}}${{CFG.suffix}}`;
    }}
  }};
</script>
</body>
</html>
"""


# ==============================================================================
# 4. CHAPTER RENDERERS & TRANSPARENT OVERLAY COMPOSITING
# ==============================================================================

def _open_ffmpeg_writer(out_mp4: Path, fps: int = 30, crf: int = 16) -> subprocess.Popen:
    return subprocess.Popen(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "rawvideo", "-vcodec", "rawvideo",
            "-pix_fmt", "bgr24", "-s", f"{OUT_W}x{OUT_H}", "-r", str(fps),
            "-i", "-",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p",
            str(out_mp4),
        ],
        stdin=subprocess.PIPE,
    )


def render_svg_chapter_mp4(html: str, out_mp4: Path, n_frames: int, fps: int = 30, renderer: Optional[HeadlessSvgRenderer] = None) -> None:
    """Render any deterministic HTML/SVG scene directly into a crisp 1920x1080 H.264 chapter MP4."""
    dur = n_frames / float(fps)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    own_ctx = renderer is None
    if own_ctx:
        renderer = HeadlessSvgRenderer(OUT_W, OUT_H)
        renderer.__enter__()
    try:
        assert renderer is not None
        renderer.load_html(html, transparent=False)
        proc = _open_ffmpeg_writer(out_mp4, fps=fps)
        assert proc.stdin is not None
        for fi in range(n_frames):
            frame = renderer.capture_bgr(fi / float(fps), dur)
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        if proc.wait() != 0:
            raise RuntimeError(f"FFmpeg encode failed for SVG chapter {out_mp4.name}")
    finally:
        if own_ctx and renderer is not None:
            renderer.__exit__(None, None, None)


def render_svg_single_frame(html: str, t: float, dur: float, transparent: bool = False, renderer: Optional[HeadlessSvgRenderer] = None) -> np.ndarray:
    own_ctx = renderer is None
    if own_ctx:
        renderer = HeadlessSvgRenderer(OUT_W, OUT_H)
        renderer.__enter__()
    try:
        assert renderer is not None
        renderer.load_html(html, transparent=transparent)
        return renderer.capture_bgra(t, dur) if transparent else renderer.capture_bgr(t, dur)
    finally:
        if own_ctx and renderer is not None:
            renderer.__exit__(None, None, None)


def composite_bgra_onto_bgr(dst_bgr: np.ndarray, overlay_bgra: np.ndarray) -> None:
    """Fast in-place alpha composite of a 1920x1080 BGRA vector overlay onto a BGR frame."""
    alpha = overlay_bgra[:, :, 3:4].astype(np.float32) / 255.0
    nz = np.any(overlay_bgra[:, :, 3] > 2, axis=1)
    if not np.any(nz):
        return
    ys = np.where(nz)[0]
    y0, y1 = int(ys[0]), int(ys[-1]) + 1
    xs = np.where(np.any(overlay_bgra[y0:y1, :, 3] > 2, axis=0))[0]
    x0, x1 = int(xs[0]), int(xs[-1]) + 1
    a = alpha[y0:y1, x0:x1]
    fg = overlay_bgra[y0:y1, x0:x1, :3].astype(np.float32)
    bg = dst_bgr[y0:y1, x0:x1].astype(np.float32)
    dst_bgr[y0:y1, x0:x1] = np.clip(bg * (1.0 - a) + fg * a, 0, 255).astype(np.uint8)
