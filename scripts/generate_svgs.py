#!/usr/bin/env python3
"""
Generate animated crimson-square GitHub Profile README SVG cards (Dark & Light modes).
Reads live stats from a GraphQL JSON file (or fetches via gh/GITHUB_TOKEN in CI)
and renders hero, about, stack, stats, languages, streak, projects, and footer SVGs.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.request
from collections import Counter
from datetime import datetime
from pathlib import Path
from PIL import Image, ImageEnhance, ImageOps

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"
CARDS_DIR = ASSETS_DIR / "cards"
CARDS_DIR.mkdir(parents=True, exist_ok=True)

PALETTES = {
    "dark": {
        "bg": "#0d1117",
        "card_bg": "#11141b",
        "border": "#21262d",
        "text": "#f4f4f5",
        "muted": "#8b949e",
        "dim": "#484f58",
        "empty": "#161b22",
        "levels": ["#161b22", "#4c0d14", "#881322", "#c81e2f", "#ef4444", "#fca5a5"],
        "accent": "#ef4444",
        "badge_bg": "#18181b",
        "badge_border": "#27272a",
    },
    "light": {
        "bg": "#ffffff",
        "card_bg": "#fafafa",
        "border": "#d4d4d8",
        "text": "#09090b",
        "muted": "#52525b",
        "dim": "#a1a1aa",
        "empty": "#f4f4f5",
        "levels": ["#f4f4f5", "#fecaca", "#f87171", "#dc2626", "#991b1b", "#7f1d1d"],
        "accent": "#dc2626",
        "badge_bg": "#f4f4f5",
        "badge_border": "#e4e4e7",
    },
}

FONT_MONO = "ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"
FONT_SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"

# 5x7 Pixel font for R U S H I L
PIXEL_FONT = {
    "R": [
        "11110",
        "10001",
        "10001",
        "11110",
        "10100",
        "10010",
        "10001",
    ],
    "U": [
        "10001",
        "10001",
        "10001",
        "10001",
        "10001",
        "10001",
        "01110",
    ],
    "S": [
        "01111",
        "10000",
        "10000",
        "01110",
        "00001",
        "00001",
        "11110",
    ],
    "H": [
        "10001",
        "10001",
        "10001",
        "11111",
        "10001",
        "10001",
        "10001",
    ],
    "I": [
        "11111",
        "00100",
        "00100",
        "00100",
        "00100",
        "00100",
        "11111",
    ],
    "L": [
        "10000",
        "10000",
        "10000",
        "10000",
        "10000",
        "10000",
        "11111",
    ],
}


def esc(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def build_cycle_css(duration: float = 10.0) -> str:
    return f"""
    <style>
      .sq {{
        opacity: 0.10;
        animation: sqBuild {duration}s infinite ease-in-out;
      }}
      .sq-solid {{
        opacity: 0;
        animation: sqSolid {duration}s infinite ease-in-out;
      }}
      .bar-wipe {{
        animation: barWipe {duration}s infinite ease-in-out;
      }}
      @keyframes sqBuild {{
        0%, 4% {{ opacity: 0.10; }}
        10%, 84% {{ opacity: 1; }}
        93%, 100% {{ opacity: 0.10; }}
      }}
      @keyframes sqSolid {{
        0%, 4% {{ opacity: 0; }}
        10%, 84% {{ opacity: 1; }}
        93%, 100% {{ opacity: 0; }}
      }}
      @keyframes barWipe {{
        0%, 4% {{ opacity: 0.08; }}
        12%, 84% {{ opacity: 1; }}
        93%, 100% {{ opacity: 0.08; }}
      }}
    </style>
    """


def load_stats(json_path: Path | None) -> dict:
    if json_path and json_path.exists():
        raw = json.loads(json_path.read_text())
    else:
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if not token:
            raise RuntimeError("No stats JSON provided and GITHUB_TOKEN not set.")
        query = """
        query {
          user(login: "rushilprj") {
            repositories(first: 100, ownerAffiliations: OWNER) {
              totalCount
              nodes {
                name
                stargazerCount
                languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
                  edges { size node { name } }
                }
              }
            }
            contributionsCollection {
              totalCommitContributions
              totalPullRequestContributions
              totalIssueContributions
              restrictedContributionsCount
              contributionCalendar {
                totalContributions
                weeks {
                  contributionDays {
                    contributionCount
                    date
                  }
                }
              }
            }
          }
        }
        """
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=json.dumps({"query": query}).encode(),
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "User-Agent": "rushilprj-profile-generator",
            },
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = json.loads(resp.read().decode())

    user = raw["data"]["user"]
    repos = user["repositories"]["nodes"]
    total_repos = user["repositories"]["totalCount"]
    stars = sum(r["stargazerCount"] for r in repos)
    cc = user["contributionsCollection"]
    commits = cc["totalCommitContributions"] + cc["restrictedContributionsCount"]
    prs = cc["totalPullRequestContributions"]
    issues = cc["totalIssueContributions"]
    cal = cc["contributionCalendar"]
    total_contrib = cal["totalContributions"]
    weeks = cal["weeks"]

    # Compute streaks from contributionDays
    days = [d for w in weeks for d in w["contributionDays"]]
    longest = 0
    longest_start = longest_end = ""
    cur = 0
    cur_start = ""
    for d in days:
        if d["contributionCount"] > 0:
            if cur == 0:
                cur_start = d["date"]
            cur += 1
            if cur >= longest:
                longest = cur
                longest_start = cur_start
                longest_end = d["date"]
        else:
            cur = 0

    # Current streak (walk backwards, allowing today=0 if yesterday>0)
    curr_streak = 0
    curr_start = curr_end = ""
    idx = len(days) - 1
    if idx >= 0 and days[idx]["contributionCount"] == 0:
        idx -= 1
    while idx >= 0 and days[idx]["contributionCount"] > 0:
        if curr_streak == 0:
            curr_end = days[idx]["date"]
        curr_start = days[idx]["date"]
        curr_streak += 1
        idx -= 1

    lang_bytes = Counter()
    for r in repos:
        for edge in r["languages"]["edges"]:
            lang_bytes[edge["node"]["name"]] += edge["size"]
    total_bytes = sum(lang_bytes.values()) or 1
    top_langs = [
        {"name": name, "pct": round(size * 100.0 / total_bytes, 1)}
        for name, size in lang_bytes.most_common(5)
    ]

    return {
        "commits": commits,
        "prs": prs,
        "issues": issues,
        "stars": stars,
        "repos": total_repos,
        "total_contrib": total_contrib,
        "weeks": weeks,
        "curr_streak": curr_streak,
        "curr_range": (curr_start, curr_end),
        "longest_streak": longest,
        "longest_range": (longest_start, longest_end),
        "top_langs": top_langs,
    }


def fmt_range(start: str, end: str) -> str:
    if not start or not end:
        return "active"
    s = datetime.strptime(start, "%Y-%m-%d").strftime("%b %-d")
    e = datetime.strptime(end, "%Y-%m-%d").strftime("%b %-d")
    return f"{s} – {e}"


def render_hero(mode: str, avatar_path: Path) -> str:
    p = PALETTES[mode]
    W, H = 900, 270
    rects = []

    # Pixel-mosaic portrait on left (28x28 grid of full square GitHub avatar)
    grid_n = 28
    cell = 6.3
    gap = 1.2
    step = cell + gap
    px0, py0 = 30.5, 29.5

    im = Image.open(avatar_path).convert("RGB")
    w, h = im.size
    side = min(w, h)
    left = (w - side) // 2
    top = (h - side) // 2
    im = im.crop((left, top, left + side, top + side))
    im = im.resize((grid_n, grid_n), Image.Resampling.LANCZOS)

    for row in range(grid_n):
        for col in range(grid_n):
            r_c, g_c, b_c = im.getpixel((col, row))
            # Preserve both crimson magic-circle/pentagram AND bright face/hand
            intensity = max(r_c, int(0.55 * r_c + 0.30 * g_c + 0.15 * b_c))
            # Highlight pure white/ivory face/hand at level 5, red lines at level 3-4
            is_bright = (g_c > 130 and b_c > 100)
            if intensity < 24:
                lvl = 0
            elif intensity < 65:
                lvl = 1
            elif intensity < 115:
                lvl = 2
            elif intensity < 168:
                lvl = 3
            elif is_bright or intensity >= 210:
                lvl = 5
            else:
                lvl = 4
            if lvl == 0:
                continue
            x = px0 + col * step
            y = py0 + row * step
            delay = ((row + col) * 0.04) % 2.4
            rects.append(
                f'<rect class="sq" x="{x:.1f}" y="{y:.1f}" width="{cell}" height="{cell}" rx="1.4" '
                f'fill="{p["levels"][lvl]}" style="animation-delay:{delay:.2f}s"/>'
            )

    # Pixel-square display name: R U S H I L
    name = "RUSHIL"
    nx0, ny0 = 290, 44
    ncell, ngap = 12, 3
    nstep = ncell + ngap
    cursor_x = nx0
    for li, ch in enumerate(name):
        glyph = PIXEL_FONT[ch]
        for r_i, row_str in enumerate(glyph):
            for c_i, bit in enumerate(row_str):
                if bit == "1":
                    x = cursor_x + c_i * nstep
                    y = ny0 + r_i * nstep
                    # Gradient top-to-bottom within letters
                    lvl = 5 if r_i < 2 else (4 if r_i < 5 else 3)
                    delay = (li * 0.22 + (c_i + r_i) * 0.04) % 2.6
                    rects.append(
                        f'<rect class="sq" x="{x}" y="{y}" width="{ncell}" height="{ncell}" rx="2.2" '
                        f'fill="{p["levels"][lvl]}" style="animation-delay:{delay:.2f}s"/>'
                    )
        cursor_x += 6 * nstep + 6

    return f"""<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none" xmlns="http://www.w3.org/2000/svg">
  {build_cycle_css(10.0)}
  <rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="12" fill="{p["bg"]}" stroke="{p["border"]}"/>
  <rect x="20" y="19" width="230" height="230" rx="8" fill="{p["card_bg"]}" stroke="{p["border"]}"/>
  {''.join(rects)}
  <text x="290" y="190" fill="{p["text"]}" font-family="{FONT_MONO}" font-size="15" font-weight="600">Full-Stack, Native iOS (SwiftUI) &amp; Unity 3D Developer</text>
  <rect x="290" y="212" width="10" height="10" rx="2" fill="{p["accent"]}"/>
  <text x="308" y="222" fill="{p["muted"]}" font-family="{FONT_MONO}" font-size="13">Written And Directed By ME  ·  @rushilprj  ·  rushilprj.vercel.app</text>
