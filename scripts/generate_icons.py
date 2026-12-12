"""
Generate branded Finding Alpha PWA icons, favicon.svg, and Android Capacitor mipmap launcher icons.
"""
import math
import os
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PUBLIC_DIR = os.path.join(ROOT, "frontend", "public")
PUBLIC_ICONS_DIR = os.path.join(PUBLIC_DIR, "icons")
ANDROID_RES_DIR = os.path.join(ROOT, "frontend", "android", "app", "src", "main", "res")


def _lerp_color(c1, c2, t: float):
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(len(c1)))


def _draw_emblem(size: int, padding_ratio: float = 0.0, round_mask: bool = False, transparent_bg: bool = False) -> Image.Image:
    """Render crisp dark-terminal Finding Alpha emblem at high-res and downsample for anti-aliasing."""
    scale = 4
    S = size * scale
    img = Image.new("RGBA", (S, S), (10, 13, 20, 0 if transparent_bg else 255))
    draw = ImageDraw.Draw(img)

    if not transparent_bg:
        # Subtle vertical radial-like terminal background (#0a0d14 -> #111a2e)
        top_col = (10, 13, 20, 255)
        bot_col = (17, 26, 46, 255)
        for y in range(S):
            col = _lerp_color(top_col, bot_col, y / max(S - 1, 1))
            draw.line([(0, y), (S, y)], fill=col)

    pad = int(S * padding_ratio)
    inner = S - 2 * pad

    # Outer accent border / rounded frame (when not transparent foreground)
    if not transparent_bg:
        r_outer = int(S * 0.18)
        border_col = (37, 99, 235, 90)
        draw.rounded_rectangle(
            [int(S * 0.03), int(S * 0.03), int(S * 0.97), int(S * 0.97)],
            radius=r_outer,
            outline=border_col,
            width=max(2, int(S * 0.014)),
        )

    # Subtle grid lines inside safe zone
    grid_col = (56, 189, 248, 28)
    for frac in (0.32, 0.50, 0.68):
        y = pad + int(inner * frac)
        draw.line([(pad + int(inner * 0.14), y), (pad + int(inner * 0.86), y)], fill=grid_col, width=max(1, int(S * 0.004)))

    # Ascending alpha chart bars & trend arrow in blue -> emerald gradient
    pts = [
        (0.18, 0.72),
        (0.37, 0.56),
        (0.53, 0.64),
        (0.79, 0.28),
    ]
    abs_pts = [(pad + int(inner * px), pad + int(inner * py)) for px, py in pts]

    # Subtle translucent bars beneath the trend points
    bar_w = max(4, int(inner * 0.09))
    bar_bottom = pad + int(inner * 0.80)
    bar_colors = [
        (37, 99, 235, 70),
        (37, 99, 235, 100),
        (16, 185, 129, 95),
        (16, 185, 129, 145),
    ]
    for (bx, by), bcol in zip(abs_pts, bar_colors):
        draw.rounded_rectangle(
            [bx - bar_w // 2, by + int(inner * 0.04), bx + bar_w // 2, bar_bottom],
            radius=max(2, bar_w // 4),
            fill=bcol,
        )

    # Trend line with gradient segments
    line_w = max(4, int(inner * 0.055))
    c_start = (59, 130, 246, 255)   # #3b82f6
    c_end = (16, 185, 129, 255)     # #10b981
    steps_per_seg = 24
    total_segs = len(abs_pts) - 1
    for seg_idx in range(total_segs):
        x0, y0 = abs_pts[seg_idx]
        x1, y1 = abs_pts[seg_idx + 1]
        for s in range(steps_per_seg):
            t0 = (seg_idx + s / steps_per_seg) / total_segs
            t1 = (seg_idx + (s + 1) / steps_per_seg) / total_segs
            sx0 = x0 + (x1 - x0) * (s / steps_per_seg)
            sy0 = y0 + (y1 - y0) * (s / steps_per_seg)
            sx1 = x0 + (x1 - x0) * ((s + 1) / steps_per_seg)
            sy1 = y0 + (y1 - y0) * ((s + 1) / steps_per_seg)
            col = _lerp_color(c_start, c_end, (t0 + t1) / 2.0)
            draw.line([(sx0, sy0), (sx1, sy1)], fill=col, width=line_w)
            r_cap = line_w // 2
            draw.ellipse([sx0 - r_cap, sy0 - r_cap, sx0 + r_cap, sy0 + r_cap], fill=col)

    # Bright emerald arrowhead / peak node
    ex, ey = abs_pts[-1]
    r_node = max(4, int(inner * 0.052))
    draw.ellipse([ex - r_node, ey - r_node, ex + r_node, ey + r_node], fill=(52, 211, 153, 255))

    # Crisp geometric 'FA' badge at top-left
    # Draw stylized 'F' and 'A' vector strokes so no system font dependency exists
    stroke = max(3, int(inner * 0.042))
    fx0 = pad + int(inner * 0.16)
    fy0 = pad + int(inner * 0.16)
    fh = int(inner * 0.22)
    fw = int(inner * 0.13)
    white = (241, 245, 249, 255)
    # F
    draw.line([(fx0, fy0), (fx0, fy0 + fh)], fill=white, width=stroke)
    draw.line([(fx0, fy0), (fx0 + fw, fy0)], fill=white, width=stroke)
    draw.line([(fx0, fy0 + int(fh * 0.48)), (fx0 + int(fw * 0.8), fy0 + int(fh * 0.48))], fill=white, width=stroke)
    # A (Alpha accent)
    ax0 = fx0 + fw + int(inner * 0.06)
    aw = int(inner * 0.15)
    alpha_blue = (96, 165, 250, 255)
    draw.line([(ax0, fy0 + fh), (ax0 + aw // 2, fy0)], fill=alpha_blue, width=stroke)
    draw.line([(ax0 + aw // 2, fy0), (ax0 + aw, fy0 + fh)], fill=alpha_blue, width=stroke)
    draw.line([(ax0 + int(aw * 0.22), fy0 + int(fh * 0.65)), (ax0 + int(aw * 0.78), fy0 + int(fh * 0.65))], fill=alpha_blue, width=stroke)

    out = img.resize((size, size), Image.Resampling.LANCZOS)

    if round_mask:
        mask = Image.new("L", (size, size), 0)
        mdraw = ImageDraw.Draw(mask)
        mdraw.ellipse([0, 0, size - 1, size - 1], fill=255)
        rounded = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        rounded.paste(out, (0, 0), mask)
        return rounded

    return out


def main():
    os.makedirs(PUBLIC_ICONS_DIR, exist_ok=True)

    # 1. PWA & Apple Touch Icons
    _draw_emblem(192, padding_ratio=0.06).save(os.path.join(PUBLIC_ICONS_DIR, "icon-192.png"), "PNG")
    _draw_emblem(512, padding_ratio=0.06).save(os.path.join(PUBLIC_ICONS_DIR, "icon-512.png"), "PNG")
    _draw_emblem(512, padding_ratio=0.20).save(os.path.join(PUBLIC_ICONS_DIR, "icon-maskable-512.png"), "PNG")
    _draw_emblem(180, padding_ratio=0.08).save(os.path.join(PUBLIC_ICONS_DIR, "apple-touch-icon.png"), "PNG")

    # 2. Clean SVG favicon matching the PNG emblem
    favicon_svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#0a0d14"/>
      <stop offset="100%" stop-color="#111a2e"/>
    </linearGradient>
    <linearGradient id="lineGrad" x1="0" y1="1" x2="1" y2="0">
      <stop offset="0%" stop-color="#3b82f6"/>
      <stop offset="100%" stop-color="#10b981"/>
    </linearGradient>
  </defs>
  <rect width="64" height="64" rx="14" fill="url(#bg)"/>
  <rect x="2" y="2" width="60" height="60" rx="12" fill="none" stroke="#2563eb" stroke-opacity="0.35" stroke-width="1.5"/>
  <path d="M11 24 V12 H19 M11 18 H17" fill="none" stroke="#f1f5f9" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M23 24 L27.5 12 L32 24 M24.5 20 H30.5" fill="none" stroke="#60a5fa" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
  <rect x="12" y="45" width="6" height="8" rx="1.5" fill="#2563eb" fill-opacity="0.4"/>
  <rect x="23" y="36" width="6" height="17" rx="1.5" fill="#2563eb" fill-opacity="0.55"/>
  <rect x="34" y="40" width="6" height="13" rx="1.5" fill="#10b981" fill-opacity="0.5"/>
  <rect x="46" y="22" width="6" height="31" rx="1.5" fill="#10b981" fill-opacity="0.7"/>
  <polyline points="15,44 26,34 37,39 49,18" fill="none" stroke="url(#lineGrad)" stroke-width="3.6" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="49" cy="18" r="3.2" fill="#34d399"/>
</svg>
"""
    with open(os.path.join(PUBLIC_DIR, "favicon.svg"), "w", encoding="utf-8") as f:
        f.write(favicon_svg)

    # 3. Android Capacitor launcher mipmaps
    mipmaps = {
        "mipmap-mdpi": (48, 108),
        "mipmap-hdpi": (72, 162),
        "mipmap-xhdpi": (96, 216),
        "mipmap-xxhdpi": (144, 324),
        "mipmap-xxxhdpi": (192, 432),
    }
    for folder, (icon_sz, fg_sz) in mipmaps.items():
        mdir = os.path.join(ANDROID_RES_DIR, folder)
        if not os.path.isdir(mdir):
            continue
        _draw_emblem(icon_sz, padding_ratio=0.06, round_mask=False).save(
            os.path.join(mdir, "ic_launcher.png"), "PNG"
        )
        _draw_emblem(icon_sz, padding_ratio=0.08, round_mask=True).save(
            os.path.join(mdir, "ic_launcher_round.png"), "PNG"
        )
        _draw_emblem(fg_sz, padding_ratio=0.22, round_mask=False, transparent_bg=True).save(
            os.path.join(mdir, "ic_launcher_foreground.png"), "PNG"
        )

    print("Generated PWA icons, favicon.svg, and Android mipmaps successfully.")


if __name__ == "__main__":
    main()
