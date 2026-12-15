/**
 * SunY JLCEDA Pro — Pre-Layout JSON to Native JLCEDA Pro PCB Writer
 *
 * Consumes the EXACT same collision-free `layout.json` validated by
 * `scripts/pcb_prelayout_viewer.py` and writes it into JLCEDA Pro PCB via stable
 * `PCB_Primitive*` canvas APIs (avoiding alpha PCB_Source*):
 *   - Optional `importChanges(undefined, true)` to pull schematic netlist/footprints
 *   - Board Outline polyline on Layer 11 (EPCB_LayerId.BOARD_OUTLINE)
 *   - Mounting Holes on Layer 12 (MULTI) + circular keepout regions
 *   - Multi-layer Isolation / Keepout Regions on Layer 12 (NO_COMPONENTS/WIRES/FILLS/POURS/INNER)
 *   - Optional SMT Fiducial Mark Points (padType = 2 = MARK_POINT, 1.0mm pad)
 *   - Component Pre-Placement (x, y, rotation, top/bottom layer) by designator
 *   - Native `eda.pcb_Document.save()` + `eda.pcb_Drc.check(true, false, true)`
 *
 * Units: Input JSON uses mm (bottom-left origin (0,0)); EasyEDA PCB canvas uses
 * mil (1 mm = 39.37007874 mil, Y-up). Offset defaults to (originX, originY) in mil.
 */

const spec = __CLI__.args || {};
const MM_TO_MIL = 1.0 / 0.0254;
const round2 = v => Math.round(v * 100) / 100;

const originX = spec.originX_mil !== undefined ? spec.originX_mil : 4000;
const originY = spec.originY_mil !== undefined ? spec.originY_mil : 4000;
const mmX = x => round2(originX + x * MM_TO_MIL);
const mmY = y => round2(originY + y * MM_TO_MIL);
const mmLen = v => round2(v * MM_TO_MIL);

let pcbs = [];
for (let i = 0; i < 12; i++) {
  pcbs = await eda.dmt_Pcb.getAllPcbsInfo().catch(() => []);
  if (Array.isArray(pcbs) && pcbs.length) break;
  await new Promise(r => setTimeout(r, 800));
}
if (!pcbs || !pcbs.length) throw new Error('NO_PCB_FOUND_IN_PROJECT');
const pcb = spec.pcbName ? pcbs.find(p => p.name === spec.pcbName) || pcbs[0] : pcbs[0];

const tabId = await eda.dmt_EditorControl.openDocument(pcb.uuid);
if (!tabId || !(await eda.dmt_EditorControl.waitForDocumentReady(tabId, 60000))) {
  throw new Error('PCB_DOCUMENT_NOT_READY');
}
await eda.dmt_EditorControl.activateDocument(tabId);

if (spec.copper_layers && spec.copper_layers >= 4 && eda.pcb_Layer && eda.pcb_Layer.setTheNumberOfCopperLayers) {
  await eda.pcb_Layer.setTheNumberOfCopperLayers(spec.copper_layers).catch(() => {});
}

let importedChanges = false;
if (spec.importChanges) {
  importedChanges = Boolean(await eda.pcb_Document.importChanges(undefined, true));
  await new Promise(r => setTimeout(r, 1500));
}

// Optional clear of existing BoardOutline polylines and Regions before re-applying
if (spec.clearOutline) {
  const polys = await eda.pcb_PrimitivePolyline.getAll();
  const outlineIds = polys
    .filter(p => p.getState_Layer && p.getState_Layer() === 11)
    .map(p => p.getState_PrimitiveId());
  if (outlineIds.length) await eda.pcb_PrimitivePolyline.delete(outlineIds);
}
if (spec.clearRegions) {
  const regs = await eda.pcb_PrimitiveRegion.getAllPrimitiveId();
  if (regs.length) await eda.pcb_PrimitiveRegion.delete(regs);
}

// Idempotency: delete previously placed standalone mounting holes / fiducials matching our target names
const targetPadNames = new Set([
  ...(spec.mounting_holes || []).map((h, i) => h.name || `H${i + 1}`),
  ...(spec.fiducials || []).map((f, i) => f.name || `FID${i + 1}`)
]);
if (targetPadNames.size) {
  const existingPads = await eda.pcb_PrimitivePad.getAll().catch(() => []);
  const dupPadIds = (Array.isArray(existingPads) ? existingPads : [])
    .filter(p => p && p.getState_PadNumber && targetPadNames.has(p.getState_PadNumber()))
    .map(p => p.getState_PrimitiveId());
  if (dupPadIds.length) await eda.pcb_PrimitivePad.delete(dupPadIds).catch(() => {});
}

const report = {
  pcbName: pcb.name,
  importedChanges,
  boardOutlineId: null,
  holesCreated: [],
  fiducialsCreated: [],
  keepoutsCreated: [],
  componentsMoved: [],
  componentsMissing: [],
  drcPassed: null,
  drcViolationCategories: 0
};

// 1. Create Board Outline on Layer 11 (EPCB_LayerId.BOARD_OUTLINE = 11)
// Note: ['R', topLeftX, topLeftY, width, height, rot, cornerRadius] in Y-up PCB coords!
const W = spec.width_mm;
const H = spec.height_mm;
if (W && H) {
  const cornerMil = mmLen(spec.corner_radius_mm || 0);
  const poly = eda.pcb_MathPolygon.createPolygon(['R', mmX(0), mmY(H), mmLen(W), mmLen(H), 0, cornerMil]);
  const outline = await eda.pcb_PrimitivePolyline.create('', 11, poly, 10, false);
  if (!outline) throw new Error('CREATE_BOARD_OUTLINE_FAILED');
  report.boardOutlineId = outline.getState_PrimitiveId();
}