</svg>
"""


def render_about(mode: str) -> str:
    p = PALETTES[mode]
    W, H = 900, 232
    commits = [
        ("8d2a1f4", "(HEAD -> main) ", "building Hurricane — Unity 6 (URP 17.5) 3D mobile action game", "Dec 2026", True),
        ("4e9c3b1", "", "shipped 5 native SwiftUI iOS apps (rx-tv, fm-music, lexis, ledger, taskflow)", "Dec 2026", False),
        ("7a1f0e2", "", "launched Book&amp;Go — PHP &amp; 8-table MySQL travel reservation platform", "May 2025", False),
        ("3c5b8d9", "", "engineered AuraMusic React/TS PWA &amp; Num Info Android (Java 11)", "2025", False),
        ("1f0a2c7", "", "init: Cursed Eyes — The eye of the truth (@rushilprj)", "Sep 2024", False),
    ]
    rows = []
    y0 = 76
    dy = 31
    rows.append(
        f'<line x1="39" y1="{y0}" x2="39" y2="{y0 + dy * (len(commits) - 1)}" stroke="{p["levels"][2]}" stroke-width="2"/>'
    )
    for i, (hsh, branch, msg, date, is_head) in enumerate(commits):
        y = y0 + i * dy
        delay = i * 0.22
        node_fill = p["accent"] if is_head else p["levels"][3]
        rows.append(
            f'<g class="sq-solid" style="animation-delay:{delay:.2f}s">'
            f'<circle cx="39" cy="{y}" r="5" fill="{p["bg"]}" stroke="{node_fill}" stroke-width="2.5"/>'
            f'<text x="58" y="{y + 4}" fill="{p["accent"]}" font-family="{FONT_MONO}" font-size="12.5" font-weight="600">{hsh}</text>'
            f'<text x="124" y="{y + 4}" fill="{p["text"]}" font-family="{FONT_MONO}" font-size="12.5">'
            f'<tspan fill="{p["levels"][4]}" font-weight="700">{branch}</tspan>{msg}</text>'
            f'<text x="872" y="{y + 4}" text-anchor="end" fill="{p["muted"]}" font-family="{FONT_MONO}" font-size="11.5">{date}</text>'
            f'</g>'
        )

    return f"""<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none" xmlns="http://www.w3.org/2000/svg">
  {build_cycle_css(10.0)}
  <rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="12" fill="{p["bg"]}" stroke="{p["border"]}"/>
  <rect x="24" y="22" width="10" height="10" rx="2" fill="{p["accent"]}"/>
  <text x="42" y="32" fill="{p["text"]}" font-family="{FONT_MONO}" font-size="14" font-weight="700">about</text>
  <text x="102" y="32" fill="{p["muted"]}" font-family="{FONT_MONO}" font-size="12">git log --graph</text>
  {''.join(rows)}
