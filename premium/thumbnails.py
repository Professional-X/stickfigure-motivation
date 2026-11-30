"""Premium cinematic thumbnails — v2 (energetic, fitting, randomized).

Layout (1280x720, YouTube standard). Six DISTINCT design variants are rendered
per video; the upload thumbnail is RANDOMLY chosen from them so the channel
shows visual variety run-to-run instead of always the same layout.

Design goals (per user brief):
  - "fitting size, not over-exaggerated": text is FIT TO WIDTH via binary
    search on font size, capped at 84-92px (was 132px in v1 -> oversized).
    Long titles auto-wrap to 2 lines and are fit per-line so nothing overflows.
  - "several designs, random chosen": 6 variants (punch/banner/spotlight/
    stack/split/glow), each visually distinct; pick_primary() random-selects.
  - "enthusiasm": bold accents (red/yellow/orange), high-contrast bands,
    radial vignette, accent bars, glow halos — energetic but balanced.

Variants:
  punch     bottom gradient + yellow accent bar + bottom-center title
  banner    red band across the middle + title in the band (max contrast)
  spotlight radial vignette + center title + red underline
  stack     left-aligned 2-line title upper-left + red L-corner bracket
  split     left black panel (42%) with title + red edge bar, still on right
  glow      darkened still + center title with orange glow halo

Backgrounds cycle through the video's extracted stills (one per variant).
Renders with Pillow (font stroke for outline). Uses DejaVu Sans Bold, present
on the GitHub runner (fonts-dejavu) and in this sandbox.
"""
import math
import os
import random
import shutil
import subprocess
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H = 1280, 720

# Search paths for a heavy sans font (first match wins).
FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "/usr/share/fonts/opentype/urw-base35/NimbusSans-Bold.otf",
]

# Energetic palette (cohesive red/yellow/orange accents on dark + white text).
ACCENT_RED = (210, 47, 47)
ACCENT_YELLOW = (245, 197, 24)
ACCENT_ORANGE = (255, 122, 24)
TEXT_FILL = (255, 255, 255)
TEXT_OUTLINE = (0, 0, 0)
PANEL_DARK = (12, 12, 14)

VARIANTS = ["punch", "banner", "spotlight", "stack", "split", "glow"]


# ----- fonts ------------------------------------------------------------------
def _font_path():
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            return p
    return None


def _load_font(size: int) -> ImageFont.FreeTypeFont:
    p = _font_path()
    if p:
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            pass
    return ImageFont.load_default()


# ----- text layout (fit-to-width, not over-exaggerated) -----------------------
def _text_width(text: str, font: ImageFont.FreeTypeFont, stroke: int) -> int:
    f = font if font else _load_font(40)
    try:
        bb = f.getbbox(text)
    except Exception:
        return 0
    return (bb[2] - bb[0]) + 2 * stroke


def _fit_font_size(text: str, max_w: int, max_size: int,
                   min_size: int = 28, stroke: int = 6) -> int:
    """Largest font size in [min_size, max_size] where `text` fits max_w."""
    fp = _font_path()
    if not fp:
        return max_size
    lo, hi, best = min_size, max_size, min_size
    while lo <= hi:
        mid = (lo + hi) // 2
        try:
            f = ImageFont.truetype(fp, mid)
        except Exception:
            return best
        if _text_width(text, f, stroke) <= max_w:
            best, lo = mid, mid + 1
        else:
            hi = mid - 1
    return best


def _layout_title(text: str, max_w: int, max_size: int,
                  stroke: int = 6, min_size: int = 28) -> tuple[list[str], int]:
    """Return (lines, font_size). Tries single-line fit at max_size; if the
    fit would drop below 60% of max_size AND the title has 2+ words, wraps to
    two lines (split near the middle) and fits each line at max_size."""
    t = " ".join(str(text).upper().split())
    if not t:
        return [t], max_size
    sz = _fit_font_size(t, max_w, max_size, min_size, stroke)
    if sz >= int(max_size * 0.6) or len(t.split()) < 2:
        return [t], sz
    words = t.split()
    mid = len(words) // 2
    l1, l2 = " ".join(words[:mid]), " ".join(words[mid:])
    sz1 = _fit_font_size(l1, max_w, max_size, min_size, stroke)
    sz2 = _fit_font_size(l2, max_w, max_size, min_size, stroke)
    return [l1, l2], min(sz1, sz2)


