/**
 * SunY JLCEDA Pro — Read-Only PCB Deep Diagnostics & DFM/EMI Auditor
 *
 * STRICTLY READ-ONLY: Performs ZERO create/modify/delete/rebuild/save operations!
 * Safe to run on any existing, legacy, or third-party JLCEDA Pro PCB project.
 *
 * Optional __CLI__.args:
 * {
 *   "originMil": [4000, 4000],
 *   "schDesignators": ["U1", "R1", ...],   // optional list from schematic netlist for 1:1 sync check
 *   "viaClearanceExtraMm": 0.15
 * }
 */
const args = (typeof __CLI__ !== 'undefined' && __CLI__.args) ? __CLI__.args : {};
const MM = 1.0 / 0.0254;
const viaExtraMm = args.viaClearanceExtraMm ?? 0.15;

let pcbs = [];
for (let i = 0; i < 15; i++) {
  pcbs = await eda.dmt_Pcb.getAllPcbsInfo().catch(() => []);
  if (Array.isArray(pcbs) && pcbs.length) break;
  await new Promise(r => setTimeout(r, 800));
}
if (!Array.isArray(pcbs) || !pcbs.length) throw new Error('NO_PCB_FOUND');
const pcb = pcbs[0];
const tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
if (!tabId || !(await eda.dmt_EditorControl.waitForDocumentReady(tabId, 60000))) {
  throw new Error('PCB_DOCUMENT_NOT_READY');
}
await eda.dmt_EditorControl.activateDocument(tabId);

const comps   = (await eda.pcb_PrimitiveComponent.getAll().catch(() => [])) || [];
const lines   = (await eda.pcb_PrimitiveLine.getAll().catch(() => [])) || [];
const vias    = (await eda.pcb_PrimitiveVia.getAll().catch(() => [])) || [];
const pours   = (await eda.pcb_PrimitivePour.getAll().catch(() => [])) || [];
const attrs   = (await eda.pcb_PrimitiveAttribute.getAll().catch(() => [])) || [];
const strings = (await eda.pcb_PrimitiveString.getAll().catch(() => [])) || [];
const regions = (await eda.pcb_PrimitiveRegion.getAll().catch(() => [])) || [];
const drcRaw  = (await eda.pcb_Drc.check(true, false, true).catch(() => [])) || [];
const ratRaw  = await eda.pcb_Document.getRatlines().catch(() => null);

// 1. Detect Board Outline Bounding Box (Layer 11: Polylines, Lines & Arcs!) in mil -> mm
let minXMil = Infinity, maxXMil = -Infinity, minYMil = Infinity, maxYMil = -Infinity;
let outlineSegs = 0;

function absorbPolySource(src) {
  if (!Array.isArray(src)) return;
  if (src[0] === 'R' && src.length >= 5) {
    // Rectangle ['R', x, topY, w, h, ...]
    const x = Number(src[1]), topY = Number(src[2]), w = Number(src[3]), h = Number(src[4]);
    if ([x, topY, w, h].every(Number.isFinite)) {
      outlineSegs++;
      minXMil = Math.min(minXMil, x, x + w); maxXMil = Math.max(maxXMil, x, x + w);
      minYMil = Math.min(minYMil, topY - h, topY); maxYMil = Math.max(maxYMil, topY - h, topY);
    }
    return;
  }
  // Walk coordinate pairs from polygon/polyline command arrays (e.g. [x0, y0, 'L', x1, y1, 'ARC', deg, x2, y2, ...])
  let i = 0;
  while (i < src.length) {
    if (Array.isArray(src[i])) { absorbPolySource(src[i]); i++; continue; }
    if (typeof src[i] === 'string') {
      const cmd = src[i].toUpperCase();
      if (cmd === 'ARC' || cmd === 'CARC') { i += 2; continue; } // skip cmd + angle/radius
      i++; continue;
    }
    if (typeof src[i] === 'number' && typeof src[i + 1] === 'number') {
      const x = src[i], y = src[i + 1];
      if (Number.isFinite(x) && Number.isFinite(y)) {
        outlineSegs++;
        minXMil = Math.min(minXMil, x); maxXMil = Math.max(maxXMil, x);
        minYMil = Math.min(minYMil, y); maxYMil = Math.max(maxYMil, y);
      }
      i += 2;
      continue;
    }
    i++;
  }
}

