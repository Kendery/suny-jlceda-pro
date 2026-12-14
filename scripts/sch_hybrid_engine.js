/**
 * SunY JLCEDA Pro — Universal Hybrid Schematic Engine (v4.1.x Cloud-Safe)
 *
 * Solves JLCEDA Pro v4.1.x ONLINE cloud-project traps automatically:
 *   1. Places components, NetFlags, and NoConnects via fast SCH_Source* APIs
 *   2. Resolves exact post-rotation pin coordinates & polarities via getGeometry()
 *   3. Draws wires, T-junction split rails (railH/railV), boxes, and notes on the
 *      open canvas via SCH_Primitive* APIs + eda.sch_Document.save() so WIRE groups
 *      auto-merge, junction dots render cleanly, and 100% persist to cloud!
 *
 * Invoke via EasyEDA CLI:
 *   LCEDA-Pro invoke --session <id> --code-file scripts/sch_hybrid_engine.js --args '<JSON>'
 */

const spec = __CLI__.args || {};
const SYS_LIB = '0819f05c4eef4c71ace90d822a990e87';

let projectId = spec.projectId;
if (!projectId) {
  const cur = await eda.dmt_Project.getCurrentProjectInfo();
  if (!cur || !cur.uuid) throw new Error('NO_OPEN_PROJECT: pass projectId or open a project first');
  projectId = cur.uuid;
}

const schList = await eda.dmt_Schematic.getAllSchematicsInfo();
if (!schList || !schList.length) throw new Error('NO_SCHEMATIC_FOUND');
const sch = spec.schematicName
  ? schList.find(s => s.name === spec.schematicName) || schList[0]
  : schList[0];
const schematicName = sch.name;

let pageObj = null;
if (spec.pageName) {
  pageObj = sch.page.find(p => p.name === spec.pageName);
  if (!pageObj && spec.createPageIfMissing) {
    const newUuid = await eda.dmt_Schematic.createSchematicPage(sch.uuid);
    await new Promise(r => setTimeout(r, 700));
    await eda.dmt_Schematic.modifySchematicPageName(newUuid, spec.pageName);
    await new Promise(r => setTimeout(r, 700));
    const refreshed = (await eda.dmt_Schematic.getAllSchematicsInfo()).find(s => s.uuid === sch.uuid);
    pageObj = refreshed.page.find(p => p.uuid === newUuid || p.name === spec.pageName);
  }
} else {
  pageObj = sch.page[spec.pageIndex || 0];
}
if (!pageObj) throw new Error('PAGE_NOT_FOUND: ' + (spec.pageName || spec.pageIndex));

const pageName = pageObj.name;
const ID = { projectId, schematicName, pageName };

// Open target page first so optional clear/titleBlock/canvas operations are ready
const tabId = await eda.dmt_EditorControl.openDocument(pageObj.uuid);
if (tabId) await eda.dmt_EditorControl.waitForDocumentReady(tabId, 60000);
await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 60000 }).catch(() => null);

// Optional title block update (per-page!)
if (spec.titleBlock && typeof spec.titleBlock === 'object') {
  const tb = {};
  for (const [k, v] of Object.entries(spec.titleBlock)) {
    tb[k] = typeof v === 'object' && v !== null
      ? v
      : { showTitle: false, showValue: true, value: String(v) };
  }
  await eda.dmt_Schematic.modifySchematicPageTitleBlock(false, tb).catch(() => null);
}

// Optional idempotent clear of canvas primitives
if (spec.clearCanvas || spec.clearAll) {
  const oldW = await eda.sch_PrimitiveWire.getAllPrimitiveId();
  if (oldW.length) await eda.sch_PrimitiveWire.delete(oldW);
  const oldR = await eda.sch_PrimitiveRectangle.getAllPrimitiveId();
  if (oldR.length) await eda.sch_PrimitiveRectangle.delete(oldR);
  const oldT = await eda.sch_PrimitiveText.getAllPrimitiveId();
  if (oldT.length) await eda.sch_PrimitiveText.delete(oldT);
}
if (spec.clearAll) {
  const oldC = await eda.sch_PrimitiveComponent.getAllPrimitiveId();
  if (oldC.length) await eda.sch_PrimitiveComponent.delete(oldC);
  await eda.sch_Document.save().catch(() => null);
  await new Promise(r => setTimeout(r, 800));
}

// Resolve LCSC IDs or library device names with cache
const devCache = {};
async function resolveDevice(lcscOrName) {
  if (devCache[lcscOrName]) return devCache[lcscOrName];
  if (/^C\d+$/.test(lcscOrName)) {
    const res = await eda.lib_Device.getByLcscIds(lcscOrName);
    const d = Array.isArray(res) ? res[0] : res;
    if (!d || !d.name) throw new Error('DEVICE_NOT_FOUND: ' + lcscOrName);
    devCache[lcscOrName] = { name: d.name, libraryUuid: d.libraryUuid || SYS_LIB };
    return devCache[lcscOrName];
  }
  devCache[lcscOrName] = { name: lcscOrName, libraryUuid: SYS_LIB };
  return devCache[lcscOrName];
}