</svg>
"""


def render_stack(mode: str) -> str:
    p = PALETTES[mode]
    W, H = 900, 214
    icons_path = Path(__file__).resolve().parent / "stack_icons.json"
    icon_paths = json.loads(icons_path.read_text())

    # (label, dark_color, light_color)
    items = [
        ("Swift", "#F05138", "#F05138"),
        ("C#", "#9B4F96", "#68217A"),
        ("Unity 6", "#E4E4E7", "#18181B"),
        ("TypeScript", "#3178C6", "#3178C6"),
        ("React", "#61DAFB", "#087EA4"),
        ("JavaScript", "#F7DF1E", "#D97706"),
        ("Python", "#3776AB", "#3776AB"),
        ("PHP", "#777BB4", "#4F5B93"),
        ("Java", "#F89820", "#EA580C"),
        ("Tailwind", "#38BDF8", "#0284C7"),
        ("Node.js", "#5FA04E", "#3C873A"),
        ("MySQL", "#4479A1", "#00618A"),
        ("MongoDB", "#47A248", "#3F8E3F"),
        ("Firebase", "#FFCA28", "#EAB308"),
        ("Figma", "#F24E1E", "#F24E1E"),
        ("Git", "#F05032", "#F05032"),
    ]
    tiles = []
    cols = 8
    start_x, start_y = 32, 58
    col_w, row_h = 106, 72
    for idx, (label, dark_c, light_c) in enumerate(items):
        r = idx // cols
        c = idx % cols
        cx = start_x + c * col_w + 40
        cy = start_y + r * row_h
        delay = idx * 0.08
        icon_color = dark_c if mode == "dark" else light_c
        d_attr = icon_paths.get(label, "")
        # Scale 24x24 Simple Icons path to 22x22 centered in 44x44 tile
        scale = 22.0 / 24.0
        ix = cx - 11.0
        iy = cy + 11.0
        tiles.append(
            f'<g class="sq-solid" style="animation-delay:{delay:.2f}s">'
            f'<rect x="{cx - 22}" y="{cy}" width="44" height="44" rx="10" fill="{p["card_bg"]}" stroke="{p["border"]}" stroke-width="1.2"/>'
            f'<g transform="translate({ix:.2f}, {iy:.2f}) scale({scale:.4f})">'
            f'<path d="{d_attr}" fill="{icon_color}"/>'
            f'</g>'
            f'<text x="{cx}" y="{cy + 58}" text-anchor="middle" fill="{p["muted"]}" font-family="{FONT_MONO}" font-size="11">{esc(label)}</text>'
            f'</g>'
        )

    return f"""<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none" xmlns="http://www.w3.org/2000/svg">
  {build_cycle_css(10.0)}
  <rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="12" fill="{p["bg"]}" stroke="{p["border"]}"/>
  <rect x="24" y="22" width="10" height="10" rx="2" fill="{p["accent"]}"/>
  <text x="42" y="32" fill="{p["text"]}" font-family="{FONT_MONO}" font-size="14" font-weight="700">stack</text>
  <text x="102" y="32" fill="{p["muted"]}" font-family="{FONT_MONO}" font-size="12">ls ~/stack | wc -l  16</text>
  {''.join(tiles)}