def _measure_block(draw, lines, font, stroke) -> tuple[int, list[int]]:
    lhs = []
    for ln in lines:
        bb = draw.textbbox((0, 0), ln, font=font, stroke_width=stroke)
        lhs.append(bb[3] - bb[1])
    return sum(lhs) + 10 * (len(lines) - 1), lhs


# ----- draw helpers -----------------------------------------------------------
def _draw_text_centered(draw, lines, cx, cy, font, fill, outline, stroke=6):
    total_h, lhs = _measure_block(draw, lines, font, stroke)
    y = cy - total_h // 2
    for i, ln in enumerate(lines):
        bb = draw.textbbox((0, 0), ln, font=font, stroke_width=stroke)
        tw = bb[2] - bb[0]
        draw.text((cx - tw // 2, y), ln, font=font, fill=fill,
                  stroke_width=stroke, stroke_fill=outline)
        y += lhs[i] + 10


def _draw_text_left(draw, lines, x, cy, font, fill, outline, stroke=6):
    total_h, lhs = _measure_block(draw, lines, font, stroke)
    y = cy - total_h // 2
    for i, ln in enumerate(lines):
        draw.text((x, y), ln, font=font, fill=fill,
                  stroke_width=stroke, stroke_fill=outline)
        y += lhs[i] + 10


def _draw_handle(draw, channel_handle, x=None, y=None):
    if not channel_handle:
        return
    handle = channel_handle if channel_handle.startswith("@") else "@" + channel_handle
    hf = _load_font(32)
    hbbox = draw.textbbox((0, 0), handle, font=hf, stroke_width=3)
    hw = hbbox[2] - hbbox[0]
    px = x if x is not None else (W - 24 - hw)
    py = y if y is not None else (H - 46)
    draw.text((px, py), handle, font=hf, fill=TEXT_FILL,
              stroke_width=3, stroke_fill=TEXT_OUTLINE)


# ----- overlays (numpy-free; built small + resized for speed) -----------------
def _gradient_overlay(img, direction, start_frac, alpha_max):
    """Transparent -> dark gradient. direction: bottom/top/left/right."""
    w, h = img.size
    if direction in ("bottom", "top"):
        col = Image.new("L", (1, h), 0)
        if direction == "bottom":
            start = int(h * start_frac)
            for y in range(start, h):
                col.putpixel((0, y), int(alpha_max * (y - start) / max(h - start, 1)))
        else:
            end = int(h * (1 - start_frac))
            for y in range(end):
                col.putpixel((0, y), int(alpha_max * (1 - y / max(end, 1))))
        alpha = col.resize((w, h))
    else:
        row = Image.new("L", (w, 1), 0)
        if direction == "left":
            end = int(w * (1 - start_frac))
            for x in range(end):
                row.putpixel((x, 0), int(alpha_max * (1 - x / max(end, 1))))
        else:
            start = int(w * start_frac)
            for x in range(start, w):
                row.putpixel((x, 0), int(alpha_max * (x - start) / max(w - start, 1)))
        alpha = row.resize((w, h))
    black = Image.new("L", (w, h), 0)
    grad = Image.merge("RGBA", (black, black, black, alpha))
    return Image.alpha_composite(img.convert("RGBA"), grad)


def _solid_overlay(img, alpha):
    """Flat semi-transparent black overlay (darkens the still for text contrast)."""
    w, h = img.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, alpha))
    return Image.alpha_composite(img.convert("RGBA"), overlay)


def _radial_vignette(img, alpha_max, power=1.5):
    """Radial darkening: clear at center, dark at corners."""
    w, h = img.size
    sw = 90
    sh = max(1, int(sw * h / w))
    small = Image.new("L", (sw, sh), 0)
    cx, cy = sw / 2, sh / 2
    max_r = math.hypot(cx, cy)
    px = small.load()
    for y in range(sh):
        for x in range(sw):
            r = math.hypot(x - cx, y - cy)
            px[x, y] = int(min(alpha_max, alpha_max * (r / max_r) ** power))
    alpha = small.resize((w, h))
    black = Image.new("L", (w, h), 0)
    grad = Image.merge("RGBA", (black, black, black, alpha))
    return Image.alpha_composite(img.convert("RGBA"), grad)