const polylines = (await (eda.pcb_PrimitivePolyline?.getAll?.().catch(() => []))) || [];
for (const pl of (Array.isArray(polylines) ? polylines : [])) {
  if (!pl || !pl.getState_Layer || pl.getState_Layer() !== 11) continue;
  const poly = pl.getState_Polygon ? pl.getState_Polygon() : null;
  if (poly && poly.getSource) absorbPolySource(poly.getSource());
}

for (const l of lines) {
  if (!l || !l.getState_Layer) continue;
  if (l.getState_Layer() === 11) {
    outlineSegs++;
    const x1 = l.getState_StartX(), y1 = l.getState_StartY();
    const x2 = l.getState_EndX(),   y2 = l.getState_EndY();
    minXMil = Math.min(minXMil, x1, x2);
    maxXMil = Math.max(maxXMil, x1, x2);
    minYMil = Math.min(minYMil, y1, y2);
    maxYMil = Math.max(maxYMil, y1, y2);
  }
}
const arcs = (await (eda.pcb_PrimitiveArc?.getAll?.().catch(() => []))) || [];
for (const a of (Array.isArray(arcs) ? arcs : [])) {
  if (a && a.getState_Layer && a.getState_Layer() === 11) {
    const x1 = a.getState_StartX?.(), y1 = a.getState_StartY?.();
    const x2 = a.getState_EndX?.(),   y2 = a.getState_EndY?.();
    if (Number.isFinite(x1) && Number.isFinite(y1)) {
      outlineSegs++;
      minXMil = Math.min(minXMil, x1, x2); maxXMil = Math.max(maxXMil, x1, x2);
      minYMil = Math.min(minYMil, y1, y2); maxYMil = Math.max(maxYMil, y1, y2);
    }
  }
}
if (!Number.isFinite(minXMil)) {
  // Fallback to component extents
  for (const c of comps) {
    if (!c || !c.getState_X) continue;
    const x = c.getState_X(), y = c.getState_Y();
    minXMil = Math.min(minXMil, x); maxXMil = Math.max(maxXMil, x);
    minYMil = Math.min(minYMil, y); maxYMil = Math.max(maxYMil, y);
  }
}
const oxMil = Number.isFinite(minXMil) ? minXMil : (Array.isArray(args.originMil) ? args.originMil[0] : 4000);
const oyMil = Number.isFinite(minYMil) ? minYMil : (Array.isArray(args.originMil) ? args.originMil[1] : 4000);
const boardW = Number.isFinite(maxXMil) ? Math.round(((maxXMil - minXMil) / MM) * 100) / 100 : 0;
const boardH = Number.isFinite(maxYMil) ? Math.round(((maxYMil - minYMil) / MM) * 100) / 100 : 0;

const toBoardX = v => (v - oxMil) / MM;
const toBoardY = v => (v - oyMil) / MM;
const toMm = v => v / MM;

// 2. Components, Live Pin Bounding Boxes, Single-vs-Double Sided SMT & V-Cut MLCC Edge Stress Audit
const pcbDesSet = new Set();
const topComps = [], bottomComps = [];
const mlccNearEdge = [];
const bodyByRef = {};
let fiducialCount = 0;

for (const c of comps) {
  if (!c) continue;
  const des = String(c.getState_Designator ? c.getState_Designator() : '');
  const layer = c.getState_Layer ? c.getState_Layer() : 1;
  const x = toBoardX(c.getState_X()), y = toBoardY(c.getState_Y());
  if (des) pcbDesSet.add(des);
  if (/^(FID|MARK)/i.test(des)) fiducialCount++;
  if (layer === 2) bottomComps.push(des);
  else topComps.push(des);

  if (boardW > 10 && boardH > 10 && /^C\d+/i.test(des)) {
    const edgeDist = Math.min(x, boardW - x, y, boardH - y);
    if (edgeDist < 3.0) {
      mlccNearEdge.push({ ref: des, edgeDistMm: Math.round(edgeDist * 100) / 100 });
    }
  }
}

