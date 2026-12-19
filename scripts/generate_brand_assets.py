#!/usr/bin/env python3
"""Generate cohesive SVG brand & subsystem icon assets for ai-audio-pipeline."""

from __future__ import annotations

import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"
DOCS_ASSETS_DIR = ROOT / "docs" / "assets"
ICONS_DIR = DOCS_ASSETS_DIR / "icons"

BG_DARK = "#050a14"
BG_PANEL = "#070d1c"
NEON_CYAN = "#00e5ff"
NEON_BLUE = "#38bdf8"
NEON_GREEN = "#00ff9d"
TEXT_MAIN = "#e6f7ff"
TEXT_MUTED = "#7dd3fc"
WARN_AMBER = "#fbbf24"
MONO_FONT = "'DejaVu Sans Mono', 'Liberation Mono', 'Courier New', monospace"


def hex_points(cx: float, cy: float, r: float, rotate_deg: float = -90.0) -> str:
    """Return SVG polygon points for a regular hexagon."""
    pts = []
    for i in range(6):
        ang = math.radians(rotate_deg + i * 60.0)
        pts.append(f"{cx + r * math.cos(ang):.1f},{cy + r * math.sin(ang):.1f}")
    return " ".join(pts)


def hex_vertices(
    cx: float,
    cy: float,
    r: float,
    rotate_deg: float = -90.0,
) -> list[tuple[float, float]]:
    """Return (x, y) tuples for regular hexagon vertices."""
    verts = []
    for i in range(6):
        ang = math.radians(rotate_deg + i * 60.0)
        verts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    return verts


def glow_defs(prefix: str = "g") -> str:
    """Shared neon glow filters and gradients (zero external dependencies)."""
    return "\n".join(
        [
            "  <defs>",
            f'    <radialGradient id="{prefix}-bg" cx="50%" cy="45%" r="65%">',
            '      <stop offset="0%" stop-color="#0b1a33"/>',
            f'      <stop offset="65%" stop-color="{BG_PANEL}"/>',
            f'      <stop offset="100%" stop-color="{BG_DARK}"/>',
            "    </radialGradient>",
            f'    <linearGradient id="{prefix}-accent" x1="0%" y1="0%" x2="100%" y2="100%">',
            f'      <stop offset="0%" stop-color="{NEON_CYAN}"/>',
            f'      <stop offset="55%" stop-color="{NEON_BLUE}"/>',
            f'      <stop offset="100%" stop-color="{NEON_GREEN}"/>',
            "    </linearGradient>",
            f'    <linearGradient id="{prefix}-bar" x1="0%" y1="100%" x2="0%" y2="0%">',
            f'      <stop offset="0%" stop-color="{NEON_CYAN}"/>',
            f'      <stop offset="100%" stop-color="{NEON_GREEN}"/>',
            "    </linearGradient>",
            f'    <filter id="{prefix}-glow" x="-30%" y="-30%" width="160%" height="160%">',
            '      <feGaussianBlur stdDeviation="5" result="blur"/>',
            "      <feMerge>",
            '        <feMergeNode in="blur"/>',
            '        <feMergeNode in="SourceGraphic"/>',
            "      </feMerge>",
            "    </filter>",
            f'    <filter id="{prefix}-glow-soft" x="-25%" y="-25%" width="150%" height="150%">',
            '      <feGaussianBlur stdDeviation="2.5" result="blur"/>',
            "      <feMerge>",
            '        <feMergeNode in="blur"/>',
            '        <feMergeNode in="SourceGraphic"/>',
            "      </feMerge>",
            "    </filter>",
            f'    <pattern id="{prefix}-grid" width="32" height="32"'
            ' patternUnits="userSpaceOnUse">',
            f'      <path d="M 32 0 L 0 0 0 32" fill="none" stroke="{NEON_CYAN}"'
            ' stroke-opacity="0.08" stroke-width="1"/>',
            "    </pattern>",
            "  </defs>",
        ]
    )