// Build map of already-existing components (for wire-only or incremental runs)
const existingComps = {};
for (const c of await eda.sch_PrimitiveComponent.getAll()) {
  const des = c.getState_Designator ? c.getState_Designator() : '';
  if (des) existingComps[des] = c.getState_PrimitiveId();
}

const compMap = {};

async function inspectComp(des, pid) {
  const g = await eda.sch_SourcePin.getGeometry({ ...ID, primitiveId: pid });
  if (!g.ok) throw new Error(`GET_GEOM ${des}: ${g.error.code} ${g.error.message}`);
  const pins = {};
  for (const p of g.value) pins[String(p.pinNumber)] = p;
  return { id: pid, designator: des, pins, pinList: g.value };
}

// Phase 1: Place components, NetFlags, and NoConnects via Source API
for (const c of (spec.components || [])) {
  let pid = existingComps[c.des];
  if (!pid || spec.clearAll) {
    const dev = await resolveDevice(c.lcsc || c.name);
    const addR = await eda.sch_SourcePrimitiveComponent.add({
      ...ID,
      libraryUuid: dev.libraryUuid,
      name: dev.name,
      designator: c.des,
      x: c.x,
      y: c.y,
      rotation: c.rot || 0,
      mirror: Boolean(c.mirror)
    });
    if (!addR.ok) throw new Error(`ADD_COMP ${c.des} (${c.lcsc || c.name}): ${addR.error.code} ${addR.error.message}`);
    pid = addR.value.primitiveId;
  }
  let info = await inspectComp(c.des, pid);

  // Optional auto-flip for vertical LEDs whose anode ended up below cathode (e.g. KT-0603R vs LTST)
  if (c.autoFlipLed && info.pinList.length === 2) {
    const ano = info.pinList.find(p => /^(A|\+|2)$/i.test(p.pinName || p.pinNumber));
    const cat = info.pinList.find(p => p !== ano);
    if (ano && cat && ano.y < cat.y) {
      await eda.sch_SourcePrimitiveComponent.remove({ ...ID, primitiveId: pid, withWires: false });
      const dev = await resolveDevice(c.lcsc || c.name);
      const flippedRot = ((c.rot || 0) + 180) % 360;
      const r2 = await eda.sch_SourcePrimitiveComponent.add({
        ...ID, libraryUuid: dev.libraryUuid, name: dev.name,
        designator: c.des, x: c.x, y: c.y, rotation: flippedRot, mirror: Boolean(c.mirror)
      });
      if (!r2.ok) throw new Error(`RE_ADD_LED ${c.des}: ${r2.error.code} ${r2.error.message}`);
      info = await inspectComp(c.des, r2.value.primitiveId);
    }
  }

  for (const ncPin of (c.nc || [])) {
    const p = info.pins[String(ncPin)];
    if (!p) throw new Error(`NC_PIN_MISSING ${c.des}.${ncPin}`);
    await eda.sch_SourcePin.setNoConnect({ ...ID, primitiveId: info.id, pinId: p.pinId, noConnect: true });
  }
  compMap[c.des] = info;
}

// Hydrate any pre-existing components referenced in wires even if not listed in spec.components
for (const [des, pid] of Object.entries(existingComps)) {
  if (!compMap[des]) {
    compMap[des] = await inspectComp(des, pid).catch(() => null);
  }
}

for (const nf of (spec.netFlags || [])) {
  const r = await eda.sch_SourcePrimitiveComponent.addNetFlag({
    ...ID,
    type: nf.type,
    net: nf.net,
    x: nf.x,
    y: nf.y,
    rotation: nf.rot || 0
  });
  if (!r.ok) throw new Error(`NETFLAG ${nf.type} ${nf.net}: ${r.error.code} ${r.error.message}`);
}

await eda.sch_SourceDocument.waitForPersistReady({ projectId }).catch(() => null);
await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 60000 }).catch(() => null);

// Symbolic pin coordinate resolver: "U1.1", "R1.top", "R1.bot", "R1.left", "R1.right", "D1.K", "D1.A"
function resolvePinObj(ref) {
  const [des, key] = String(ref).split('.');
  const comp = compMap[des];
  if (!comp) throw new Error(`UNKNOWN_COMP_REF: ${ref}`);
  if (comp.pins[key]) return comp.pins[key];
  const [a, b] = comp.pinList;
  if (key === 'top') return a.y >= b.y ? a : b;
  if (key === 'bot' || key === 'bottom') return a.y <= b.y ? a : b;
  if (key === 'left') return a.x <= b.x ? a : b;
  if (key === 'right') return a.x >= b.x ? a : b;
  if (key === 'K' || key === 'C' || key === '-') {
    return comp.pinList.find(p => /^(K|C|-|1)$/i.test(p.pinName || p.pinNumber)) || a;
  }
  if (key === 'A' || key === '+') {
    return comp.pinList.find(p => /^(A|\+|2)$/i.test(p.pinName || p.pinNumber)) || b;
  }
  const byName = comp.pinList.find(p => String(p.pinName).toUpperCase() === key.toUpperCase());
  if (byName) return byName;
  throw new Error(`UNKNOWN_PIN_REF: ${ref}`);
}

