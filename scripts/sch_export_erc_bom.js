/**
 * Export Schematic Native ERC, Protel2 Netlist, and BOM (CSV + XLSX).
 * Kept separate from PNG export to stay well below EasyEDA CLI's 8MB response cap.
 */

const schList = await eda.dmt_Schematic.getAllSchematicsInfo();
if (!schList || !schList.length) throw new Error('NO_SCHEMATIC_FOUND');
const sch = schList[0];
const prefix = (__CLI__.args && __CLI__.args.prefix) ? String(__CLI__.args.prefix) : 'Schematic';

async function blobToB64(blob) {
  if (!blob) return null;
  return await new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(',')[1] || '');
    reader.readAsDataURL(blob);
  });
}

for (const page of sch.page) {
  const tabId = await eda.dmt_EditorControl.openDocument(page.uuid);
  if (tabId) await eda.dmt_EditorControl.waitForDocumentReady(tabId, 60000).catch(() => false);
  await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 60000 }).catch(() => null);
  await eda.sch_Document.save().catch(() => null);
}
await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 60000 }).catch(() => null);

const drcViolations = await eda.sch_Drc.check(true, false, true);
const netlistProtel2 = await eda.sch_Netlist.getNetlist('Protel2').catch(e => 'ERR:' + String(e));
const bomCsvFile = await eda.sch_ManufactureData.getBomFile(prefix + '_BOM', 'csv').catch(() => null);
const bomXlsxFile = await eda.sch_ManufactureData.getBomFile(prefix + '_BOM', 'xlsx').catch(() => null);

return {
  pages: sch.page.map(p => ({ name: p.name, uuid: p.uuid })),
  drcCount: Array.isArray(drcViolations) ? drcViolations.length : drcViolations,
  drcViolations,
  netlistProtel2,
  bomCsv: bomCsvFile ? { name: bomCsvFile.name, size: bomCsvFile.size, b64: await blobToB64(bomCsvFile) } : null,
  bomXlsx: bomXlsxFile ? { name: bomXlsxFile.name, size: bomXlsxFile.size, b64: await blobToB64(bomXlsxFile) } : null
};