</svg>
"""


def render_stats(mode: str, stats: dict) -> str:
    p = PALETTES[mode]
    W, H = 440, 248
    bars = [
        ("commits", stats["commits"], 9),
        ("contrib", stats["total_contrib"], 10),
        ("repos", stats["repos"], 5),
        ("stars", stats["stars"], 3),
        ("issues", stats["issues"], 2),
    ]
    squares = []
    base_y = 198
    sq = 13
    gap = 3
    step = sq + gap
    col_x0 = 42
    col_gap = 74

    for ci, (label, val, height_n) in enumerate(bars):
        x = col_x0 + ci * col_gap
        # Draw 4 columns wide? Or single crisp 2-square wide stacked column!
        for bi in range(height_n):
            y = base_y - (bi + 1) * step
            lvl = 1 + min(4, int((bi / max(1, height_n - 1)) * 4))
            delay = ci * 0.16 + bi * 0.06
            for sub in range(2):
                sx = x + sub * (sq + 2)
                squares.append(
                    f'<rect class="sq" x="{sx}" y="{y}" width="{sq}" height="{sq}" rx="2.5" '
                    f'fill="{p["levels"][lvl]}" style="animation-delay:{delay:.2f}s"/>'
                )
        top_y = base_y - height_n * step - 10
        squares.append(
            f'<text x="{x + 14}" y="{top_y}" text-anchor="middle" fill="{p["text"]}" font-family="{FONT_MONO}" font-size="13" font-weight="700">{val:,}</text>'
        )
        squares.append(
            f'<text x="{x + 14}" y="{base_y + 20}" text-anchor="middle" fill="{p["muted"]}" font-family="{FONT_MONO}" font-size="11">{label}</text>'
        )

    return f"""<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none" xmlns="http://www.w3.org/2000/svg">
  {build_cycle_css(10.0)}
  <rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="12" fill="{p["bg"]}" stroke="{p["border"]}"/>
  <rect x="24" y="22" width="10" height="10" rx="2" fill="{p["accent"]}"/>
  <text x="42" y="32" fill="{p["text"]}" font-family="{FONT_MONO}" font-size="14" font-weight="700">stats</text>
  {''.join(squares)}