// 2. Create Mounting Holes on Layer 12 (MULTI) + circular keepout regions
for (let i = 0; i < (spec.mounting_holes || []).length; i++) {
  const h = spec.mounting_holes[i];
  const drillMil = mmLen(h.drill || 3.2);
  const padOdMil = mmLen(h.pad_od || ((h.drill || 3.2) + (h.plated ? 2.0 : 0.4)));
  const plated = Boolean(h.plated);
  const pad = await eda.pcb_PrimitivePad.create(
    12,
    h.name || `H${i + 1}`,
    mmX(h.x),
    mmY(h.y),
    0,
    ['ELLIPSE', padOdMil, padOdMil],
    h.net || '',
    ['ROUND', drillMil],
    0, 0, 0,
    plated,
    0 // EPCB_PrimitivePadType.NORMAL
  );
  let keepoutId = null;
  if (h.keepout) {
    const krMil = mmLen(h.keepout / 2.0);
    const kPoly = eda.pcb_MathPolygon.createPolygon(['CIRCLE', mmX(h.x), mmY(h.y), krMil]);
    const kReg = await eda.pcb_PrimitiveRegion.create(
      12, kPoly, [2, 5, 7], `${h.name || 'H'}_KEEPOUT`, 10, false
    ).catch(() => null);
    keepoutId = kReg ? kReg.getState_PrimitiveId() : null;
  }
  report.holesCreated.push({
    name: h.name || `H${i + 1}`,
    padId: pad ? pad.getState_PrimitiveId() : null,
    keepoutId
  });
}

// 3. Create SMT Fiducial Mark Points (default 1.0mm pad, EPCB_PrimitivePadType.MARK_POINT = 2)
for (let i = 0; i < (spec.fiducials || []).length; i++) {
  const f = spec.fiducials[i];
  const layer = f.layer === 'bottom' ? 2 : 1;
  const padMil = mmLen(f.pad_mm || 1.0);
  const fid = await eda.pcb_PrimitivePad.create(
    layer,
    f.name || `FID${i + 1}`,
    mmX(f.x),
    mmY(f.y),
    0,
    ['ELLIPSE', padMil, padMil],
    '',
    null,
    0, 0, 0,
    false,
    2 // EPCB_PrimitivePadType.MARK_POINT
  );
  report.fiducialsCreated.push({
    name: f.name || `FID${i + 1}`,
    padId: fid ? fid.getState_PrimitiveId() : null
  });
}

// 4. Create Multi-Layer Keepout / Isolation Moat Regions (Layer 12, all 5 prohibit rules)
for (const k of (spec.keepouts || [])) {
  const kPoly = eda.pcb_MathPolygon.createPolygon([
    'R', mmX(k.x), mmY(k.y + k.h), mmLen(k.w), mmLen(k.h), 0, 0
  ]);
  const layer = k.layer === 'top' ? 1 : (k.layer === 'bottom' ? 2 : 12);
  const rules = k.rules || [2, 5, 6, 7, 8]; // NO_COMPONENTS, NO_WIRES, NO_FILLS, NO_POURS, NO_INNER_ELECTRICAL_LAYERS
  const reg = await eda.pcb_PrimitiveRegion.create(layer, kPoly, rules, k.name || 'KEEPOUT', 10, false);
  report.keepoutsCreated.push({
    name: k.name || 'KEEPOUT',
    regionId: reg ? reg.getState_PrimitiveId() : null
  });
}

// 5. Move existing PCB components by designator to pre-layout coordinates
if ((spec.components || []).length) {
  const allIds = await eda.pcb_PrimitiveComponent.getAllPrimitiveId();
  const allComps = allIds.length ? await eda.pcb_PrimitiveComponent.get(allIds) : [];
  const byDes = {};
  for (const c of (Array.isArray(allComps) ? allComps : [allComps])) {
    if (!c) continue;
    const des = c.getState_Designator ? c.getState_Designator() : '';
    if (des) byDes[des] = c.getState_PrimitiveId();
  }

  for (const item of spec.components) {
    const cid = byDes[item.ref];
    if (!cid) {
      report.componentsMissing.push(item.ref);
      continue;
    }
    const targetLayer = item.layer === 'bottom' ? 2 : 1;
    await eda.pcb_PrimitiveComponent.modify(cid, {
      layer: targetLayer,
      x: mmX(item.x),
      y: mmY(item.y),
      rotation: item.rot || 0
    });
    const updated = await eda.pcb_PrimitiveComponent.get(cid);
    report.componentsMoved.push({
      ref: item.ref,
      x_mil: updated ? updated.getState_X() : null,
      y_mil: updated ? updated.getState_Y() : null,
      rot: updated ? updated.getState_Rotation() : null,
      layer: updated ? updated.getState_Layer() : null
    });
  }
}

await eda.pcb_Document.save();
await new Promise(r => setTimeout(r, 1000));

if (spec.runDrc !== false) {
  const details = await eda.pcb_Drc.check(true, false, true).catch(() => []);
  report.drcViolationCategories = Array.isArray(details) ? details.length : -1;
  report.drcPassed = report.drcViolationCategories === 0;
  report.drcSummary = Array.isArray(details)
    ? details.slice(0, 10).map(d => (typeof d === 'string' ? d : (d?.name || d?.rule || d?.title || JSON.stringify(d).slice(0, 120))))
    : [];
}

return { ok: true, report };
