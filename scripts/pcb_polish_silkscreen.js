/**
 * SunY JLCEDA Pro — Generic Zero-Overlap Designator & Connector Pin Silkscreen Engine
 *
 * Reposition ALL component Designator attributes (PCB_PrimitiveAttribute) and place
 * optional pin-by-pin / group / board silkscreen labels (PCB_PrimitiveString on Layer 3)
 * with strict collision avoidance against:
 *   - All live component pads (via getAllPinsByPrimitiveId — NEVER standalone getAll pads!)
 *   - All live routing & stitching vias (pcb_PrimitiveVia.getAll)
 *   - Mounting holes (R >= 3.4mm) & SMT fiducials (R >= 3.1mm)
 *   - Other components' physical body boxes (from layout spec)
 *   - All previously placed silkscreen text boxes (0 text-on-text overlap)
 *   - JLCPCB minimum silkscreen line width (>= 6 mil = 0.1524mm)
 *
 * Input (__CLI__.args):
 * {
 *   "width_mm": 100.0,
 *   "height_mm": 99.0,
 *   "originMil": [4000, 4000],
 *   "components": [ { "ref": "U1", "x": 40, "y": 50, "w": 10, "h": 10 } ],
 *   "mounting_holes": [ { "name": "H1", "x": 4.5, "y": 4.5 } ],
 *   "fiducials": [ { "name": "FID1", "x": 10.2, "y": 4.5 } ],
 *   "pin_labels": [ { "ref": "J1", "pin": "1", "text": "24V", "dir": "right", "offset_mm": 2.4 } ],
 *   "board_labels": [ { "text": "BOARD V1.0", "x": 50, "y": 95, "fontSizeMm": 1.4, "lineWidthMm": 0.22 } ],
 *   "clearExistingStrings": true,
 *   "hideNonDesignatorAttributes": true
 * }
 */
const spec = (typeof __CLI__ !== 'undefined' && __CLI__.args) ? __CLI__.args : {};
const MM = 1.0 / 0.0254;
const OX = Array.isArray(spec.originMil) ? spec.originMil[0] : 4000;
const OY = Array.isArray(spec.originMil) ? spec.originMil[1] : 4000;
const W = spec.width_mm || 100.0;
const H = spec.height_mm || 100.0;
const rx = x => Math.round((OX + x * MM) * 100) / 100;
const ry = y => Math.round((OY + y * MM) * 100) / 100;
const rl = v => Math.round(v * MM * 100) / 100;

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

if (spec.clearExistingStrings !== false) {
  const oldStrIds = await eda.pcb_PrimitiveString.getAllPrimitiveId().catch(() => []);
  if (Array.isArray(oldStrIds) && oldStrIds.length) {
    await eda.pcb_PrimitiveString.delete(oldStrIds).catch(() => {});
  }
}

// 1. Build body, pad, hole, fiducial & via obstacle maps
const bodyByRef = {};
const bodyBoxes = [];
for (const c of (spec.components || [])) {
  const b = {
    ref: c.ref,
    x1: c.x - (c.w || 2) / 2, y1: c.y - (c.h || 2) / 2,
    x2: c.x + (c.w || 2) / 2, y2: c.y + (c.h || 2) / 2,
    cx: c.x, cy: c.y, w: c.w || 2, h: c.h || 2
  };
  bodyByRef[c.ref] = b;
  bodyBoxes.push(b);
}

const padCircles = [];
const pinMap = {};
const compPosByRef = {};
const allCompIds = (await eda.pcb_PrimitiveComponent.getAllPrimitiveId().catch(() => [])) || [];
const allComps = allCompIds.length ? (await eda.pcb_PrimitiveComponent.get(allCompIds).catch(() => [])) : [];
const desByCompId = {};
for (const c of (Array.isArray(allComps) ? allComps : [])) {
  if (!c) continue;
  const cid = c.getState_PrimitiveId();
  const des = c.getState_Designator();
  desByCompId[cid] = des;
  compPosByRef[des] = { x: (c.getState_X() - OX) / MM, y: (c.getState_Y() - OY) / MM, cid };
}

for (let i = 0; i < allCompIds.length; i += 25) {
  const slice = allCompIds.slice(i, i + 25);
  const batch = await Promise.all(slice.map(cid => eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(cid).catch(() => [])));
  for (let k = 0; k < slice.length; k++) {
    const des = desByCompId[slice[k]] || '';
    const list = [];
    for (const p of (Array.isArray(batch[k]) ? batch[k] : [])) {
      if (!p || !p.getState_X) continue;
      const px = (p.getState_X() - OX) / MM;
      const py = (p.getState_Y() - OY) / MM;
      const num = p.getState_PadNumber ? String(p.getState_PadNumber()) : '';
      const net = p.getState_Net ? String(p.getState_Net()) : '';
      list.push({ num, net, x: px, y: py });
      let pr = 0.65;
      if (des.startsWith('EC')) pr = 1.6;
      else if (des.startsWith('L')) pr = 1.8;
      else if (des.startsWith('J') || des.startsWith('JP')) pr = 1.15;
      padCircles.push({ x: px, y: py, r: pr, ref: des });
    }
    pinMap[des] = list;
  }
}

