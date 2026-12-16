/**
 * SunY JLCEDA Pro — Declarative 4-Layer PCB Stackup, Rules, Moats, Pours & Stitching Vias
 *
 * Accepts a generic declarative JSON spec via __CLI__.args:
 * {
 *   "copperLayers": 4,
 *   "ruleSetName": "SunY_JLC04161H_7628_4L",
 *   "originMil": [4000, 4000],
 *   "defaultTrackMm": { "min": 0.1524, "default": 0.2032, "max": 15.0 },
 *   "viaMm": { "drillMin": 0.30, "drillDefault": 0.30, "odMin": 0.50, "odDefault": 0.60 },
 *   "trackPresets": [ { "name": "Track_PWR", "min": 0.20, "default": 1.5, "max": 10.0 } ],
 *   "diffPairPresets": [ { "name": "DP_USB_90", "wMin": 0.165, "wDef": 0.183, "wMax": 0.210, "sMin": 0.127, "sDef": 0.127, "lenTol": 12.0 } ],
 *   "netClasses": [ { "name": "PWR_MAIN", "trackRule": "Track_PWR", "color": {"r":220,"g":38,"b":38,"alpha":1}, "nets": ["+24V_IN"] } ],
 *   "diffPairs": [ { "name": "USB_90", "p": "USB_DP", "n": "USB_DN", "dpRule": "DP_USB_90" } ],
 *   "copperMoats": [ { "name": "MOAT_COPPER_ISO1", "x": 16.0, "y": 55.0, "w": 11.0, "h": 3.0 } ],
 *   "pours": [ { "name": "L2_GND", "net": "GND", "layer": 15, "x": 0.8, "y": 0.8, "w": 98.4, "h": 97.4, "prio": 1 } ],
 *   "stitchingVias": [ { "net": "GND", "x": 12.0, "y": 1.5 } ],
 *   "rebuildPours": true
 * }
 */
const spec = (typeof __CLI__ !== 'undefined' && __CLI__.args) ? __CLI__.args : {};
const MM = 1.0 / 0.0254;
const OX = Array.isArray(spec.originMil) ? spec.originMil[0] : 4000;
const OY = Array.isArray(spec.originMil) ? spec.originMil[1] : 4000;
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

const report = {
  copperLayersSet: null,
  ruleConfigUpdated: false,
  ruleConfigSaved: false,
  netClassesCreated: [],
  diffPairsCreated: [],
  netRulesUpdated: false,
  moatsCreated: [],
  poursCreated: [],
  viasPlaced: 0,
  rebuilt: false,
  drcSummary: [],
  errors: []
};

// 1. Optional copper layer count setup (e.g. 4-layer)
if (spec.copperLayers && eda.pcb_Layer && eda.pcb_Layer.setTheNumberOfCopperLayers) {
  try {
    await eda.pcb_Layer.setTheNumberOfCopperLayers(spec.copperLayers);
    report.copperLayersSet = spec.copperLayers;
  } catch (e) {
    report.errors.push('COPPER_LAYERS: ' + String(e));
  }
}