// Compute live component bounding boxes from real pins for silkscreen proximity audit
for (let i = 0; i < comps.length; i += 25) {
  const slice = comps.slice(i, i + 25);
  const batch = await Promise.all(slice.map(c =>
    (c && c.getState_PrimitiveId)
      ? eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId()).catch(() => [])
      : Promise.resolve([])
  ));
  for (let k = 0; k < slice.length; k++) {
    const c = slice[k];
    if (!c || !c.getState_Designator) continue;
    const des = String(c.getState_Designator());
    const cx0 = toBoardX(c.getState_X()), cy0 = toBoardY(c.getState_Y());
    let x1 = cx0 - 0.6, x2 = cx0 + 0.6, y1 = cy0 - 0.5, y2 = cy0 + 0.5;
    const pins = Array.isArray(batch[k]) ? batch[k] : [];
    for (const p of pins) {
      if (!p || !p.getState_X) continue;
      const px = toBoardX(p.getState_X()), py = toBoardY(p.getState_Y());
      const pr = (/^(R|C|LED)\d+/i.test(des) && pins.length <= 2) ? 0.48 : 0.75;
      x1 = Math.min(x1, px - pr); x2 = Math.max(x2, px + pr);
      y1 = Math.min(y1, py - pr); y2 = Math.max(y2, py + pr);
    }
    bodyByRef[des] = { cx: (x1 + x2) / 2, cy: (y1 + y2) / 2, hw: (x2 - x1) / 2, hh: (y2 - y1) / 2 };
  }
}

// 3. Copper Track Layer Distribution, Width Extremes & Edge Clearance Audit
const tracksByLayer = {};
let minTrackMil = Infinity;
let sub4MilTracks = 0, sub6MilTracks = 0;
const tracksNearEdge = [];
const netMinWidthMil = {};

for (const l of lines) {
  if (!l || !l.getState_Layer) continue;
  const layer = l.getState_Layer();
  if (![1, 2, 15, 16, 17, 18].includes(layer)) continue;
  tracksByLayer[layer] = (tracksByLayer[layer] || 0) + 1;

  const wMil = l.getState_LineWidth ? l.getState_LineWidth() : 0;
  if (wMil > 0) {
    if (wMil < minTrackMil) minTrackMil = wMil;
    if (wMil < 3.95) sub4MilTracks++;
    else if (wMil < 5.95) sub6MilTracks++;
    const net = l.getState_Net ? String(l.getState_Net()) : '';
    if (net) {
      if (!(net in netMinWidthMil) || wMil < netMinWidthMil[net]) netMinWidthMil[net] = Math.round(wMil * 100) / 100;
    }
  }

  if (boardW > 10 && boardH > 10) {
    const x1 = toBoardX(l.getState_StartX()), y1 = toBoardY(l.getState_StartY());
    const x2 = toBoardX(l.getState_EndX()),   y2 = toBoardY(l.getState_EndY());
    const halfW = toMm(wMil) / 2;
    const minEdge = Math.min(x1, boardW - x1, y1, boardH - y1, x2, boardW - x2, y2, boardH - y2) - halfW;
    if (minEdge < 0.45 && tracksNearEdge.length < 20) {
      tracksNearEdge.push({ net: l.getState_Net?.() || '', layer, edgeMm: Math.round(minEdge * 100) / 100 });
    }
  }
}

// 4. Via Size (JLCPCB Economy Micro-Via Fee Check) & Edge Clearance Audit
let microViasCount = 0;
let smallAnnularVias = 0;
const viasNearEdge = [];
const viaCircles = [];

for (const v of vias) {
  if (!v || !v.getState_X) continue;
  const holeMm = toMm(v.getState_HoleDiameter ? v.getState_HoleDiameter() : 11.81);
  const odMm   = toMm(v.getState_Diameter ? v.getState_Diameter() : 23.62);
  const x = toBoardX(v.getState_X()), y = toBoardY(v.getState_Y());
  viaCircles.push({ x, y, r: odMm / 2 + viaExtraMm, net: v.getState_Net?.() || '' });

  if (holeMm < 0.295) microViasCount++;
  if ((odMm - holeMm) / 2 < 0.095) smallAnnularVias++;
  if (boardW > 10 && boardH > 10) {
    const edgeD = Math.min(x, boardW - x, y, boardH - y) - odMm / 2;
    if (edgeD < 0.45 && viasNearEdge.length < 20) {
      viasNearEdge.push({ net: v.getState_Net?.() || '', edgeMm: Math.round(edgeD * 100) / 100 });
    }
  }
}