</svg>
"""


def render_languages(mode: str, stats: dict) -> str:
    p = PALETTES[mode]
    W, H = 440, 248
    langs = stats["top_langs"]
    total_pct = sum(l["pct"] for l in langs) or 100.0

    # 10x8 = 80 squares waffle matrix
    total_cells = 80
    cell_levels = []
    for i, l in enumerate(langs):
        count = max(1, round((l["pct"] / total_pct) * total_cells))
        lvl = 5 - min(4, i)
        cell_levels.extend([lvl] * count)
    cell_levels = (cell_levels + [1] * total_cells)[:total_cells]

    squares = []
    wx0, wy0 = 26, 62
    sq, gap = 16, 3
    step = sq + gap
    for idx, lvl in enumerate(cell_levels):
        r = idx // 10
        c = idx % 10
        x = wx0 + c * step
        y = wy0 + r * step
        delay = (r * 10 + c) * 0.025
        squares.append(
            f'<rect class="sq" x="{x}" y="{y}" width="{sq}" height="{sq}" rx="2.5" '
            f'fill="{p["levels"][lvl]}" style="animation-delay:{delay:.2f}s"/>'
        )

    legend = []
    lx = 236
    ly0 = 76
    for i, l in enumerate(langs):
        y = ly0 + i * 30
        lvl = 5 - min(4, i)
        legend.append(
            f'<rect x="{lx}" y="{y - 10}" width="11" height="11" rx="2" fill="{p["levels"][lvl]}"/>'
            f'<text x="{lx + 20}" y="{y}" fill="{p["text"]}" font-family="{FONT_MONO}" font-size="12.5" font-weight="600">{esc(l["name"])}</text>'
            f'<text x="416" y="{y}" text-anchor="end" fill="{p["muted"]}" font-family="{FONT_MONO}" font-size="12">{l["pct"]:.1f}%</text>'
        )

    return f"""<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none" xmlns="http://www.w3.org/2000/svg">
  {build_cycle_css(10.0)}
  <rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="12" fill="{p["bg"]}" stroke="{p["border"]}"/>
  <rect x="24" y="22" width="10" height="10" rx="2" fill="{p["accent"]}"/>
  <text x="42" y="32" fill="{p["text"]}" font-family="{FONT_MONO}" font-size="14" font-weight="700">languages</text>
  {''.join(squares)}
  {''.join(legend)}
