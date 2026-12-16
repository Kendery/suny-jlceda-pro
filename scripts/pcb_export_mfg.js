/**
 * SunY JLCEDA Pro — Single-Artifact PCB Manufacturing Exporter
 *
 * Designed to be invoked ONCE per artifact (avoids 8MB RESULT_TOO_LARGE & timeouts!).
 * Input (__CLI__.args):
 *   { "mode": "signoff" | "gerber" | "bom" | "cpl" | "ibom" | "pdf", "prefix": "MyBoard" }
 */
const args = (typeof __CLI__ !== 'undefined' && __CLI__.args) ? __CLI__.args : {};
const mode = args.mode || 'signoff';
const prefix = args.prefix || 'Board';

async function fileToB64(f) {
  if (!f) return null;
  const buf = await f.arrayBuffer();
  const bytes = new Uint8Array(buf);
  let bin = '';
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    bin += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
  }
  return { name: f.name || '', size: bytes.length, type: f.type || '', b64: btoa(bin) };
}

if (mode === 'signoff') {
  if (args.rebuildPours !== false) {
    await eda.pcb_PrimitivePour.rebuildAllCopperRegions().catch(() => {});
    await new Promise(r => setTimeout(r, 1000));
  }
  await eda.pcb_Document.startCalculatingRatline().catch(() => {});
  await new Promise(r => setTimeout(r, 1200));
  await eda.pcb_Document.save();

  const drc = await eda.pcb_Drc.check(true, false, true).catch(() => []);
  const drcSummary = (Array.isArray(drc) ? drc : []).filter(Boolean).map(c => ({
    cat: c.name,
    subs: (c.list || []).map(s => ({ rule: s.name, count: (s.list || []).length }))
  }));
  const ratlines = await eda.pcb_Document.getRatlines().catch(() => null);
  const comps = (await eda.pcb_PrimitiveComponent.getAll().catch(() => [])) || [];
  const tracks = (await eda.pcb_PrimitiveLine.getAll().catch(() => [])) || [];
  const vias = (await eda.pcb_PrimitiveVia.getAll().catch(() => [])) || [];
  const pours = (await eda.pcb_PrimitivePour.getAll().catch(() => [])) || [];
  const strings = (await eda.pcb_PrimitiveString.getAll().catch(() => [])) || [];

  const tracksByLayer = {};
  for (const t of tracks) {
    const l = t && t.getState_Layer ? t.getState_Layer() : 'unknown';
    tracksByLayer[l] = (tracksByLayer[l] || 0) + 1;
  }
  const compsByLayer = { top: 0, bottom: 0 };
  for (const c of comps) {
    if (c && c.getState_Layer && c.getState_Layer() === 2) compsByLayer.bottom++;
    else compsByLayer.top++;
  }

  return {
    drcErrorCategories: drcSummary.length,
    drcSummary,
    ratlinesTotal: ratlines && typeof ratlines.total === 'number' ? ratlines.total : -1,
    components: { total: comps.length, ...compsByLayer },
    tracks: { total: tracks.length, byLayer: tracksByLayer },
    vias: vias.length,
    pours: pours.length,
    customSilkStrings: strings.length,
  };
}

if (mode === 'gerber') {
  const f = await eda.pcb_ManufactureData.getGerberFile(
    `${prefix}_Gerber`,
    Boolean(args.colorSilkscreen),
    args.unit || 'mm',
    args.digitalFormat || { integerNumber: 4, decimalNumber: 5 }
  );
  return await fileToB64(f);
}

if (mode === 'bom') {
  const fx = await eda.pcb_ManufactureData.getBomFile(`${prefix}_BOM`, 'xlsx');
  const fc = await eda.pcb_ManufactureData.getBomFile(`${prefix}_BOM`, 'csv');
  return { xlsx: await fileToB64(fx), csv: await fileToB64(fc) };
}

if (mode === 'cpl') {
  const unit = args.unit || 'mm';
  const fx = await eda.pcb_ManufactureData.getPickAndPlaceFile(`${prefix}_CPL`, 'xlsx', unit);
  const fc = await eda.pcb_ManufactureData.getPickAndPlaceFile(`${prefix}_CPL`, 'csv', unit);
  return { xlsx: await fileToB64(fx), csv: await fileToB64(fc) };
}

if (mode === 'ibom') {
  const f = await eda.pcb_ManufactureData.getInteractiveBomFile(`${prefix}_iBOM`);
  return await fileToB64(f);
}

if (mode === 'pdf') {
  const f = await eda.pcb_ManufactureData.getPdfFile(`${prefix}_PCB`);
  return await fileToB64(f);
}

throw new Error('UNKNOWN_EXPORT_MODE: ' + mode);