for (const h of (spec.mounting_holes || [])) padCircles.push({ x: h.x, y: h.y, r: 3.4, ref: h.name || 'HOLE' });
for (const f of (spec.fiducials || [])) padCircles.push({ x: f.x, y: f.y, r: 3.1, ref: f.name || 'FID' });
const allVias = (await eda.pcb_PrimitiveVia.getAll().catch(() => [])) || [];
for (const v of allVias) {
  if (!v || !v.getState_X) continue;
  padCircles.push({ x: (v.getState_X() - OX) / MM, y: (v.getState_Y() - OY) / MM, r: 0.48, ref: '__VIA__' });
}

const textBoxes = [];
function boxForText(cx, cy, text, fontMm, rotDeg) {
  const len = String(text || '').length;
  const wRaw = Math.max(fontMm * 0.85, len * fontMm * 0.72 + 0.28);
  const hRaw = fontMm * 1.15 + 0.24;
  const vert = Math.abs((rotDeg % 180) - 90) < 1;
  const bw = vert ? hRaw : wRaw;
  const bh = vert ? wRaw : hRaw;
  return { x1: cx - bw / 2, y1: cy - bh / 2, x2: cx + bw / 2, y2: cy + bh / 2 };
}

function rectIntersectsCircle(box, cx, cy, r) {
  const nearX = Math.max(box.x1, Math.min(cx, box.x2));
  const nearY = Math.max(box.y1, Math.min(cy, box.y2));
  const dx = nearX - cx, dy = nearY - cy;
  return dx * dx + dy * dy < r * r;
}

function rectsOverlap(a, b, pad = 0.08) {
  return !(a.x2 + pad <= b.x1 || a.x1 >= b.x2 + pad || a.y2 + pad <= b.y1 || a.y1 >= b.y2 + pad);
}

function isBoxFree(box, selfRef, allowSelfBody = false) {
  if (box.x1 < 0.8 || box.x2 > W - 0.8 || box.y1 < 0.8 || box.y2 > H - 0.8) return false;
  for (const tb of textBoxes) if (rectsOverlap(box, tb, 0.12)) return false;
  for (const p of padCircles) if (rectIntersectsCircle(box, p.x, p.y, p.r)) return false;
  for (const bb of bodyBoxes) {
    if (allowSelfBody && bb.ref === selfRef) continue;
    if (rectsOverlap(box, bb, 0.05)) return false;
  }
  return true;
}

// 2. Place custom pin-by-pin & board silkscreen labels on Layer 3 (alignMode = 5 CENTER, lineWidth >= 6 mil)
const labelsPlaced = [];
const labelsFailed = [];

for (const bl of (spec.board_labels || [])) {
  const fMm = bl.fontSizeMm || 1.2;
  const lwMm = Math.max(0.155, bl.lineWidthMm || 0.18);
  const rot = bl.rot || 0;
  const s = await eda.pcb_PrimitiveString.create(
    3, rx(bl.x), ry(bl.y), bl.text, null, rl(fMm), rl(lwMm), 5, rot, false, false, false, false
  ).catch(() => null);
  if (s) {
    textBoxes.push(boxForText(bl.x, bl.y, bl.text, fMm, rot));
    labelsPlaced.push(bl.text);
  } else {
    labelsFailed.push(bl.text);
  }
}

const dirVec = { up: [0, 1], down: [0, -1], left: [-1, 0], right: [1, 0] };
for (const pl of (spec.pin_labels || [])) {
  const pins = pinMap[pl.ref] || [];
  const pin = pins.find(p => String(p.num) === String(pl.pin));
  if (!pin) { labelsFailed.push(`${pl.ref}.${pl.pin}:${pl.text}`); continue; }
  const fMm = pl.fontSizeMm || 0.85;
  const lwMm = Math.max(0.155, pl.lineWidthMm || 0.155);
  const rot = pl.rot || 0;
  const [dx, dy] = dirVec[pl.dir || 'up'] || [0, 1];
  const baseOff = pl.offset_mm || 2.1;
  let placed = false;
  for (const mult of [1.0, 1.25, 1.55, 1.9]) {
    const cx = pin.x + dx * baseOff * mult;
    const cy = pin.y + dy * baseOff * mult;
    const box = boxForText(cx, cy, pl.text, fMm, rot);
    if (isBoxFree(box, pl.ref, true)) {
      const s = await eda.pcb_PrimitiveString.create(
        3, rx(cx), ry(cy), pl.text, null, rl(fMm), rl(lwMm), 5, rot, false, false, false, false
      ).catch(() => null);
      if (s) {
        textBoxes.push(box);
        labelsPlaced.push(`${pl.ref}.${pl.pin}:${pl.text}`);
        placed = true;
        break;
      }
    }
  }
  if (!placed) labelsFailed.push(`${pl.ref}.${pl.pin}:${pl.text}`);
}