// 5. Copper Pour & Dead-Copper (preserveSilos) Audit
const pourReport = [];
let deadCopperRiskPours = 0;
for (const p of pours) {
  if (!p) continue;
  const silos = Boolean(p.getState_PreserveSilos ? p.getState_PreserveSilos() : false);
  if (silos) deadCopperRiskPours++;
  pourReport.push({
    name: p.getState_PourName ? p.getState_PourName() : '',
    net: p.getState_Net ? p.getState_Net() : '',
    layer: p.getState_Layer ? p.getState_Layer() : 0,
    preserveSilos: silos,
  });
}

// 6. Read-Only Silkscreen Quality & Hand-Soldering Proximity Audit (Vector + TrueType/Arial BBox)
const ttfCharAdvance = ch => {
  if ('MWmw'.includes(ch)) return 0.92;
  if ('Iil.!|'.includes(ch)) return 0.36;
  if ('0123456789'.includes(ch)) return 0.62;
  if ('+-=_/ '.includes(ch)) return 0.58;
  if (ch >= 'A' && ch <= 'Z') return 0.76;
  return 0.64;
};
const textDims = (txt, fsMil, lwMil, rot, fontFamily = 'default') => {
  const fsMm = toMm(fsMil), lwMm = toMm(lwMil);
  const s = String(txt || '');
  let wMm, hMm;
  if (fontFamily && String(fontFamily).toLowerCase() !== 'default') {
    let adv = 0;
    for (let i = 0; i < s.length; i++) adv += ttfCharAdvance(s[i]);
    wMm = fsMm * (Math.max(adv, 0.7) + 0.32);
    hMm = fsMm * 1.12;
  } else {
    hMm = fsMm * 1.28 + lwMm * 1.4;
    wMm = fsMm * (0.98 * Math.max(s.length, 1) + 0.40) + lwMm * 1.4;
  }
  return (Math.abs((rot % 180) - 90) < 1) ? [hMm, wMm] : [wMm, hMm];
};
const rectIntersects = (ax1, ay1, ax2, ay2, bx1, by1, bx2, by2) =>
  !(ax2 <= bx1 || ax1 >= bx2 || ay2 <= by1 || ay1 >= by2);
const rectHitsCircle = (x1, y1, x2, y2, cx, cy, r) => {
  const nx = Math.max(x1, Math.min(cx, x2));
  const ny = Math.max(y1, Math.min(cy, y2));
  return (nx - cx) ** 2 + (ny - cy) ** 2 < r * r;
};

const topSilk = [];
const silkEdgeDists = [];
const silkFonts = {};
let thinSilkCount = 0;
for (const a of attrs) {
  if (!a || !a.getState_ValueVisible || !a.getState_ValueVisible() || a.getState_Layer() !== 3) continue;
  const txt = String(a.getState_Value());
  const ff = a.getState_FontFamily ? String(a.getState_FontFamily() || 'default') : 'default';
  const fs = a.getState_FontSize(), lw = a.getState_LineWidth(), rot = a.getState_Rotation();
  silkFonts[ff] = (silkFonts[ff] || 0) + 1;
  if (lw < 4.9) thinSilkCount++;
  const [tw, th] = textDims(txt, fs, lw, rot, ff);
  const x = toBoardX(a.getState_X()), y = toBoardY(a.getState_Y());
  topSilk.push({ txt, x1: x - tw / 2, y1: y - th / 2, x2: x + tw / 2, y2: y + th / 2 });
  const b = bodyByRef[txt];
  if (b) {
    const ed = Math.hypot(Math.max(0, Math.abs(x - b.cx) - b.hw), Math.max(0, Math.abs(y - b.cy) - b.hh));
    silkEdgeDists.push({ ref: txt, ed: Math.round(ed * 100) / 100 });
  }
}
for (const s of strings) {
  if (!s || s.getState_Layer() !== 3) continue;
  const txt = String(s.getState_Text());
  const ff = s.getState_FontFamily ? String(s.getState_FontFamily() || 'default') : 'default';
  const fs = s.getState_FontSize(), lw = s.getState_LineWidth(), rot = s.getState_Rotation();
  silkFonts[ff] = (silkFonts[ff] || 0) + 1;
  if (lw < 4.9) thinSilkCount++;
  const [tw, th] = textDims(txt, fs, lw, rot, ff);
  const x = toBoardX(s.getState_X()), y = toBoardY(s.getState_Y());
  topSilk.push({ txt, x1: x - tw / 2, y1: y - th / 2, x2: x + tw / 2, y2: y + th / 2 });
}
silkEdgeDists.sort((a, b) => b.ed - a.ed);
const silkMedianEdgeDistMm = silkEdgeDists.length ? silkEdgeDists[Math.floor(silkEdgeDists.length / 2)].ed : null;
const silkMaxEdgeDistMm = silkEdgeDists.length ? silkEdgeDists[0].ed : null;
const silkOver2_5mm = silkEdgeDists.filter(d => d.ed > 2.5).length;
const silkOver4_0mm = silkEdgeDists.filter(d => d.ed > 4.0).length;

