#!/usr/bin/env python3
"""
Interactive HTML5/SVG PCB Pre-Layout & Collision Checker.

Reads a JSON layout specification (board outline, mounting holes, keepouts,
functional zones, components, and optional critical routes) and generates a
self-contained interactive HTML preview with:
  - Automatic component-vs-component overlap detection
  - Automatic board-edge clearance & mounting-hole keepout checks
  - Zoomable/hoverable SVG floorplan with mm grid & legend

Usage:
    python3 pcb_prelayout_viewer.py --spec layout.json --out prelayout.html

Example JSON schema:
{
  "title": "工业 24V 双路温控板 4L PCB 预布局 (100x80mm)",
  "width_mm": 100,
  "height_mm": 80,
  "edge_clearance_mm": 1.0,
  "mounting_holes": [
    {"name": "H1", "x": 4, "y": 4, "drill": 3.2, "keepout": 6.5}
  ],
  "zones": [
    {"name": "强电功率区 (24V/TEC/Heater)", "x": 2, "y": 2, "w": 42, "h": 76, "color": "#fee2e2", "stroke": "#dc2626"}
  ],
  "keepouts": [
    {"name": "RS485 隔离槽 (>=2.5mm)", "x": 58, "y": 2, "w": 3, "h": 30}
  ],
  "components": [
    {"ref": "J1", "desc": "XT30 24V_IN", "x": 10, "y": 12, "w": 11, "h": 12, "layer": "top", "zone": "power"}
  ],
  "routes": [
    {"name": "24V_TEC_10A", "width_mm": 3.0, "color": "#ef4444", "points": [[10,12],[25,12],[25,40]]}
  ]
}
"""

import argparse
import html
import json
import math
import os
import sys


def rect_of(c):
    x, y, w, h = c['x'], c['y'], c['w'], c['h']
    return (x - w / 2.0, y - h / 2.0, x + w / 2.0, y + h / 2.0)


def check_collisions(spec):
    issues = []
    W, H = spec['width_mm'], spec['height_mm']
    edge = spec.get('edge_clearance_mm', 0.5)
    comps = spec.get('components', [])
    holes = spec.get('mounting_holes', [])
    keepouts = spec.get('keepouts', [])

    # 1. Board boundary check
    for c in comps:
        x1, y1, x2, y2 = rect_of(c)
        if x1 < edge or y1 < edge or x2 > W - edge or y2 > H - edge:
            issues.append(f"[EDGE] {c['ref']} ({c.get('desc','')}) violates {edge}mm board-edge margin (bbox {x1:.1f}..{x2:.1f}, {y1:.1f}..{y2:.1f})")

    # 2. Same-layer component-vs-component overlap check
    for i in range(len(comps)):
        for j in range(i + 1, len(comps)):
            a, b = comps[i], comps[j]
            if a.get('layer', 'top') != b.get('layer', 'top'):
                continue
            ax1, ay1, ax2, ay2 = rect_of(a)
            bx1, by1, bx2, by2 = rect_of(b)
            if ax1 < bx2 and ax2 > bx1 and ay1 < by2 and ay2 > by1:
                issues.append(f"[OVERLAP] {a['ref']} overlaps {b['ref']} on {a.get('layer','top')} layer")

    # 3. Mounting hole keepout check
    for c in comps:
        x1, y1, x2, y2 = rect_of(c)
        for h in holes:
            r = h.get('keepout', h.get('drill', 3.2) + 3.0) / 2.0
            cx = max(x1, min(h['x'], x2))
            cy = max(y1, min(h['y'], y2))
            if math.hypot(cx - h['x'], cy - h['y']) < r:
                issues.append(f"[HOLE] {c['ref']} intrudes into mounting hole {h.get('name','H')} keepout (D={r*2:.1f}mm)")

    # 4. Keepout zone check (unless explicitly allowed e.g. isolation bridges)
    for c in comps:
        if c.get('allow_keepout'):
            continue
        x1, y1, x2, y2 = rect_of(c)
        for k in keepouts:
            kx1, ky1 = k['x'], k['y']
            kx2, ky2 = k['x'] + k['w'], k['y'] + k['h']
            if x1 < kx2 and x2 > kx1 and y1 < ky2 and y2 > ky1:
                issues.append(f"[KEEPOUT] {c['ref']} enters keepout '{k.get('name','keepout')}'")

    return issues