</svg>
"""


def render_streak(mode: str, stats: dict) -> str:
    p = PALETTES[mode]
    W, H = 900, 198
    weeks = stats["weeks"][-52:]
    sq, gap = 9, 3
    step = sq + gap
    gx0, gy0 = 56, 72

    cells = []
    months_drawn = set()
    for wi, week in enumerate(weeks):
        days = week["contributionDays"]
        if days:
            m = datetime.strptime(days[0]["date"], "%Y-%m-%d").strftime("%b")
            if m not in months_drawn and wi % 4 == 0:
                months_drawn.add(m)
                cells.append(
                    f'<text x="{gx0 + wi * step}" y="{gy0 - 10}" fill="{p["muted"]}" font-family="{FONT_MONO}" font-size="10.5">{m}</text>'
                )
        for di, day in enumerate(days):
            cnt = day["contributionCount"]
            if cnt == 0:
                lvl = 0
            elif cnt <= 2:
                lvl = 2
            elif cnt <= 5:
                lvl = 3
            elif cnt <= 10:
                lvl = 4
            else:
                lvl = 5
            x = gx0 + wi * step
            y = gy0 + di * step
            delay = (wi * 0.035 + di * 0.03) % 2.4
            cls = "sq" if lvl > 0 else ""
            style = f' style="animation-delay:{delay:.2f}s"' if lvl > 0 else ""
            cells.append(
                f'<rect class="{cls}" x="{x}" y="{y}" width="{sq}" height="{sq}" rx="2" fill="{p["levels"][lvl]}"{style}/>'
            )

    # Day labels
    for lbl, r in [("Mon", 1), ("Wed", 3), ("Fri", 5)]:
        cells.append(
            f'<text x="24" y="{gy0 + r * step + 8}" fill="{p["muted"]}" font-family="{FONT_MONO}" font-size="10.5">{lbl}</text>'
        )

    # Right side summary
    rx = 716
    curr_r = fmt_range(*stats["curr_range"])
    long_r = fmt_range(*stats["longest_range"])
    summary = f"""
    <text x="{rx}" y="68" fill="{p["text"]}" font-family="{FONT_MONO}" font-size="22" font-weight="700">{stats["total_contrib"]:,}</text>
    <text x="{rx}" y="84" fill="{p["muted"]}" font-family="{FONT_MONO}" font-size="11">contributions this year</text>
    <text x="{rx}" y="118" fill="{p["text"]}" font-family="{FONT_MONO}" font-size="16" font-weight="700">{stats["curr_streak"]} days</text>
    <text x="{rx}" y="133" fill="{p["muted"]}" font-family="{FONT_MONO}" font-size="10.5">current streak · {esc(curr_r)}</text>
    <text x="{rx}" y="164" fill="{p["text"]}" font-family="{FONT_MONO}" font-size="16" font-weight="700">{stats["longest_streak"]} days</text>
    <text x="{rx}" y="179" fill="{p["muted"]}" font-family="{FONT_MONO}" font-size="10.5">longest streak · {esc(long_r)}</text>
    """

    return f"""<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none" xmlns="http://www.w3.org/2000/svg">
  {build_cycle_css(10.0)}
  <rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="12" fill="{p["bg"]}" stroke="{p["border"]}"/>
  <rect x="24" y="22" width="10" height="10" rx="2" fill="{p["accent"]}"/>
  <text x="42" y="32" fill="{p["text"]}" font-family="{FONT_MONO}" font-size="14" font-weight="700">streak</text>
  {''.join(cells)}
  {summary}