def emblem_group(
    cx: float,
    cy: float,
    scale: float = 1.0,
    prefix: str = "sq",
    stroke_scale: float = 1.0,
) -> str:
    """Precision hexagonal shield + circuit ring + 5-bar waveform core."""
    outer_r = 192 * scale
    inner_r = 144 * scale
    core_r = 98 * scale

    outer_pts = hex_points(cx, cy, outer_r, -90.0)
    inner_pts = hex_points(cx, cy, inner_r, -60.0)
    core_pts = hex_points(cx, cy, core_r, -90.0)
    outer_verts = hex_vertices(cx, cy, outer_r, -90.0)
    inner_verts = hex_vertices(cx, cy, inner_r, -60.0)

    spokes = [
        f'    <line x1="{vx:.1f}" y1="{vy:.1f}"'
        f' x2="{cx + (vx - cx) * 0.68:.1f}" y2="{cy + (vy - cy) * 0.68:.1f}"'
        f' stroke="{NEON_BLUE}" stroke-opacity="0.7"'
        f' stroke-width="{4 * stroke_scale:.1f}" stroke-linecap="round"/>'
        for vx, vy in inner_verts
    ]
    nodes = [
        f'    <circle cx="{vx:.1f}" cy="{vy:.1f}" r="{10 * scale:.1f}"'
        f' fill="{BG_DARK}" stroke="{NEON_CYAN}" stroke-width="{5 * stroke_scale:.1f}"/>'
        for vx, vy in outer_verts
    ]

    bar_w = 18 * scale
    gap = 12 * scale
    heights = [56, 108, 152, 96, 60]
    colors = [NEON_BLUE, NEON_CYAN, f"url(#{prefix}-bar)", NEON_CYAN, NEON_BLUE]
    total_w = len(heights) * bar_w + (len(heights) - 1) * gap
    start_x = cx - total_w / 2.0
    bars = [
        f'    <rect x="{start_x + i * (bar_w + gap):.1f}" y="{cy - h * scale / 2.0:.1f}"'
        f' width="{bar_w:.1f}" height="{h * scale:.1f}" rx="{bar_w / 2:.1f}" fill="{color}"/>'
        for i, (h, color) in enumerate(zip(heights, colors, strict=True))
    ]

    lines = [
        f'  <g filter="url(#{prefix}-glow)">',
        f'    <polygon points="{outer_pts}" fill="{BG_DARK}" fill-opacity="0.92"'
        f' stroke="{NEON_CYAN}" stroke-width="{14 * stroke_scale:.1f}" stroke-linejoin="round"/>',
        f'    <polygon points="{inner_pts}" fill="none" stroke="{NEON_BLUE}"'
        f' stroke-opacity="0.65" stroke-width="{4 * stroke_scale:.1f}"'
        f' stroke-dasharray="{14 * scale:.1f},{8 * scale:.1f}" stroke-linejoin="round"/>',
        *spokes,
        f'    <polygon points="{core_pts}" fill="#081629" stroke="url(#{prefix}-accent)"'
        f' stroke-width="{7 * stroke_scale:.1f}" stroke-linejoin="round"/>',
        *bars,
        *nodes,
        "  </g>",
    ]
    return "\n".join(lines)


def build_square_icon() -> str:
    """Build 512x512 square app/plugin icon (no tiny text)."""
    return "\n".join(
        [
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"'
            ' width="512" height="512" role="img" aria-label="ai-audio-pipeline icon">',
            glow_defs("sq"),
            '  <rect width="512" height="512" rx="96" fill="url(#sq-bg)"/>',
            '  <rect width="512" height="512" rx="96" fill="url(#sq-grid)"/>',
            '  <rect x="16" y="16" width="480" height="480" rx="82" fill="none"'
            f' stroke="{NEON_CYAN}" stroke-opacity="0.28" stroke-width="3"/>',
            emblem_group(256.0, 256.0, scale=1.0, prefix="sq", stroke_scale=1.0),
            "</svg>",
            "",
        ]
    )