def render_html(spec, issues):
    W, H = spec['width_mm'], spec['height_mm']
    scale = 8.0
    pad = 40
    svg_w = int(W * scale + pad * 2)
    svg_h = int(H * scale + pad * 2)

    def sx(x):
        return pad + x * scale

    def sy(y):
        return pad + (H - y) * scale

    parts = []
    # Grid every 5mm
    for gx in range(0, int(W) + 1, 5):
        sw = 1.0 if gx % 10 == 0 else 0.5
        col = '#cbd5e1' if gx % 10 == 0 else '#e2e8f0'
        parts.append(f'<line x1="{sx(gx):.1f}" y1="{sy(0):.1f}" x2="{sx(gx):.1f}" y2="{sy(H):.1f}" stroke="{col}" stroke-width="{sw}"/>')
        if gx % 10 == 0:
            parts.append(f'<text x="{sx(gx):.1f}" y="{sy(0)+16:.1f}" font-size="10" text-anchor="middle" fill="#64748b">{gx}</text>')
    for gy in range(0, int(H) + 1, 5):
        sw = 1.0 if gy % 10 == 0 else 0.5
        col = '#cbd5e1' if gy % 10 == 0 else '#e2e8f0'
        parts.append(f'<line x1="{sx(0):.1f}" y1="{sy(gy):.1f}" x2="{sx(W):.1f}" y2="{sy(gy):.1f}" stroke="{col}" stroke-width="{sw}"/>')
        if gy % 10 == 0:
            parts.append(f'<text x="{sx(0)-10:.1f}" y="{sy(gy)+3:.1f}" font-size="10" text-anchor="end" fill="#64748b">{gy}</text>')

    # Zones
    for z in spec.get('zones', []):
        zx, zy = sx(z['x']), sy(z['y'] + z['h'])
        zw, zh = z['w'] * scale, z['h'] * scale
        parts.append(
            f'<rect x="{zx:.1f}" y="{zy:.1f}" width="{zw:.1f}" height="{zh:.1f}" '
            f'fill="{z.get("color","#f1f5f9")}" fill-opacity="0.55" stroke="{z.get("stroke","#64748b")}" '
            f'stroke-dasharray="6,4" stroke-width="1.5"/>'
        )
        parts.append(f'<text x="{zx+6:.1f}" y="{zy+16:.1f}" font-size="12" font-weight="bold" fill="{z.get("stroke","#334155")}">{html.escape(z["name"])}</text>')

    # Keepouts
    for k in spec.get('keepouts', []):
        kx, ky = sx(k['x']), sy(k['y'] + k['h'])
        kw, kh = k['w'] * scale, k['h'] * scale
        parts.append(
            f'<rect x="{kx:.1f}" y="{ky:.1f}" width="{kw:.1f}" height="{kh:.1f}" '
            f'fill="#fecaca" fill-opacity="0.7" stroke="#b91c1c" stroke-dasharray="3,3" stroke-width="1.5"/>'
        )
        parts.append(f'<text x="{kx+4:.1f}" y="{ky+12:.1f}" font-size="10" fill="#991b1b">{html.escape(k.get("name","KEEPOUT"))}</text>')

    # Critical routes
    for r in spec.get('routes', []):
        pts = ' '.join(f'{sx(px):.1f},{sy(py):.1f}' for px, py in r.get('points', []))
        rw = max(2.0, r.get('width_mm', 0.5) * scale)
        parts.append(
            f'<polyline points="{pts}" fill="none" stroke="{r.get("color","#0284c7")}" '
            f'stroke-width="{rw:.1f}" stroke-opacity="0.45" stroke-linecap="round" stroke-linejoin="round">'
            f'<title>{html.escape(r.get("name",""))} ({r.get("width_mm",0)}mm)</title></polyline>'
        )

    # Mounting holes
    for h in spec.get('mounting_holes', []):
        hx, hy = sx(h['x']), sy(h['y'])
        kr = (h.get('keepout', 6.5) / 2.0) * scale
        dr = (h.get('drill', 3.2) / 2.0) * scale
        parts.append(f'<circle cx="{hx:.1f}" cy="{hy:.1f}" r="{kr:.1f}" fill="none" stroke="#f59e0b" stroke-dasharray="4,2" stroke-width="1.2"/>')
        parts.append(f'<circle cx="{hx:.1f}" cy="{hy:.1f}" r="{dr:.1f}" fill="#ffffff" stroke="#334155" stroke-width="1.8"/>')
        parts.append(f'<text x="{hx:.1f}" y="{hy+3:.1f}" font-size="9" text-anchor="middle" fill="#334155">{html.escape(h.get("name","H"))}</text>')

    # Components
    for c in spec.get('components', []):
        x1, y1, x2, y2 = rect_of(c)
        cx, cy = sx(x1), sy(y2)
        cw, ch = c['w'] * scale, c['h'] * scale
        is_bot = c.get('layer', 'top') == 'bottom'
        fill = '#dbeafe' if not is_bot else '#ede9fe'
        stroke = '#1d4ed8' if not is_bot else '#7c3aed'
        tip = f"{c['ref']}: {c.get('desc','')} | ({c['x']},{c['y']}) {c['w']}x{c['h']}mm [{c.get('layer','top')}]"
        parts.append(
            f'<g><title>{html.escape(tip)}</title>'
            f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cw:.1f}" height="{ch:.1f}" rx="2" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>'
            f'<text x="{cx+cw/2:.1f}" y="{cy+ch/2+3:.1f}" font-size="10" font-weight="bold" text-anchor="middle" fill="#0f172a">{html.escape(c["ref"])}</text>'
            f'</g>'
        )

    # Board outline
    parts.append(f'<rect x="{sx(0):.1f}" y="{sy(H):.1f}" width="{W*scale:.1f}" height="{H*scale:.1f}" fill="none" stroke="#0f172a" stroke-width="2.5"/>')

    status_badge = (
        '<span style="background:#dcfce7;color:#166534;padding:4px 10px;border-radius:6px;font-weight:bold;">PASS: 0 Collisions</span>'
        if not issues else
        f'<span style="background:#fee2e2;color:#991b1b;padding:4px 10px;border-radius:6px;font-weight:bold;">FOUND {len(issues)} ISSUE(S)</span>'
    )
    issue_list = ''.join(f'<li>{html.escape(i)}</li>' for i in issues) or '<li>All components clear board edges, mounting holes, keepouts, and neighbors.</li>'

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<title>{html.escape(spec.get('title', 'PCB Pre-Layout Preview'))}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; margin: 20px; background: #f8fafc; color: #0f172a; }}
  .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 16px; margin-bottom: 16px; box-shadow: 0 1px 3px rgba(0,0,0,0.05); }}
  svg {{ background: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px; max-width: 100%; height: auto; }}
  ul {{ margin: 8px 0 0 18px; line-height: 1.6; }}
