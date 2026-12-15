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
    scale = 10.0
    pad = 44
    svg_w = int(W * scale + pad * 2)
    svg_h = int(H * scale + pad * 2)

    def sx(x):
        return pad + x * scale

    def sy(y):
        return pad + (H - y) * scale

    grid_parts = []
    zone_parts = []
    zone_title_parts = []
    keepout_parts = []
    route_parts = []
    hole_parts = []
    fid_parts = []
    comp_parts = []

    # Grid every 5mm
    for gx in range(0, int(W) + 1, 5):
        sw = 1.0 if gx % 10 == 0 else 0.5
        col = '#cbd5e1' if gx % 10 == 0 else '#e2e8f0'
        grid_parts.append(f'<line x1="{sx(gx):.1f}" y1="{sy(0):.1f}" x2="{sx(gx):.1f}" y2="{sy(H):.1f}" stroke="{col}" stroke-width="{sw}"/>')
        if gx % 10 == 0:
            grid_parts.append(f'<text x="{sx(gx):.1f}" y="{sy(0)+16:.1f}" font-size="10" text-anchor="middle" fill="#64748b">{gx}</text>')
    for gy in range(0, int(H) + 1, 5):
        sw = 1.0 if gy % 10 == 0 else 0.5
        col = '#cbd5e1' if gy % 10 == 0 else '#e2e8f0'
        grid_parts.append(f'<line x1="{sx(0):.1f}" y1="{sy(gy):.1f}" x2="{sx(W):.1f}" y2="{sy(gy):.1f}" stroke="{col}" stroke-width="{sw}"/>')
        if gy % 10 == 0:
            grid_parts.append(f'<text x="{sx(0)-10:.1f}" y="{sy(gy)+3:.1f}" font-size="10" text-anchor="end" fill="#64748b">{gy}</text>')

    # Zones + top legend chips (avoids long text colliding with parts!)
    zone_legend_items = []
    for idx, z in enumerate(spec.get('zones', []), start=1):
        zx, zy = sx(z['x']), sy(z['y'] + z['h'])
        zw, zh = z['w'] * scale, z['h'] * scale
        zcol = z.get('color', '#f1f5f9')
        zstr = z.get('stroke', '#64748b')
        zname = html.escape(z['name'])
        zone_parts.append(
            f'<rect x="{zx:.1f}" y="{zy:.1f}" width="{zw:.1f}" height="{zh:.1f}" rx="4" '
            f'fill="{zcol}" fill-opacity="0.45" stroke="{zstr}" '
            f'stroke-dasharray="6,4" stroke-width="1.5"><title>{zname}</title></rect>'
        )
        zone_title_parts.append(
            f'<g pointer-events="none">'
            f'<rect x="{zx+4:.1f}" y="{zy+4:.1f}" width="{min(zw-8, max(26, len(z["name"])*9.5+10)):.1f}" height="17" rx="3" fill="#ffffff" fill-opacity="0.88" stroke="{zstr}" stroke-width="0.8"/>'
            f'<text x="{zx+9:.1f}" y="{zy+16:.1f}" font-size="10.5" font-weight="600" fill="{zstr}">{zname}</text>'
            f'</g>'
        )
        zone_legend_items.append(
            f'<span style="display:inline-flex;align-items:center;gap:5px;padding:2px 8px;border-radius:5px;'
            f'background:{zcol};border:1px solid {zstr};color:#0f172a;font-size:12px;">'
            f'<b style="color:{zstr};">Z{idx}</b> {zname}</span>'
        )

    # Keepouts (diagonal hatch + hover tooltip; no colliding overflow text!)
    for k in spec.get('keepouts', []):
        kx, ky = sx(k['x']), sy(k['y'] + k['h'])
        kw, kh = k['w'] * scale, k['h'] * scale
        kname = html.escape(k.get('name', 'KEEPOUT'))
        keepout_parts.append(
            f'<rect x="{kx:.1f}" y="{ky:.1f}" width="{kw:.1f}" height="{kh:.1f}" '
            f'fill="url(#keepoutHatch)" stroke="#b91c1c" stroke-dasharray="3,2" stroke-width="1.5">'
            f'<title>KEEPOUT: {kname} ({k["w"]}×{k["h"]}mm)</title></rect>'
        )

    # Critical routes (drawn underneath components with soft opacity)
    for r in spec.get('routes', []):
        pts = ' '.join(f'{sx(px):.1f},{sy(py):.1f}' for px, py in r.get('points', []))
        rw = max(2.0, min(14.0, r.get('width_mm', 0.5) * scale * 0.65))
        route_parts.append(
            f'<polyline points="{pts}" fill="none" stroke="{r.get("color","#0284c7")}" '
            f'stroke-width="{rw:.1f}" stroke-opacity="0.35" stroke-linecap="round" stroke-linejoin="round">'
            f'<title>{html.escape(r.get("name",""))} ({r.get("width_mm",0)}mm)</title></polyline>'
        )

    # Mounting holes
    for h in spec.get('mounting_holes', []):
        hx, hy = sx(h['x']), sy(h['y'])
        kr = (h.get('keepout', 6.5) / 2.0) * scale
        dr = (h.get('drill', 3.2) / 2.0) * scale
        hole_parts.append(f'<circle cx="{hx:.1f}" cy="{hy:.1f}" r="{kr:.1f}" fill="#fef3c7" fill-opacity="0.35" stroke="#f59e0b" stroke-dasharray="4,2" stroke-width="1.2"/>')
        hole_parts.append(f'<circle cx="{hx:.1f}" cy="{hy:.1f}" r="{dr:.1f}" fill="#ffffff" stroke="#334155" stroke-width="1.8"/>')
        hole_parts.append(f'<text x="{hx:.1f}" y="{hy+3.5:.1f}" font-size="9" font-weight="bold" text-anchor="middle" fill="#334155">{html.escape(h.get("name","H"))}</text>')

    # SMT Fiducials
    for f in spec.get('fiducials', []):
        fx, fy = sx(f['x']), sy(f['y'])
        fr = max(4.0, (f.get('pad_mm', 1.0) / 2.0) * scale)
        kr = 3.0 * scale
        fname = html.escape(f.get('name', 'FID'))
        fid_parts.append(
            f'<g><title>{fname} ({f["x"]},{f["y"]})mm | Ø{f.get("pad_mm",1.0)}mm pad, 3mm clear ring</title>'
            f'<circle cx="{fx:.1f}" cy="{fy:.1f}" r="{kr:.1f}" fill="none" stroke="#d97706" stroke-dasharray="2,3" stroke-width="0.9" opacity="0.65"/>'
            f'<circle cx="{fx:.1f}" cy="{fy:.1f}" r="{fr:.1f}" fill="#f59e0b" stroke="#92400e" stroke-width="1.2"/>'
            f'<line x1="{fx-fr-3:.1f}" y1="{fy:.1f}" x2="{fx+fr+3:.1f}" y2="{fy:.1f}" stroke="#92400e" stroke-width="0.9"/>'
            f'<line x1="{fx:.1f}" y1="{fy-fr-3:.1f}" x2="{fx:.1f}" y2="{fy+fr+3:.1f}" stroke="#92400e" stroke-width="0.9"/>'
            f'</g>'
        )

    # Components (auto-scaled labels strictly clipped inside box + rich hover inspector)
    for c in spec.get('components', []):
        x1, y1, x2, y2 = rect_of(c)
        cx, cy = sx(x1), sy(y2)
        cw, ch = c['w'] * scale, c['h'] * scale
        is_bot = c.get('layer', 'top') == 'bottom'
        fill = '#eff6ff' if not is_bot else '#f5f3ff'
        stroke = '#1d4ed8' if not is_bot else '#7c3aed'
        ref_txt = str(c['ref'])
        desc_txt = str(c.get('desc', ''))
        tip = f"{ref_txt}: {desc_txt} | 中心({c['x']}, {c['y']})mm | 尺寸 {c['w']}×{c['h']}mm | rot={c.get('rot',0)}° [{c.get('layer','top')}]"
        # Dynamically fit font size inside box width & height
        fs = max(5.5, min(11.5, (ch - 3.0) * 0.62, (cw - 3.0) / (max(len(ref_txt), 2) * 0.66)))
        show_desc = bool(desc_txt) and cw >= 62 and ch >= 36
        if show_desc:
            max_chars = max(4, int((cw - 8) / 7.5))
            short_desc = desc_txt if len(desc_txt) <= max_chars else desc_txt[:max_chars - 1] + '…'
            label_svg = (
                f'<text x="{cx+cw/2:.1f}" y="{cy+ch/2-2:.1f}" font-size="{fs:.1f}" font-weight="700" text-anchor="middle" fill="#0f172a">{html.escape(ref_txt)}</text>'
                f'<text x="{cx+cw/2:.1f}" y="{cy+ch/2+11:.1f}" font-size="8.5" text-anchor="middle" fill="#475569">{html.escape(short_desc)}</text>'
            )
        else:
            label_svg = (
                f'<text x="{cx+cw/2:.1f}" y="{cy+ch/2+fs*0.35:.1f}" font-size="{fs:.1f}" font-weight="700" text-anchor="middle" fill="#0f172a">{html.escape(ref_txt)}</text>'
            )
        comp_parts.append(
            f'<g class="comp" data-info="{html.escape(tip, quote=True)}">'
            f'<title>{html.escape(tip)}</title>'
            f'<rect x="{cx:.1f}" y="{cy:.1f}" width="{cw:.1f}" height="{ch:.1f}" rx="2.5" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="1.4"/>'
            f'{label_svg}'
            f'</g>'
        )

    status_badge = (
        '<span style="background:#dcfce7;color:#166534;padding:4px 10px;border-radius:6px;font-weight:bold;">PASS: 0 Collisions</span>'
        if not issues else
        f'<span style="background:#fee2e2;color:#991b1b;padding:4px 10px;border-radius:6px;font-weight:bold;">FOUND {len(issues)} ISSUE(S)</span>'
    )
    issue_list = ''.join(f'<li>{html.escape(i)}</li>' for i in issues) or '<li>All components clear board edges, mounting holes, keepouts, and neighbors.</li>'
    zone_legend_html = ''.join(zone_legend_items)

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<title>{html.escape(spec.get('title', 'PCB Pre-Layout Preview'))}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; margin: 18px; background: #f8fafc; color: #0f172a; }}
  .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 14px 16px; margin-bottom: 14px; box-shadow: 0 1px 3px rgba(0,0,0,0.05); }}
  .toolbar {{ display: flex; flex-wrap: wrap; gap: 14px; align-items: center; margin-bottom: 10px; font-size: 13px; }}
  .toolbar label {{ display: inline-flex; align-items: center; gap: 4px; cursor: pointer; user-select: none; }}
  .legend {{ display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }}
  #inspector {{ padding: 6px 10px; border-radius: 6px; background: #f1f5f9; border: 1px solid #cbd5e1; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px; color: #0f172a; margin-bottom: 10px; }}
  svg {{ background: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px; max-width: 100%; height: auto; display: block; }}
  .comp rect {{ transition: fill 0.1s, stroke-width 0.1s; cursor: pointer; }}
  .comp:hover rect {{ fill: #fde68a; stroke: #b45309; stroke-width: 2.2; }}
  ul {{ margin: 8px 0 0 18px; line-height: 1.6; }}
</style>
</head>
<body>
  <div class="card">
    <h2 style="margin:0 0 8px 0;">{html.escape(spec.get('title', 'PCB Pre-Layout Preview'))}</h2>
    <div>Board: <b>{W} mm × {H} mm</b> | Components: <b>{len(spec.get('components',[]))}</b> | {status_badge}</div>
  </div>
  <div class="card">
    <div class="toolbar">
      <b>图层开关：</b>
      <label><input type="checkbox" checked onchange="toggleLayer('layer-zones', this.checked)"> 功能分区底色</label>
      <label><input type="checkbox" onchange="toggleLayer('layer-zone-titles', this.checked)"> 分区浮动标题</label>
      <label><input type="checkbox" checked onchange="toggleLayer('layer-keepouts', this.checked)"> 隔离禁布槽</label>
      <label><input type="checkbox" checked onchange="toggleLayer('layer-routes', this.checked)"> 关键电流/差分通道</label>
      <label><input type="checkbox" checked onchange="toggleLayer('layer-fids', this.checked)"> Mark定位点</label>
    </div>
    <div class="legend">{zone_legend_html}</div>
    <div id="inspector">鼠标悬停在任意器件/隔离槽/通道上查看精确坐标、封装尺寸与功能说明…</div>
    <svg viewBox="0 0 {svg_w} {svg_h}" width="{svg_w}" height="{svg_h}">
      <defs>
        <pattern id="keepoutHatch" width="8" height="8" patternTransform="rotate(45 0 0)" patternUnits="userSpaceOnUse">
          <rect width="8" height="8" fill="#fee2e2" fill-opacity="0.65"/>
          <line x1="0" y1="0" x2="0" y2="8" stroke="#dc2626" stroke-width="2" stroke-opacity="0.65"/>
        </pattern>
      </defs>
      <g id="layer-grid">{''.join(grid_parts)}</g>
      <g id="layer-zones">{''.join(zone_parts)}</g>
      <g id="layer-keepouts">{''.join(keepout_parts)}</g>
      <g id="layer-routes">{''.join(route_parts)}</g>
      <g id="layer-holes">{''.join(hole_parts)}</g>
      <g id="layer-fids">{''.join(fid_parts)}</g>
      <g id="layer-comps">{''.join(comp_parts)}</g>
      <g id="layer-zone-titles" style="display:none;">{''.join(zone_title_parts)}</g>
      <rect x="{sx(0):.1f}" y="{sy(H):.1f}" width="{W*scale:.1f}" height="{H*scale:.1f}" rx="{spec.get('corner_radius_mm',0)*scale:.1f}" fill="none" stroke="#0f172a" stroke-width="2.5"/>
    </svg>
  </div>
  <div class="card">
    <h3 style="margin:0 0 6px 0;">Automated Collision &amp; Clearance Report</h3>
    <ul>{issue_list}</ul>
  </div>
  <script>
    function toggleLayer(id, show) {{
      var el = document.getElementById(id);
      if (el) el.style.display = show ? '' : 'none';
    }}
    var insp = document.getElementById('inspector');
    document.querySelectorAll('.comp').forEach(function(g) {{
      g.addEventListener('mouseenter', function() {{ insp.textContent = g.getAttribute('data-info'); }});
    }});
  </script>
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