def build_hero_banner() -> str:
    """Build 1200x360 wide hero banner SVG."""
    trace = " ".join(
        f"{40 + i * 19},{316 + math.sin(i * 0.42) * 16 + math.cos(i * 0.95) * 9:.1f}"
        for i in range(61)
    )
    reticles = (
        "M28 54 L28 28 L54 28 M1146 28 L1172 28 L1172 54 "
        "M28 306 L28 332 L54 332 M1146 332 L1172 332 L1172 306"
    )
    pills = [
        (372, 240, "#071e2b", NEON_GREEN, "LYRIA 3.5 / 3-CLIP"),
        (630, 238, "#071e2b", NEON_CYAN, "8-TIER GATE PASS"),
        (886, 240, "#1f1708", WARN_AMBER, "REALTIME: DISABLED"),
    ]
    pill_svg = []
    for x, w, fill, color, label in pills:
        pill_svg.extend(
            [
                f'    <rect x="{x}" y="246" width="{w}" height="32" rx="6"'
                f' fill="{fill}" stroke="{color}" stroke-opacity="0.72" stroke-width="1.5"/>',
                f'    <circle cx="{x + 20}" cy="262" r="4.5" fill="{color}"/>',
                f'    <text x="{x + 34}" y="267" fill="{color}">{label}</text>',
            ]
        )

    return "\n".join(
        [
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 360"'
            ' width="1200" height="360" role="img" aria-label="ai-audio-pipeline banner">',
            glow_defs("hero"),
            '  <rect width="1200" height="360" rx="18" fill="url(#hero-bg)"/>',
            '  <rect width="1200" height="360" rx="18" fill="url(#hero-grid)"/>',
            '  <rect x="12" y="12" width="1176" height="336" rx="12" fill="none"'
            f' stroke="{NEON_CYAN}" stroke-opacity="0.32" stroke-width="2"/>',
            f'  <polyline points="{trace}" fill="none" stroke="{NEON_CYAN}"'
            ' stroke-opacity="0.16" stroke-width="2"/>',
            f'  <path d="{reticles}" fill="none" stroke="{NEON_GREEN}"'
            ' stroke-opacity="0.65" stroke-width="2.5"/>',
            emblem_group(200.0, 178.0, scale=0.62, prefix="hero", stroke_scale=0.68),
            '  <g filter="url(#hero-glow-soft)">',
            f'    <text x="372" y="152" fill="{TEXT_MAIN}" font-family="{MONO_FONT}"'
            ' font-size="56" font-weight="700" letter-spacing="4">AI-AUDIO-PIPELINE</text>',
            "  </g>",
            '  <line x1="372" y1="176" x2="1126" y2="176" stroke="url(#hero-accent)"'
            ' stroke-width="2.5" stroke-opacity="0.85"/>',
            f'  <text x="374" y="216" fill="{TEXT_MUTED}" font-family="{MONO_FONT}"'
            ' font-size="21" letter-spacing="2.2">'
            "GODOT 4  •  GOOGLE LYRIA  •  CLI &amp; MCP AUTOMATION</text>",
            f'  <g font-family="{MONO_FONT}" font-size="14"'
            ' font-weight="600" letter-spacing="1.2">',
            *pill_svg,
            "  </g>",
            "</svg>",
            "",
        ]
    )


def build_category_icon(name: str, glyph_lines: list[str]) -> str:
    """Build cohesive 64x64 subsystem icon matching the brand palette."""
    grid_path = "M20 6 V58 M36 6 V58 M52 6 V58 M6 20 H58 M6 36 H58 M6 52 H58"
    return "\n".join(
        [
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"'
            f' width="64" height="64" role="img" aria-label="{name} icon">',
            f'  <rect x="4" y="4" width="56" height="56" rx="12" fill="{BG_PANEL}"'
            f' stroke="{NEON_CYAN}" stroke-width="2"/>',
            f'  <path d="{grid_path}" stroke="{NEON_CYAN}"'
            ' stroke-opacity="0.09" stroke-width="1"/>',
            '  <g fill="none" stroke-linecap="round" stroke-linejoin="round">',
            *[f"    {line}" for line in glyph_lines],
            "  </g>",
            "</svg>",
            "",
        ]
    )