// 2. Custom DRC Rule Configuration (CRITICAL: pass curCfg.config, NOT curCfg wrapper!)
try {
  const curCfg = await eda.pcb_Drc.getCurrentRuleConfiguration();
  const cfg = curCfg && curCfg.config;
  if (cfg && cfg.Physics) {
    const trk = cfg.Physics.Track || {};
    if (spec.defaultTrackMm && trk.copperThickness1oz?.form?.data?.['1']) {
      trk.copperThickness1oz.form.data['1'] = {
        minValue: spec.defaultTrackMm.min ?? 0.1524,
        defaultValue: spec.defaultTrackMm.default ?? 0.2032,
        maxValue: spec.defaultTrackMm.max ?? 15.0
      };
    }
    for (const tp of (spec.trackPresets || [])) {
      trk[tp.name] = {
        editName: tp.name,
        unit: 'mm',
        isSetDefault: false,
        form: { status: 1, data: { '1': { minValue: tp.min, defaultValue: tp.default, maxValue: tp.max } } }
      };
    }
    cfg.Physics.Track = trk;

    const dp = cfg.Physics['Differential Pair'] || {};
    for (const d of (spec.diffPairPresets || [])) {
      dp[d.name] = {
        editName: d.name,
        unit: 'mm',
        isSetDefault: false,
        form: {
          strokeWidthTables: { status: 1, data: { '1': { minValue: d.wMin, defaultValue: d.wDef, maxValue: d.wMax } } },
          diffPairSpacingTables: { status: 1, data: { '1': { minValue: d.sMin, defaultValue: d.sDef, maxValue: null } } },
          toleranceUnit: 'mm',
          differentailPairLenTolerMax: d.lenTol ?? 5.0
        }
      };
    }
    if (typeof spec.defaultDiffPairLenTolMm === 'number' && dp.differentialPair?.form) {
      dp.differentialPair.form.differentailPairLenTolerMax = spec.defaultDiffPairLenTolMm;
    }
    cfg.Physics['Differential Pair'] = dp;

    if (spec.viaMm && cfg.Physics['Via Size']?.viaSize?.form) {
      const vf = cfg.Physics['Via Size'].viaSize.form;
      if (spec.viaMm.drillMin != null) vf.viaInnerdiameterMin = spec.viaMm.drillMin;
      if (spec.viaMm.drillDefault != null) vf.viaInnerdiameterDefault = spec.viaMm.drillDefault;
      if (spec.viaMm.odMin != null) vf.viaOuterdiameterMin = spec.viaMm.odMin;
      if (spec.viaMm.odDefault != null) vf.viaOuterdiameterDefault = spec.viaMm.odDefault;
    }

    report.ruleConfigUpdated = Boolean(await eda.pcb_Drc.overwriteCurrentRuleConfiguration(cfg));
    if (spec.ruleSetName) {
      report.ruleConfigSaved = Boolean(await eda.pcb_Drc.saveRuleConfiguration(cfg, spec.ruleSetName, true));
    }
  }
} catch (e) {
  report.errors.push('RULE_CFG: ' + String(e));
}

// 3. Net Classes & Differential Pairs + Net Rule Bindings
try {
  if (Array.isArray(spec.netClasses) && spec.netClasses.length) {
    const rawNC = await eda.pcb_Drc.getAllNetClasses().catch(() => []);
    const existing = new Set((Array.isArray(rawNC) ? rawNC : []).map(c => (c && c.name) || c));
    for (const nc of spec.netClasses) {
      if (existing.has(nc.name)) await eda.pcb_Drc.deleteNetClass(nc.name).catch(() => {});
      const ok = await eda.pcb_Drc.createNetClass(nc.name, nc.nets || [], nc.color || undefined).catch(() => false);
      report.netClassesCreated.push({ name: nc.name, count: (nc.nets || []).length, ok: Boolean(ok) });
    }
  }

  if (Array.isArray(spec.diffPairs) && spec.diffPairs.length) {
    const rawDP = await eda.pcb_Drc.getAllDifferentialPairs().catch(() => []);
    const existingDP = new Set((Array.isArray(rawDP) ? rawDP : []).map(d => (d && d.name) || d));
    for (const d of spec.diffPairs) {
      if (existingDP.has(d.name)) await eda.pcb_Drc.deleteDifferentialPair(d.name).catch(() => {});
      const ok = await eda.pcb_Drc.createDifferentialPair(d.name, d.p, d.n).catch(() => false);
      report.diffPairsCreated.push({ name: d.name, p: d.p, n: d.n, ok: Boolean(ok) });
    }
  }

  const classToTrack = {};
  const netToTrack = {};
  for (const nc of (spec.netClasses || [])) {
    if (!nc.trackRule) continue;
    classToTrack[nc.name] = nc.trackRule;
    for (const n of (nc.nets || [])) netToTrack[n] = nc.trackRule;
  }
  const dpToRule = {};
  for (const d of (spec.diffPairs || [])) {
    if (d.dpRule) dpToRule[d.name] = d.dpRule;
  }

  const netRules = await eda.pcb_Drc.getNetRules().catch(() => []);
  if (Array.isArray(netRules) && netRules.length) {
    const applyRule = entry => {
      if (!entry) return;
      if (entry.type === 'netClass' && classToTrack[entry.name]) entry.Track = classToTrack[entry.name];
      else if (entry.type === 'net' && netToTrack[entry.name]) entry.Track = netToTrack[entry.name];
      else if (entry.type === 'diffPair' && dpToRule[entry.name]) entry['Differential Pair'] = dpToRule[entry.name];
      if (Array.isArray(entry.sub)) entry.sub.forEach(applyRule);
    };
    netRules.forEach(applyRule);
    report.netRulesUpdated = Boolean(await eda.pcb_Drc.overwriteNetRules(netRules).catch(() => false));
  }
} catch (e) {
  report.errors.push('NET_RULES: ' + String(e));
}

