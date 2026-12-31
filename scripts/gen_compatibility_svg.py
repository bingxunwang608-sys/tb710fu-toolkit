#!/usr/bin/env python3
"""Generate docs/compatibility.svg — a small visual table of TB710FU OS support.

Run from the repo root:  python3 scripts/gen_compatibility_svg.py
"""
from pathlib import Path

ROWS = [
    # rank, name, version line, compatibility (0-10), difficulty (0-10), dot colour, status
    ("1", "ZUXOS 2.5.10.114", "Android 17 · 国行原厂", 10, 1, "#1a7f37", "官方 · 完全可用"),
    ("2", "PixelOS 17", "20261201 · topaz · Android 17", 8, 8, "#1a7f37", "实测可用"),
    ("3", "UniXNU · macOS 27", "v18 · macOS 27 bring-up", 7, 10, "#9a6700", "研究中（已进桌面）"),
    ("4", "LMSA ROW 18.5.10.114", "官方 ROW 包", 0, 4, "#cf222e", "区域锁 · 不可用"),
]

W, H = 1000, 360
BAR_X = 436
BAR_W = 140
DIFF_X = 636
ST_X = 830


def bar(x, y, value, colour):
    pct = max(0, min(10, value)) / 10
    out = [
        f'<rect x="{x}" y="{y}" width="{BAR_W}" height="16" rx="8" fill="#eaeef2"/>'
    ]
    if pct > 0:
        out.append(
            f'<rect x="{x}" y="{y}" width="{BAR_W * pct:.1f}" height="16" rx="8" fill="{colour}"/>'
        )
    return "\n    ".join(out)


def main():
    rows = []
    y = 104
    for rank, name, ver, compat, diff, dot, status in ROWS:
        safe = name.replace("&", "&amp;").replace("<", "&lt;")
        ver_s = ver.replace("&", "&amp;").replace("<", "&lt;")
        colour = (
            "#2da44e" if compat >= 8 else ("#d4a72c" if compat >= 5 else "#cf222e")
        )
        rows.append(f'''  <g>
    <text x="24" y="{y + 22}" class="rank">{rank}</text>
    <text x="52" y="{y + 19}" class="name">{safe}</text>
    <text x="52" y="{y + 36}" class="ver">{ver_s}</text>
    {bar(BAR_X, y + 14, compat, colour)}
    <text x="{BAR_X + BAR_W + 10}" y="{y + 27}" class="num">{compat}</text>
    {bar(DIFF_X, y + 14, diff, "#e3632e")}
    <text x="{DIFF_X + BAR_W + 10}" y="{y + 27}" class="num">{diff}</text>
    <circle cx="{ST_X + 6}" cy="{y + 23}" r="5" fill="{dot}"/>
    <text x="{ST_X + 18}" y="{y + 27}" class="st">{status}</text>
  </g>''')
        y += 48

    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="TB710FU 系统适配对比">
  <style>
    text {{ font-family: -apple-system, "Segoe UI", "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", "Noto Sans SC", sans-serif; }}
    .title {{ font-size: 21px; font-weight: 700; fill: #1f2328; }}
    .sub {{ font-size: 12px; fill: #57606a; }}
    .hdr {{ font-size: 12px; fill: #57606a; font-weight: 600; }}
    .name {{ font-size: 15px; fill: #1f2328; font-weight: 600; }}
    .ver {{ font-size: 11px; fill: #57606a; }}
    .num {{ font-size: 13px; fill: #1f2328; font-weight: 600; }}
    .rank {{ font-size: 14px; fill: #57606a; font-weight: 700; }}
    .st {{ font-size: 12.5px; fill: #1f2328; }}
    .foot {{ font-size: 12px; fill: #57606a; }}
    .foot2 {{ font-size: 11px; fill: #8c959f; }}
  </style>
  <rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="14" fill="#ffffff" stroke="#d0d7de"/>

  <text x="24" y="40" class="title">TB710FU 系统适配对比</text>
  <text x="24" y="60" class="sub">满分 10 · 适配度越高越好 · 操作难度越高越折腾 · 2026-12-30</text>

  <text x="52" y="90" class="hdr">系统 / 版本</text>
  <text x="{BAR_X}" y="90" class="hdr">适配度</text>
  <text x="{DIFF_X}" y="90" class="hdr">操作难度</text>
  <text x="{ST_X + 6}" y="90" class="hdr">状态</text>
  <line x1="24" y1="97" x2="{W - 24}" y2="97" stroke="#d8dee4" stroke-width="1"/>

{chr(10).join(rows)}

  <line x1="24" y1="300" x2="{W - 24}" y2="300" stroke="#d8dee4" stroke-width="1"/>
  <text x="24" y="322" class="foot">一句话：日常 ZUXOS · 要原生 Android 刷 PixelOS · 极客折腾 macOS 看 UniXNU · LMSA ROW 别碰</text>
  <text x="24" y="{H - 20}" class="foot2">详细门槛与证据：docs/compatibility.md</text>
</svg>
'''
    out = Path(__file__).resolve().parent.parent / "docs" / "compatibility.svg"
    out.write_text(svg, encoding="utf-8")
    print("wrote", out)


if __name__ == "__main__":
    main()