# ----- still extraction + grading (unchanged from v1; pipeline uses these) ----
def extract_still(clip_path: str, out_path: str, t_offset: float = 1.5) -> str:
    """Extract a 1280x720 cover-cropped still from a clip at t_offset seconds."""
    cmd = [
        "ffmpeg", "-y",
        "-ss", f"{t_offset:.2f}",
        "-i", clip_path,
        "-frames:v", "1",
        "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
               "eq=contrast=1.08:saturation=1.10:brightness=-0.02,"
               "colorbalance=rs=-0.05:bs=0.10:rh=0.06:bh=-0.06,vignette",
        out_path,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not os.path.exists(out_path):
        cmd[3] = "0.1"
        res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not os.path.exists(out_path):
        raise RuntimeError(f"still extraction failed: {res.stderr[-300:]}")
    return out_path


def grade_still(still_path: str, out_path: str) -> str:
    """Grade a still IMAGE into a 1280x720 PNG with the cinematic grade."""
    cmd = [
        "ffmpeg", "-y", "-i", still_path, "-frames:v", "1",
        "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,"
               f"crop={W}:{H},"
               "eq=contrast=1.08:saturation=1.10:brightness=-0.02,"
               "colorbalance=rs=-0.05:bs=0.10:rh=0.06:bh=-0.06,vignette",
        out_path,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not os.path.exists(out_path):
        raise RuntimeError(f"grade_still failed: {res.stderr[-300:]}")
    return out_path


# ----- the six design variants -----------------------------------------------
def _v_punch(base, title, channel_handle):
    """Bottom gradient + yellow accent bar + bottom-center title."""
    base = _gradient_overlay(base, "bottom", 0.42, 190)
    draw = ImageDraw.Draw(base)
    lines, sz = _layout_title(title, max_w=W - 180, max_size=92, stroke=7)
    font = _load_font(sz)
    cy = int(H * 0.78)
    total_h, _ = _measure_block(draw, lines, font, 7)
    top_y = cy - total_h // 2
    bar_w = 240
    draw.rectangle([W // 2 - bar_w // 2, top_y - 30, W // 2 + bar_w // 2, top_y - 14],
                   fill=ACCENT_YELLOW)
    _draw_text_centered(draw, lines, W // 2, cy, font, TEXT_FILL, TEXT_OUTLINE, stroke=7)
    _draw_handle(draw, channel_handle)
    return base


def _v_banner(base, title, channel_handle):
    """Red band across the middle + title in the band (max contrast)."""
    base = _solid_overlay(base, 95)
    draw = ImageDraw.Draw(base)
    band_y0, band_y1 = int(H * 0.40), int(H * 0.60)
    draw.rectangle([0, band_y0, W, band_y1], fill=ACCENT_RED)
    # thin yellow rule under the band for energy
    draw.rectangle([0, band_y1, W, band_y1 + 6], fill=ACCENT_YELLOW)
    lines, sz = _layout_title(title, max_w=W - 140, max_size=78, stroke=6)
    font = _load_font(sz)
    _draw_text_centered(draw, lines, W // 2, (band_y0 + band_y1) // 2,
                        font, TEXT_FILL, TEXT_OUTLINE, stroke=6)
    _draw_handle(draw, channel_handle)
    return base


def _v_spotlight(base, title, channel_handle):
    """Radial vignette + center title + red underline."""
    base = _radial_vignette(base, alpha_max=210, power=1.5)
    draw = ImageDraw.Draw(base)
    lines, sz = _layout_title(title, max_w=W - 200, max_size=88, stroke=6)
    font = _load_font(sz)
    cy = int(H * 0.46)
    total_h, lhs = _measure_block(draw, lines, font, 6)
    # red underline below the title block
    uw = 360
    draw.rectangle([W // 2 - uw // 2, cy + total_h // 2 + 14,
                    W // 2 + uw // 2, cy + total_h // 2 + 26], fill=ACCENT_RED)
    _draw_text_centered(draw, lines, W // 2, cy, font, TEXT_FILL, TEXT_OUTLINE, stroke=6)
    _draw_handle(draw, channel_handle)
    return base


def _v_stack(base, title, channel_handle):
    """Left-aligned 2-line title upper-left + red L-corner bracket."""
    base = _gradient_overlay(base, "bottom", 0.50, 160)
    draw = ImageDraw.Draw(base)
    lines, sz = _layout_title(title, max_w=int(W * 0.72), max_size=82, stroke=6)
    font = _load_font(sz)
    x, cy = 56, int(H * 0.30)
    # red L-corner bracket (top-left)
    draw.rectangle([28, 28, 28 + 160, 36], fill=ACCENT_RED)        # horizontal
    draw.rectangle([28, 28, 36, 28 + 120], fill=ACCENT_RED)        # vertical
    _draw_text_left(draw, lines, x, cy, font, TEXT_FILL, TEXT_OUTLINE, stroke=6)
    _draw_handle(draw, channel_handle)
    return base


def _v_split(base, title, channel_handle):
    """Left black panel (42%) with title + red edge bar, still on right."""
    w, h = base.size
    panel_w = int(w * 0.42)
    panel = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    pd = ImageDraw.Draw(panel)
    pd.rectangle([0, 0, panel_w, h], fill=(*PANEL_DARK, 255))
    base = Image.alpha_composite(base.convert("RGBA"), panel)
    draw = ImageDraw.Draw(base)
    # red vertical accent bar at the panel edge
    draw.rectangle([panel_w, 0, panel_w + 8, h], fill=ACCENT_RED)
    lines, sz = _layout_title(title, max_w=panel_w - 80, max_size=66, stroke=6)
    font = _load_font(sz)
    _draw_text_left(draw, lines, 40, h // 2, font, TEXT_FILL, TEXT_OUTLINE, stroke=6)
    # handle in the panel bottom-left
    if channel_handle:
        handle = channel_handle if channel_handle.startswith("@") else "@" + channel_handle
        hf = _load_font(30)
        draw.text((40, h - 56), handle, font=hf, fill=ACCENT_YELLOW,
                  stroke_width=3, stroke_fill=TEXT_OUTLINE)
    return base


def _v_glow(base, title, channel_handle):
    """Darkened still + center title with orange glow halo."""
    base = _solid_overlay(base, 120)
    lines, sz = _layout_title(title, max_w=W - 220, max_size=84, stroke=6)
    font = _load_font(sz)
    cx, cy = W // 2, int(H * 0.46)
    # glow layer: text in orange, blurred, composited twice for strength
    glow = Image.new("RGBA", base.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    _draw_text_centered(gd, lines, cx, cy, font, ACCENT_ORANGE, (0, 0, 0, 0), stroke=10)
    glow = glow.filter(ImageFilter.GaussianBlur(12))
    base = Image.alpha_composite(base, glow)
    base = Image.alpha_composite(base, glow)
    draw = ImageDraw.Draw(base)
    _draw_text_centered(draw, lines, cx, cy, font, TEXT_FILL, TEXT_OUTLINE, stroke=6)
    _draw_handle(draw, channel_handle)
    return base


_VARIANT_FNS = {
    "punch": _v_punch, "banner": _v_banner, "spotlight": _v_spotlight,
    "stack": _v_stack, "split": _v_split, "glow": _v_glow,
}


# ----- public API -------------------------------------------------------------
def render_variant(name: str, still_path: str, title_text: str, out_path: str,
                   channel_handle: str = "") -> str:
    """Render one named variant to out_path."""
    if still_path and os.path.exists(still_path):
        base = Image.open(still_path).convert("RGBA")
    else:
        base = Image.new("RGBA", (W, H), (18, 18, 22, 255))
    if base.size != (W, H):
        base = base.resize((W, H), Image.LANCZOS)
    fn = _VARIANT_FNS.get(name, _v_punch)
    base = fn(base, title_text, channel_handle)
    base.convert("RGB").save(out_path, "PNG", optimize=True)
    print(f"[thumbnail] {name}: {os.path.basename(out_path)} "
          f"({os.path.getsize(out_path) // 1024} KB)")
    return out_path


def render_variants(still_paths: list[str], title_text: str, out_dir: str,
                    channel_handle: str = "") -> list[str]:
    """Render all 6 design variants, each on a different still (cycled).
    Returns the list of variant PNG paths in VARIANTS order."""
    os.makedirs(out_dir, exist_ok=True)
    stills = [s for s in (still_paths or []) if s and os.path.exists(s)]
    if not stills:
        # synthetic dark still if no clips at all
        sp = os.path.join(out_dir, "still_fallback.png")
        Image.new("RGB", (W, H), (18, 18, 22)).save(sp)
        stills = [sp]
    out = []
    for i, name in enumerate(VARIANTS):
        sp = stills[i % len(stills)]
        out_path = os.path.join(out_dir, f"thumbnail_{name}.png")
        render_variant(name, sp, title_text, out_path, channel_handle)
        out.append(out_path)
    return out


def pick_primary(variants: list[str], dest_path: str) -> str:
    """Randomly choose one variant as the upload thumbnail + copy to dest_path.
    Returns the chosen variant path (so the caller can log which design was used)."""
    if not variants:
        raise ValueError("no variants to pick from")
    chosen = random.choice(variants)
    shutil.copy(chosen, dest_path)
    print(f"[thumbnail] primary (random pick): {os.path.basename(chosen)}")
    return chosen