// 4. Copper-Only Full-Barrier Isolation Moats (Layer 12, rules [5,6,7,8] — omit rule 2 so spanning ICs pass DRC!)
if (Array.isArray(spec.copperMoats) && spec.copperMoats.length) {
  try {
    const regs = await eda.pcb_PrimitiveRegion.getAll().catch(() => []);
    const oldMoats = (Array.isArray(regs) ? regs : [])
      .filter(r => r && r.getState_RegionName && String(r.getState_RegionName()).startsWith('MOAT_COPPER_'))
      .map(r => r.getState_PrimitiveId());
    if (oldMoats.length) await eda.pcb_PrimitiveRegion.delete(oldMoats).catch(() => {});

    for (const m of spec.copperMoats) {
      const poly = eda.pcb_MathPolygon.createPolygon(['R', rx(m.x), ry(m.y + m.h), rl(m.w), rl(m.h), 0, 0]);
      const reg = await eda.pcb_PrimitiveRegion.create(12, poly, [5, 6, 7, 8], m.name, 10, false).catch(() => null);
      report.moatsCreated.push({ name: m.name, id: reg ? reg.getState_PrimitiveId() : null });
    }
  } catch (e) {
    report.errors.push('MOATS: ' + String(e));
  }
}

// 5. Multi-Layer Copper Pours
if (Array.isArray(spec.pours) && spec.pours.length) {
  try {
    if (spec.replaceExistingPours !== false) {
      const oldPours = await eda.pcb_PrimitivePour.getAllPrimitiveId().catch(() => []);
      if (Array.isArray(oldPours) && oldPours.length) await eda.pcb_PrimitivePour.delete(oldPours).catch(() => {});
    }
    for (const p of spec.pours) {
      const poly = eda.pcb_MathPolygon.createPolygon(['R', rx(p.x), ry(p.y + p.h), rl(p.w), rl(p.h), 0, 0]);
      const obj = await eda.pcb_PrimitivePour.create(p.net, p.layer, poly, 'solid', false, p.name || p.net, p.prio ?? 0, 10, false).catch(() => null);
      report.poursCreated.push({ name: p.name || p.net, net: p.net, layer: p.layer, id: obj ? obj.getState_PrimitiveId() : null });
    }
  } catch (e) {
    report.errors.push('POURS: ' + String(e));
  }
}

// 6. Optional Stitching Vias (exact 5-arg create signature + ratline refresh!)
if (Array.isArray(spec.stitchingVias) && spec.stitchingVias.length) {
  const holeMil = rl((spec.viaMm && spec.viaMm.drillDefault) || 0.30);
  const odMil = rl((spec.viaMm && spec.viaMm.odDefault) || 0.60);
  for (const v of spec.stitchingVias) {
    const obj = await eda.pcb_PrimitiveVia.create(v.net, rx(v.x), ry(v.y), holeMil, odMil).catch(() => null);
    if (obj) report.viasPlaced++;
  }
}

// 7. Rebuild Copper Regions, Refresh Ratlines & Save
if (spec.rebuildPours !== false) {
  report.rebuilt = Boolean(await eda.pcb_PrimitivePour.rebuildAllCopperRegions().catch(() => false));
  await new Promise(r => setTimeout(r, 1200));
}
await eda.pcb_Document.startCalculatingRatline().catch(() => {});
await new Promise(r => setTimeout(r, 1200));
await eda.pcb_Document.save();

const drc = await eda.pcb_Drc.check(true, false, true).catch(() => []);
report.drcSummary = (Array.isArray(drc) ? drc : []).filter(Boolean).map(c => ({
  cat: c.name,
  subs: (c.list || []).map(s => ({ rule: s.name, count: (s.list || []).length }))
}));

return { ok: report.errors.length === 0, report };