</svg>
"""


def render_projects(mode: str) -> str:
    p = PALETTES[mode]
    W, H = 900, 290
    projects = [
        (
            "hurricane",
            "Unity 6 (URP 17.5) 3D mobile action game with",
            "custom input, Mixamo rig &amp; video UI flows.",
            ["Unity 6", "C#", "ShaderLab", "HLSL"],
            [2, 4, 5, 3, 4, 5, 3],
        ),
        (
            "rx-tv",
            "Native SwiftUI cinema, series &amp; Public Domain",
            "streaming iOS app with custom AVPlayer.",
            ["Swift", "SwiftUI", "AVKit", "Core Data"],
            [3, 5, 4, 2, 5, 4, 3],
        ),
        (
            "fm-music",
            "Native SwiftUI studio audio player, DSP",
            "synthesizer &amp; live FM radio iOS app.",
            ["Swift", "SwiftUI", "AVFoundation", "DSP"],
            [4, 3, 5, 4, 3, 5, 2],
        ),
        (
            "ledger",
            "Native SwiftUI personal finance tracker with",
            "Vision Receipt OCR, Swift Charts &amp; Face ID.",
            ["Swift", "SwiftUI", "Vision", "Swift Charts"],
            [5, 4, 3, 5, 4, 2, 4],
        ),
    ]

    cards = []
    cw, ch = 418, 108
    for idx, (name, l1, l2, tags, strip) in enumerate(projects):
        r = idx // 2
        c = idx % 2
        x = 24 + c * (cw + 16)
        y = 52 + r * (ch + 14)
        delay = idx * 0.18

        # Mini activity strip top-right
        mini = []
        for si, lvl in enumerate(strip):
            mx = x + cw - 78 + si * 9
            my = y + 16
            mini.append(
                f'<rect class="sq" x="{mx}" y="{my}" width="7" height="7" rx="1.5" '
                f'fill="{p["levels"][lvl]}" style="animation-delay:{delay + si*0.07:.2f}s"/>'
            )

        tag_svg = []
        tx = x + 16
        for ti, t in enumerate(tags):
            dot_c = p["accent"] if ti == 0 else p["dim"]
            tag_svg.append(
                f'<circle cx="{tx + 4}" cy="{y + ch - 18}" r="3.5" fill="{dot_c}"/>'
                f'<text x="{tx + 12}" y="{y + ch - 14}" fill="{p["muted"]}" font-family="{FONT_MONO}" font-size="10.5">{esc(t)}</text>'
            )
            tx += len(t) * 6.8 + 24

        cards.append(
            f'<g class="sq-solid" style="animation-delay:{delay:.2f}s">'
            f'<rect x="{x}" y="{y}" width="{cw}" height="{ch}" rx="10" fill="{p["card_bg"]}" stroke="{p["border"]}"/>'
            f'<rect x="{x + 16}" y="{y + 15}" width="10" height="12" rx="2" fill="none" stroke="{p["muted"]}" stroke-width="1.3"/>'
            f'<text x="{x + 33}" y="{y + 25}" fill="{p["text"]}" font-family="{FONT_MONO}" font-size="13.5" font-weight="700">{esc(name)}</text>'
            f'<rect x="{x + 38 + len(name)*8.5}" y="{y + 13}" width="46" height="16" rx="8" fill="{p["badge_bg"]}" stroke="{p["badge_border"]}"/>'
            f'<text x="{x + 61 + len(name)*8.5}" y="{y + 24}" text-anchor="middle" fill="{p["muted"]}" font-family="{FONT_MONO}" font-size="9.5">Public</text>'
            f'{"".join(mini)}'
            f'<text x="{x + 16}" y="{y + 48}" fill="{p["muted"]}" font-family="{FONT_MONO}" font-size="11.2">{l1}</text>'
            f'<text x="{x + 16}" y="{y + 64}" fill="{p["muted"]}" font-family="{FONT_MONO}" font-size="11.2">{l2}</text>'
            f'{"".join(tag_svg)}'
            f'</g>'
        )

    return f"""<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none" xmlns="http://www.w3.org/2000/svg">
  {build_cycle_css(10.0)}
  <rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="12" fill="{p["bg"]}" stroke="{p["border"]}"/>
  <rect x="24" y="22" width="10" height="10" rx="2" fill="{p["accent"]}"/>
  <text x="42" y="32" fill="{p["text"]}" font-family="{FONT_MONO}" font-size="14" font-weight="700">projects</text>
  <text x="122" y="32" fill="{p["muted"]}" font-family="{FONT_MONO}" font-size="12">gh repo list --pinned</text>
  {''.join(cards)}