</style>
</head>
<body>
  <div class="card">
    <h2 style="margin:0 0 8px 0;">{html.escape(spec.get('title', 'PCB Pre-Layout Preview'))}</h2>
    <div>Board: <b>{W} mm × {H} mm</b> | Components: <b>{len(spec.get('components',[]))}</b> | {status_badge}</div>
  </div>
  <div class="card">
    <svg viewBox="0 0 {svg_w} {svg_h}" width="{svg_w}" height="{svg_h}">
      {''.join(parts)}
    </svg>
  </div>
  <div class="card">
    <h3 style="margin:0 0 6px 0;">Automated Collision &amp; Clearance Report</h3>
    <ul>{issue_list}</ul>
  </div>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser(description='Generate interactive HTML PCB pre-layout preview & collision report')
    ap.add_argument('--spec', required=True, help='Input JSON board layout specification')
    ap.add_argument('--out', required=True, help='Output HTML file path')
    args = ap.parse_args()

    with open(args.spec, encoding='utf-8') as f:
        spec = json.load(f)
    issues = check_collisions(spec)
    doc = render_html(spec, issues)
    out_dir = os.path.dirname(os.path.abspath(args.out))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(args.out, 'w', encoding='utf-8') as f:
        f.write(doc)

    print(f'Generated {args.out} ({spec["width_mm"]}x{spec["height_mm"]}mm, {len(spec.get("components",[]))} components, {len(issues)} issues)')
    for item in issues:
        print(' ', item)
    if issues:
        sys.exit(2)


if __name__ == '__main__':
    main()
