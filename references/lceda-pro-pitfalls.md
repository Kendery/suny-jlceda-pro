# 嘉立创 EDA 专业版 (v4.1.x) 原理图自动化实战避坑手册

以下条目均来自 `JLCEDA Pro v4.1.128`（macOS / `ONLINE` 云工程模式）真实绘制 4 页 221 颗器件项目的实测结论，每次使用 CLI 绘图必须严格遵守。

---

## 1. 导线合并与云端持久化陷阱（最核心！）

### 现象
- 官方 `easyeda-cli` 推荐统一使用 `SCH_SourcePrimitiveWire.add` 写导线。
- **实测问题 1（不合并导致 0 连通）**：`SCH_SourcePrimitiveWire.add` 每次调用都创建独立的 `WIRE` 组；即使两段线的端点坐标完全一致，也不会并入同一 `WIRE` 组，导致网表断链并爆出数百条 `SHOWFLOATING` / `SHOWDANDLING`。
- **实测问题 2（云工程会话重启后丢线）**：在 `ONLINE` 模式下，通过 `SCH_SourcePrimitiveWire.add` / `SCH_SourcePrimitiveRectangle.add` / `SCH_SourcePrimitiveText.add` 写入的图元，在无头会话关闭并重新打开工程后可能丢失，仅 `SCH_SourcePrimitiveComponent.add` 与 `addNetFlag` 稳定留存。

### 正确架构（混合写盘法）
1. **器件 / 电源地符号 / NC 标记**：继续用高速 `SCH_SourcePrimitiveComponent.add`、`addNetFlag`、`SCH_SourcePin.setNoConnect`，写完调用 `eda.sch_SourceDocument.waitForPersistReady({ projectId })`。
2. **导线 / 功能分区虚线框 / 标题与注释文本**：
   - 先用 `eda.dmt_EditorControl.openDocument(page.uuid)` 打开目标图页并 `waitForDocumentReady` + `waitForAllDocsConsistent`；
   - 用画布 API：
     - `eda.sch_PrimitiveWire.create(flatPts, net)`（传入 `[x1, y1, x2, y2, ...]`）：**自动合并接触的 WIRE 组、自动打断被命中的长线段并渲染 T 型结点圆点、自动继承 NetFlag 网络名**；
     - `eda.sch_PrimitiveRectangle.create(x, y + h, w, h, 0, 0, '#4A6FA5', 'none', 1, 1)`（注意：画布 API 第 2 个参数是 **左上角 `topLeftY = y + h`**，而 Source API 是左下角 `y`！）；
     - `eda.sch_PrimitiveText.create(x, y, text, 0, color, null, fontSize, bold)`；
   - 每页画完立即 `await eda.sch_Document.save()` 并等待 `1500ms`，100% 持久化到云端。
3. **防御性 `wire(pts, net)` 封装**：
   - 先去除连续重复点（避免零长度线段报错）；
   - 当传入 `net` 且落点已连接到带 `NetFlag`（如 `+24V_BUS` / `GND`）的导线时，`create(flat, net)` 若因重复指定网络名返回空，自动回退 `create(flat)` 继承已有网络并记录 `netFallbacks`，既不中断流程又能立刻发现意外短接。

### T 型结点圆点 (`railH` / `railV`) 标准写法
```javascript
async function railH(y, xs, net) {
  const sorted = [...new Set(xs)].sort((a, b) => a - b);
  for (let i = 0; i < sorted.length - 1; i++) {
    await wire([[sorted[i], y], [sorted[i + 1], y]], i === 0 ? net : undefined);
  }
}
async function railV(x, ys, net) {
  const sorted = [...new Set(ys)].sort((a, b) => a - b);
  for (let i = 0; i < sorted.length - 1; i++) {
    await wire([[x, sorted[i]], [x, sorted[i + 1]]], i === 0 ? net : undefined);
  }
}
```
在每个分支坐标拆段调用 `sch_PrimitiveWire.create`，可保证每个 T 型交点成为 ≥3 条线段端点，原生渲染标准结点圆点且零 `SHOWFLOATING` 警告。

---

## 2. 导出 8MB 返回体上限 (`RESULT_TOO_LARGE`)