ICONS: dict[str, list[str]] = {
    "core": [
        '<path d="M14 32 H26 L40 18 H50 M26 32 H50 M26 32 L40 46 H50"'
        f' stroke="{NEON_CYAN}" stroke-width="3"/>',
        f'<circle cx="14" cy="32" r="3.5" fill="{NEON_GREEN}"'
        f' stroke="{NEON_GREEN}" stroke-width="2"/>',
        f'<circle cx="50" cy="18" r="2.8" fill="{NEON_BLUE}"'
        f' stroke="{NEON_BLUE}" stroke-width="2"/>',
        f'<circle cx="50" cy="32" r="2.8" fill="{NEON_GREEN}"'
        f' stroke="{NEON_GREEN}" stroke-width="2"/>',
        f'<circle cx="50" cy="46" r="2.8" fill="{NEON_BLUE}"'
        f' stroke="{NEON_BLUE}" stroke-width="2"/>',
    ],
    "backends": [
        '<path d="M18 42 H46 A9 9 0 0 0 46 24 A11 11 0 0 0 25 21 A8 8 0 0 0 18 42 Z"'
        f' stroke="{NEON_CYAN}" stroke-width="2.75"/>',
        f'<path d="M22 33 H27 L30 27 L34 39 L37 33 H42" stroke="{NEON_GREEN}" stroke-width="2.5"/>',
    ],
    "audio": [
        '<path d="M12 42 C22 42 26 20 38 20 C46 20 48 28 52 28"'
        f' stroke="{NEON_CYAN}" stroke-width="2.75"/>',
        '<path d="M12 22 C22 22 26 44 38 44 C46 44 48 36 52 36"'
        f' stroke="{NEON_GREEN}" stroke-width="2.75"/>',
        f'<line x1="32" y1="14" x2="32" y2="50" stroke="{NEON_BLUE}"'
        ' stroke-width="2" stroke-dasharray="3 4"/>',
    ],
    "godot": [
        f'<line x1="20" y1="14" x2="20" y2="50" stroke="{NEON_BLUE}" stroke-width="2.75"/>',
        f'<line x1="32" y1="14" x2="32" y2="50" stroke="{NEON_CYAN}" stroke-width="2.75"/>',
        f'<line x1="44" y1="14" x2="44" y2="50" stroke="{NEON_BLUE}" stroke-width="2.75"/>',
        f'<rect x="15" y="22" width="10" height="7" rx="2" fill="{BG_DARK}"'
        f' stroke="{NEON_GREEN}" stroke-width="2.5"/>',
        f'<rect x="27" y="34" width="10" height="7" rx="2" fill="{BG_DARK}"'
        f' stroke="{NEON_CYAN}" stroke-width="2.5"/>',
        f'<rect x="39" y="18" width="10" height="7" rx="2" fill="{BG_DARK}"'
        f' stroke="{NEON_GREEN}" stroke-width="2.5"/>',
    ],
    "surfaces": [
        '<rect x="13" y="15" width="38" height="34" rx="5"'
        f' stroke="{NEON_CYAN}" stroke-width="2.75"/>',
        f'<path d="M21 26 L28 32 L21 38" stroke="{NEON_GREEN}" stroke-width="2.75"/>',
        f'<line x1="32" y1="38" x2="43" y2="38" stroke="{NEON_BLUE}" stroke-width="2.75"/>',
    ],
    "verify": [
        '<path d="M32 12 L49 19 V32 C49 42 41.5 49 32 52 C22.5 49 15 42 15 32 V19 Z"'
        f' stroke="{NEON_CYAN}" stroke-width="2.75"/>',
        f'<path d="M23 33 L29 39 L41 25" stroke="{NEON_GREEN}" stroke-width="3.2"/>',
    ],
}


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    ICONS_DIR.mkdir(parents=True, exist_ok=True)

    square_svg = build_square_icon()
    hero_svg = build_hero_banner()

    (ASSETS_DIR / "logo.svg").write_text(square_svg, encoding="utf-8")
    (DOCS_ASSETS_DIR / "icon.svg").write_text(square_svg, encoding="utf-8")
    (DOCS_ASSETS_DIR / "logo.svg").write_text(hero_svg, encoding="utf-8")

    for name, glyph_lines in ICONS.items():
        (ICONS_DIR / f"icon-{name}.svg").write_text(
            build_category_icon(name, glyph_lines),
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
