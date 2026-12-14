/**
 * Export ONE schematic page as a high-resolution Black-on-White PNG.
 * Run once per pageIndex to avoid EasyEDA CLI's 8MB RESULT_TOO_LARGE limit.
 */

const sch = (await eda.dmt_Schematic.getAllSchematicsInfo())[0];
const idx = (__CLI__.args && __CLI__.args.pageIndex !== undefined) ? __CLI__.args.pageIndex : 0;
const page = sch.page[idx];
if (!page) throw new Error('PAGE_INDEX_OUT_OF_RANGE: ' + idx);

async function blobToB64(blob) {
  if (!blob) return null;
  return await new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(',')[1] || '');
    reader.readAsDataURL(blob);
  });
}

const tabId = await eda.dmt_EditorControl.openDocument(page.uuid);
if (tabId) await eda.dmt_EditorControl.waitForDocumentReady(tabId, 60000).catch(() => false);
await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 60000 }).catch(() => null);

const pngFile = await eda.sch_ManufactureData.getExportDocumentFile(
  page.name,
  'PNG',
  { theme: 'Black on White', lineWidth: 'Always 1px' },
  'Current Schematic Page'
).catch(() => null);

return {
  pageIndex: idx,
  pageName: page.name,
  fileName: pngFile ? pngFile.name : null,
  size: pngFile ? pngFile.size : 0,
  b64: await blobToB64(pngFile)
};