const silkOverlaps = [];
for (let i = 0; i < topSilk.length; i++) {
  for (let j = i + 1; j < topSilk.length; j++) {
    if (rectIntersects(topSilk[i].x1, topSilk[i].y1, topSilk[i].x2, topSilk[i].y2, topSilk[j].x1, topSilk[j].y1, topSilk[j].x2, topSilk[j].y2)) {
      silkOverlaps.push([topSilk[i].txt, topSilk[j].txt]);
    }
  }
}
const silkViaHits = [];
for (const it of topSilk) {
  for (const v of viaCircles) {
    if (rectHitsCircle(it.x1, it.y1, it.x2, it.y2, v.x, v.y, v.r)) {
      silkViaHits.push({ txt: it.txt, viaNet: v.net });
      break;
    }
  }
}

// 7. DRC & Ratlines Summary + Optional Schematic Sync Diff
const drcSummary = (Array.isArray(drcRaw) ? drcRaw : []).filter(Boolean).map(c => ({
  cat: c.name,
  subs: (c.list || []).map(s => ({ rule: s.name, count: (s.list || []).length }))
}));
const ratlinesTotal = ratRaw && typeof ratRaw.total === 'number' ? ratRaw.total : (Array.isArray(ratRaw) ? ratRaw.length : -1);

let syncDiff = null;
if (Array.isArray(args.schDesignators) && args.schDesignators.length) {
  const schSet = new Set(args.schDesignators.map(String));
  const inSchOnly = [...schSet].filter(r => !pcbDesSet.has(r)).sort();
  const inPcbOnly = [...pcbDesSet].filter(r => !schSet.has(r) && !/^(FID|H|M|TP)/i.test(r)).sort();
  syncDiff = { schCount: schSet.size, pcbCount: pcbDesSet.size, inSchOnly, inPcbOnly };
}

// 8. Synthesize P0 / P1 / P2 Findings & Score
const findings = { P0: [], P1: [], P2: [] };
if (drcSummary.length > 0) findings.P0.push(`Native DRC reported ${drcSummary.length} error category(s): ${drcSummary.map(d => d.cat).join(', ')}`);
if (ratlinesTotal > 0) findings.P0.push(`${ratlinesTotal} unrouted ratline(s) remain on PCB`);
if (syncDiff && (syncDiff.inSchOnly.length || syncDiff.inPcbOnly.length)) {
  findings.P0.push(`Schematic/PCB desync: inSchOnly=${syncDiff.inSchOnly.length}, inPcbOnly=${syncDiff.inPcbOnly.length}`);
}
if (sub4MilTracks > 0) findings.P0.push(`${sub4MilTracks} track segment(s) < 4mil (below standard 4L JLCPCB economy safety)`);
if (smallAnnularVias > 0) findings.P0.push(`${smallAnnularVias} via(s) have annular ring < 0.10mm`);