- EasyEDA CLI 的单次 `invoke` JSON 返回上限约为 **8 MB（8,388,608 bytes）**。
- 将 4 页高分辨率 PNG 或合并 PDF 的 Base64 打包在一次 `invoke` 返回必然触发 `RESULT_TOO_LARGE`。
- **正确做法**：
  - 第 1 次 `invoke`：仅返回 ERC 结果 + Protel2 网表文本 + BOM CSV/XLSX（总计 < 1MB）；
  - 后续按页循环 `invoke --args '{"pageIndex": N}'` 每次只导出 1 页 PNG（单页 A2 PNG 约 2–3MB）并重定向至临时 JSON 后由 Python 解码落盘。

---

## 3. 多页标题栏修改与页名缓存

- `eda.dmt_Schematic.modifySchematicPageTitleBlock(...)` 在多页工程中仅稳定作用于当前已激活打开的图页；更新版本号/图幅/公司名时，**必须遍历全部图页逐一 `openDocument` → `modifySchematicPageTitleBlock` → `save()`**。
- 批量新建/删除/重命名图页后，需等待约 600–1000ms 并读回 `getAllSchematicsInfo()` 核实页名确实已刷新（避免偶发残留 `P1`）。

---

## 4. 器件符号极性与隐藏引脚陷阱

**永远以 `eda.sch_SourcePin.getGeometry({ projectId, schematicName, pageName, primitiveId })` 返回的实时引脚坐标和 `pinName` 为准：**
1. **`XT30UPB-M (C428721)`**：**Pin 2 是 `+`（正极），Pin 1 是 `-`（负极）**，千万不要按习惯把 Pin 1 当正极。
2. **二极管与 TVS（`SS14` / `SS34` / `SMDJ30A` / `SMBJ26A`）**：常见符号 `rot=0` 时 Pin 1 (`K/C`) 在左、Pin 2 (`A`) 在右；竖直摆放时 **`rot=270` 才是阴极 `K` 朝上、阳极 `A` 朝下**，水平摆放 **`rot=180` 才是 `A` 在左、`K` 在右**。
3. **贴片 LED 极性不统一**：如 `LTST-C193/C190` 为 Pin 2 = `A(+)`、Pin 1 = `K(-)`，而 `KT-0603R (C2286)` 恰好相反（Pin 1 = `A`，Pin 2 = `K`）；代码中应按 `pinName` 正则动态判定阳/阴极，必要时自动翻转 `rot=270`。
4. **有源蜂鸣器（如 `HNB09A03 C96102`）**：Pin 1 (`+`) 在下方 `(20, 0)`、Pin 2 (`-`) 在上方 `(20, 10)`，不可凭直觉假定上正下负。
5. **`SM712-02HTG (C172881)` 旋转 180°**：`rot=0` 时 Pin 1 在左下、Pin 2 在右下、Pin 3 (GND) 在上；`rot=180` 后 Pin 3 在下、**Pin 1 变为右上、Pin 2 变为左上**，连线必须直接取 `D.pins['1'].x` / `D.pins['2'].x`。
6. **多脚/屏蔽脚接插件**：
   - `BM03B` / `BM04B` 等 SMD 接插件带机械固定焊盘（Pin 4/5 或 Pin 5/6），需统一接地或明确处理，避免 `CHECKFLOATPIN`；
   - 某些 2P 大电流端子（如 `MWX302-50802`）带双排 4 脚封装，易报 3/4 脚悬空，优先选用标准 2 脚 `DB128V-5.08-2P-GN-S (C2915639)`。

---

## 5. macOS 沙箱与命令行参数细节

- macOS 上运行 `LCEDA-Pro` CLI 连接本地编辑器 XPC/桥接时，在默认沙箱内会报 `sandbox_extension_issue_file_to_process failed` / `Connection Invalid`，调用 `LCEDA-Pro` 命令时需允许沙箱外运行；其余 Python 数据解析脚本保持在沙箱内运行即可。
- 大段 JS 脚本务必用 `--code-file <path>`（**不是 `--file`**），避免命令行长度截断或引号转义出错。
- 在 zsh 中运行 Python 生成含反引号的 Markdown 时，**将 Python 写入 `.py` 文件执行**，不要用双引号 `python3 -c "..."` 防止 zsh 吞掉反引号。
- 云工程 `createProject` 后立刻 `openProject` 可能报 `OPEN_PROJECT_FAILED`，需等待 ~2.5s 并显式传入个人/团队 `teamUuid`。