</svg>
"""


def render_footer(mode: str, stats: dict) -> str:
    p = PALETTES[mode]
    W, H = 900, 112
    total = stats["total_contrib"]
    squares = []
    sq, gap = 11, 3
    step = sq + gap
    count = 60
    x0 = 26
    for i in range(count):
        lvl = 2 + (i % 4) if i < 56 else 5
        delay = i * 0.035
        squares.append(
            f'<rect class="bar-wipe" x="{x0 + i * step}" y="74" width="{sq}" height="{sq}" rx="2" '
            f'fill="{p["levels"][lvl]}" style="animation-delay:{delay:.2f}s"/>'
        )

    return f"""<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none" xmlns="http://www.w3.org/2000/svg">
  {build_cycle_css(10.0)}
  <rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="12" fill="{p["bg"]}" stroke="{p["border"]}"/>
  <text x="26" y="34" fill="{p["accent"]}" font-family="{FONT_MONO}" font-size="13" font-weight="700">$ git push origin main</text>
  <text x="26" y="56" fill="{p["muted"]}" font-family="{FONT_MONO}" font-size="12">Writing objects: 100% ({total:,}/{total:,}), done.  //  Written And Directed By ME.</text>
  {''.join(squares)}
</svg>
"""


def main():
    json_arg = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    stats = load_stats(json_arg)
    avatar = ASSETS_DIR / "avatar.jpg"

    for mode in ("dark", "light"):
        (CARDS_DIR / f"hero-{mode}.svg").write_text(render_hero(mode, avatar))
        (CARDS_DIR / f"about-{mode}.svg").write_text(render_about(mode))
        (CARDS_DIR / f"stack-{mode}.svg").write_text(render_stack(mode))
        (CARDS_DIR / f"stats-{mode}.svg").write_text(render_stats(mode, stats))
        (CARDS_DIR / f"languages-{mode}.svg").write_text(render_languages(mode, stats))
        (CARDS_DIR / f"streak-{mode}.svg").write_text(render_streak(mode, stats))
        (CARDS_DIR / f"projects-{mode}.svg").write_text(render_projects(mode))
        (CARDS_DIR / f"footer-{mode}.svg").write_text(render_footer(mode, stats))

    print("Generated all dark & light SVG cards in", CARDS_DIR)


if __name__ == "__main__":
    main()