if (deadCopperRiskPours > 0) findings.P1.push(`${deadCopperRiskPours} copper pour(s) have preserveSilos=true (dead copper island risk)`);
if ((tracksByLayer[15] || 0) > 60) findings.P1.push(`Inner1 (L2 GND plane) contains ${tracksByLayer[15]} track segments — verify reference plane integrity`);
if (tracksNearEdge.length > 0 || viasNearEdge.length > 0) {
  findings.P1.push(`Copper near board edge (<0.45mm): ${tracksNearEdge.length} tracks, ${viasNearEdge.length} vias`);
}
if (silkOverlaps.length > 0) findings.P1.push(`${silkOverlaps.length} silkscreen text-on-text overlap(s) detected`);
if (silkViaHits.length > 0) findings.P1.push(`${silkViaHits.length} silkscreen label(s) overlap or sit too close to vias`);
if (thinSilkCount > 0) findings.P1.push(`${thinSilkCount} silkscreen item(s) have stroke width < 5mil (washout risk on fab)`);
if (silkOver4_0mm > 10 || (silkMedianEdgeDistMm !== null && silkMedianEdgeDistMm > 2.5)) {
  findings.P1.push(`Silkscreen designator drift hurts hand soldering: median=${silkMedianEdgeDistMm}mm, >4.0mm count=${silkOver4_0mm}`);
}
if (mlccNearEdge.length > 0) findings.P1.push(`${mlccNearEdge.length} MLCC capacitor(s) within 3.0mm of board edge (V-Cut flex-crack risk if panelized)`);

if (boardW > 100.2 || boardH > 100.2) findings.P2.push(`Board size ${boardW}x${boardH}mm exceeds JLCPCB <=100x100mm economy tier`);
if (bottomComps.length > 0 && bottomComps.length <= 12) {
  findings.P2.push(`Only ${bottomComps.length} component(s) on Bottom Layer (${bottomComps.join(', ')}) — moving to Top eliminates double-sided SMT fee`);
}
if (microViasCount > 0) findings.P2.push(`${microViasCount} via(s) with drill < 0.30mm (triggers extra micro-via fee on economy tiers)`);

let score = 100 - findings.P0.length * 20 - findings.P1.length * 5 - findings.P2.length * 2;
score = Math.max(0, Math.min(100, score));

return {
  readOnly: true,
  pcbName: pcb.name || 'PCB1',
  score,
  board: { widthMm: boardW, heightMm: boardH, outlineSegs, economy100x100: boardW <= 100.2 && boardH <= 100.2 },
  components: { total: comps.length, top: topComps.length, bottom: bottomComps.length, bottomList: bottomComps.slice(0, 20), fiducialsDetected: fiducialCount },
  routing: {
    tracksTotal: Object.values(tracksByLayer).reduce((a, b) => a + b, 0),
    tracksByLayer,
    minTrackMil: Number.isFinite(minTrackMil) ? Math.round(minTrackMil * 100) / 100 : null,
    sub4MilTracks, sub6MilTracks,
    viasTotal: vias.length, microViasCount, smallAnnularVias,
    tracksNearEdgeCount: tracksNearEdge.length, viasNearEdgeCount: viasNearEdge.length,
    tracksNearEdgeSamples: tracksNearEdge.slice(0, 8),
    viasNearEdgeSamples: viasNearEdge.slice(0, 8),
  },
  pours: { count: pours.length, deadCopperRiskPours, details: pourReport },
  regionsCount: regions.length,
  mlccNearEdgeCount: mlccNearEdge.length,
  mlccNearEdgeSamples: mlccNearEdge.slice(0, 10),
  silkscreen: {
    topCount: topSilk.length,
    fontFamilies: silkFonts,
    overlapsCount: silkOverlaps.length,
    overlapsSamples: silkOverlaps.slice(0, 12),
    viaHitsCount: silkViaHits.length,
    viaHitsSamples: silkViaHits.slice(0, 12),
    thinSilkCount,
    medianEdgeDistMm: silkMedianEdgeDistMm,
    maxEdgeDistMm: silkMaxEdgeDistMm,
    over2_5mmCount: silkOver2_5mm,
    over4_0mmCount: silkOver4_0mm,
    worstProximitySamples: silkEdgeDists.slice(0, 10),
  },
  drc: { errorCategories: drcSummary.length, summary: drcSummary, ratlinesTotal },
  syncDiff,
  findings,
};