// 3. Reposition ALL component Designator attributes (PCB_PrimitiveAttribute) cleanly!
const allAttrs = (await eda.pcb_PrimitiveAttribute.getAll().catch(() => [])) || [];
let designatorsMoved = 0;
let designatorsFallback = 0;
let clutterHidden = 0;

for (const attr of allAttrs) {
  if (!attr || !attr.getState_Key) continue;
  const key = String(attr.getState_Key());
  const pid = attr.getState_PrimitiveId();
  if (key !== 'Designator') {
    if (spec.hideNonDesignatorAttributes !== false && attr.getState_KeyVisible && (attr.getState_KeyVisible() || attr.getState_ValueVisible())) {
      await eda.pcb_PrimitiveAttribute.modify(pid, { keyVisible: false, valueVisible: false }).catch(() => {});
      clutterHidden++;
    }
    continue;
  }
  const ref = String(attr.getState_Value ? attr.getState_Value() : '');
  const body = bodyByRef[ref] || (compPosByRef[ref] ? { cx: compPosByRef[ref].x, cy: compPosByRef[ref].y, w: 2.2, h: 1.5, ref } : null);
  if (!body) continue;

  const isLarge = Math.max(body.w, body.h) >= 8.0;
  const fMm = isLarge ? 1.0 : 0.80;
  const lwMm = 0.155; // >= 6 mil JLCPCB silkscreen standard!
  const hw = body.w / 2, hh = body.h / 2;

  const candidates = [];
  for (const extra of [0.85, 1.35, 1.95, 2.75, 3.8, 5.2]) {
    candidates.push([body.cx, body.cy + hh + extra, 0]);
    candidates.push([body.cx, body.cy - hh - extra, 0]);
    candidates.push([body.cx + hw + extra + 0.5, body.cy, 0]);
    candidates.push([body.cx - hw - extra - 0.5, body.cy, 0]);
    candidates.push([body.cx + hw + extra, body.cy + hh + extra * 0.6, 0]);
    candidates.push([body.cx - hw - extra, body.cy + hh + extra * 0.6, 0]);
    candidates.push([body.cx + hw + extra, body.cy - hh - extra * 0.6, 0]);
    candidates.push([body.cx - hw - extra, body.cy - hh - extra * 0.6, 0]);
    candidates.push([body.cx + hw + extra, body.cy, 90]);
    candidates.push([body.cx - hw - extra, body.cy, 90]);
  }
  if (isLarge) candidates.unshift([body.cx, body.cy, 0]);

  let chosen = null;
  for (const [cx, cy, rot] of candidates) {
    const box = boxForText(cx, cy, ref, fMm, rot);
    if (isBoxFree(box, ref, isLarge)) {
      chosen = { cx, cy, rot, box };
      break;
    }
  }
  if (!chosen) {
    // Secondary pass allowing self-body overlap while strictly avoiding ALL pads, holes, vias & other texts
    for (const [cx, cy, rot] of candidates) {
      const box = boxForText(cx, cy, ref, fMm, rot);
      if (isBoxFree(box, ref, true)) {
        chosen = { cx, cy, rot, box };
        break;
      }
    }
  }
  if (chosen) {
    await eda.pcb_PrimitiveAttribute.modify(pid, {
      x: rx(chosen.cx), y: ry(chosen.cy),
      fontSize: rl(fMm), lineWidth: rl(lwMm),
      rotation: chosen.rot, alignMode: 5,
      keyVisible: false, valueVisible: true,
    }).catch(() => {});
    textBoxes.push(chosen.box);
    designatorsMoved++;
  } else {
    designatorsFallback++;
  }
}

await eda.pcb_Document.save();
const drc = await eda.pcb_Drc.check(true, false, true).catch(() => []);
const drcCategories = (Array.isArray(drc) ? drc : []).filter(Boolean).map(c => c.name);

return {
  ok: designatorsFallback === 0 && labelsFailed.length === 0,
  labelsPlaced: labelsPlaced.length,
  labelsFailed,
  designatorsMoved,
  designatorsFallback,
  clutterHidden,
  totalSilkscreenBoxesTracked: textBoxes.length,
  drcCategories,
};