function resolvePoint(pt) {
  if (Array.isArray(pt)) return [pt[0], pt[1]];
  if (typeof pt === 'string') {
    const p = resolvePinObj(pt);
    return [p.x, p.y];
  }
  if (pt && typeof pt === 'object' && pt.pin) {
    const p = resolvePinObj(pt.pin);
    return [p.x + (pt.dx || 0), p.y + (pt.dy || 0)];
  }
  if (pt && typeof pt === 'object' && pt.x !== undefined && pt.y !== undefined) {
    return [resolveCoord(pt.x, 'x'), resolveCoord(pt.y, 'y')];
  }
  throw new Error('INVALID_POINT: ' + JSON.stringify(pt));
}

function resolveCoord(val, axis) {
  if (typeof val === 'number') return val;
  const [x, y] = resolvePoint(val);
  return axis === 'x' ? x : y;
}

// Phase 2: Draw wires, boxes, and notes on Canvas API (auto-merge + junction dots + cloud save!)
const wireErrors = [];
const netFallbacks = [];
let wireCalls = 0;

async function drawWire(rawPts, net) {
  const resolved = rawPts.map(resolvePoint);
  const clean = [];
  for (const pt of resolved) {
    if (!clean.length || clean[clean.length - 1][0] !== pt[0] || clean[clean.length - 1][1] !== pt[1]) {
      clean.push(pt);
    }
  }
  if (clean.length < 2) return;
  const flat = clean.flat();
  wireCalls++;
  let w = null;
  if (net) {
    w = await eda.sch_PrimitiveWire.create(flat, net).catch(() => null);
    if (!w) {
      w = await eda.sch_PrimitiveWire.create(flat).catch(() => null);
      if (w) netFallbacks.push({ pts: clean, wanted: net, got: w.getState_Net() });
    }
  } else {
    w = await eda.sch_PrimitiveWire.create(flat).catch(() => null);
  }
  if (!w) wireErrors.push({ pts: clean, net });
}

for (const bx of (spec.boxes || [])) {
  await eda.sch_PrimitiveRectangle.create(
    bx.x, bx.y + bx.h, bx.w, bx.h, 0, 0,
    bx.color || '#4A6FA5', 'none', 1, 1
  );
  if (bx.title) {
    await eda.sch_PrimitiveText.create(
      bx.x + 20, bx.y + bx.h - 30, bx.title, 0, '#1B365D', null, 18, true
    );
  }
}

for (const nt of (spec.notes || [])) {
  const isBanner = Boolean(nt.banner) || String(nt.text).startsWith('SHEET ');
  await eda.sch_PrimitiveText.create(
    nt.x, nt.y, nt.text, 0,
    isBanner ? '#0F172A' : '#334155',
    null,
    isBanner ? 22 : 12,
    isBanner
  );
}

for (const w of (spec.wires || [])) {
  await drawWire(w.pts, w.net);
}

for (const rh of (spec.railsH || [])) {
  const y = resolveCoord(rh.y, 'y');
  const xs = [...new Set(rh.xs.map(v => resolveCoord(v, 'x')))].sort((a, b) => a - b);
  for (let i = 0; i < xs.length - 1; i++) {
    await drawWire([[xs[i], y], [xs[i + 1], y]], i === 0 ? rh.net : undefined);
  }
}

for (const rv of (spec.railsV || [])) {
  const x = resolveCoord(rv.x, 'x');
  const ys = [...new Set(rv.ys.map(v => resolveCoord(v, 'y')))].sort((a, b) => a - b);
  for (let i = 0; i < ys.length - 1; i++) {
    await drawWire([[x, ys[i]], [x, ys[i + 1]]], i === 0 ? rv.net : undefined);
  }
}

for (const st of (spec.stubs || [])) {
  const p = resolvePinObj(st.pin);
  const len = st.len || 45;
  const ex = p.side === 'left' ? p.x - len : (p.side === 'right' ? p.x + len : p.x);
  const ey = p.side === 'top' ? p.y + len : (p.side === 'bottom' ? p.y - len : p.y);
  await drawWire([[p.x, p.y], [ex, ey]], st.net);
}

await eda.sch_Document.save();
await new Promise(r => setTimeout(r, 1500));

return {
  ok: wireErrors.length === 0,
  projectId,
  schematicName,
  pageName,
  componentsCount: Object.keys(compMap).length,
  wireCalls,
  boxesCount: (spec.boxes || []).length,
  notesCount: (spec.notes || []).length,
  wireErrors,
  netFallbacks
};
