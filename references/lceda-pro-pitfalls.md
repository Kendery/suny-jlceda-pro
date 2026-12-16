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
- **`LCEDA-Pro invoke` 没有 `--args-file` 参数**（仅支持 `--args <json>`）：传 `--args-file` 会被静默忽略导致 `__CLI__.args === undefined`！因此 PCB 诊断与丝印脚本应优先直接从实时 PCB 读取器件中心与焊盘真实外框（`pcb_PrimitiveComponent.getAll()` + `getAllPinsByPrimitiveId()`），仅通过 `--args` 传递紧凑配置 JSON。
- 在 zsh 中运行 Python 生成含反引号的 Markdown 时，**将 Python 写入 `.py` 文件执行**，不要用双引号 `python3 -c "..."` 防止 zsh 吞掉反引号。
- 云工程 `createProject` 后立刻 `openProject` 可能报 `OPEN_PROJECT_FAILED`，需等待 ~2.5s 并显式传入个人/团队 `teamUuid`。

---

## 6. 4 层 PCB 自动化、极速布线引擎与生产导出实战避坑（`v4.1.128` 实测）

以下条目均来自 `JLCEDA Pro v4.1.128`（`HALF_OFFLINE` / `ONLINE` 模式）端到端完成 221 器件 4 层板达到 **0 DRC / 0 飞线 / 完整 17 文件 Gerber+BOM+CPL 导出** 过程中的实测总结：

1. **半离线 / 在线模式下复用用户 GUI 会话（切勿强开第二个无头会话）**：
   - 若用户已在桌面客户端打开目标工程，强行新开无头会话并发打开同一工程易触发 `PCB_DOCUMENT_NOT_READY` 或文档锁冲突。
   - **正确做法**：先执行 `LCEDA-Pro session list` 检测 `origin === "user" && status === "alive"` 的活动会话，通过 `--session <userSid>`（或 `lceda_runner.py --reuse-gui`）直接协同操作，且**绝不关闭或销毁用户的 GUI 会话**。
2. **`PCB_Drc.overwriteCurrentRuleConfiguration()` 必须传 `.config` 内层对象**：
   - `const curCfg = await eda.pcb_Drc.getCurrentRuleConfiguration()` 返回 `{ name, config }` 包装体；直接传 `curCfg` 会静默返回 `false`！
   - **正确做法**：修改 `curCfg.config.Physics.{Track, 'Differential Pair', 'Via Size'}` 后，调用 `overwriteCurrentRuleConfiguration(curCfg.config)` 并配合 `saveRuleConfiguration(curCfg.config, 'CustomRuleName', true)` 持久化命名规则集。
3. **跨隔离槽器件（如隔离 RS485/光耦/数字隔离器）的禁布区规则与引脚方向校验**：
   - 在跨槽器件正下方挖空四层铜皮时，`PCB_PrimitiveRegion.create(12, poly, [5, 6, 7, 8], name, 10, false)` **必须省略规则 `2` (`NO_COMPONENTS`)**，否则会报 `Device to Prohibited Region` DRC 错误；规则 `[5,6,7,8]` 即可同时切穿 Top/Inner1/Inner2/Bottom 四层铜皮并禁止走线/过孔穿越。
   - 隔离槽方向**绝不可按封装外框猜测**，必须先调用 `getAllPinsByPrimitiveId()` 读取两侧引脚真实坐标（旋转 90° 后逻辑侧与隔离侧轴向会翻转），将隔离槽严格居中于两侧引脚排之间（距引脚 `≥ 1.5mm`）。
4. **`ULTRA_FAST` 自动布线引擎（`optimization: 2`）四层板四条铁律**：
   - **布线前务必先删铺铜**：`Bottom (2)` / 内电层的实心铺铜会被 `ULTRA_FAST` 视为不可穿越障碍物，导致无法使用底层；必须先 `pcb_PrimitivePour.delete(...)` 清空铺铜，布线完成后再重建并 `rebuildAllCopperRegions()`。
   - **避免 `"top and bottom layer must be signal layers"` 报错**：引擎按层号校验信号层属性，若对 `Inner1 (15)` / `Inner2 (16)` 传入 `use: 'plane'` 或 `'none'` 会导致 Worker 失败；正确配置为 4 层均传 `use: 'signal'`，对 `15`/`16` 设置高代价（`cost: 15..20`）并在 `classes[].layers` 中限定信号走 `[1, 2]` 或 `[1, 2, 16]`，同时用 `skipNets` 跳过由内电层承接的电源/地网络。
   - **网格步长与非阻塞轮询**：默认 `1.9685 mil` 网格极慢，设为 `grid: { pitch: 5.0 }`（`0.127mm`）提速 5–10 倍且保持 45° 走线质量；先用内层扇出过孔连接平面网络，再针对少量被阻挡的残余网络做局部 **Rip-Up & Reroute**（仅拆 2–4 个紧邻阻挡网络 + `skipNets` 跳过其余已布通网络 + `keepExisting: true`），通常 5–15 秒即可清零全部飞线。
   - **异形多边形焊盘与异形槽孔保护**：大功率 PDFN5x6 / D2PAK 漏极铜片焊盘或 USB-C 槽孔外壳焊盘在 `ULTRA_FAST` 粗网格下可能被低估外框导致 `SMD Pad to Track` 违规；可在布线期间在对应位置临时加设 `Layer 1` / `Layer 12` 禁布区 `[5, 7]`，布线后删除，或直接在功率焊盘内打合规过孔直连内电层。
5. **`eda.pcb_PrimitivePad.getAll()` 包含全部器件焊盘（不只是独立安装孔！）**：
   - 在脚本中计算过孔/走线避障时，切勿将 `pcb_PrimitivePad.getAll()` 当成“仅独立安装孔”并赋予大半径（如 `3.5mm`），否则会给全板几百颗器件焊盘套上不可穿越气泡导致扇出失败；应通过 `pcb_PrimitiveComponent.getAllPinsByPrimitiveId()` 获取真实器件焊盘，安装孔与 Mark 点单独按设计坐标录入。
6. **程序创建/替换过孔后必须刷新飞线连通图**：
   - 通过 `eda.pcb_PrimitiveVia.create(net, x, y, holeMil, odMil)` 创建或替换过孔后，直接调用 `eda.pcb_Drc.check()` 可能因旧连通图缓存误报 `Connection Error`。
   - **正确做法**：在 `pcb_Drc.check()` 之前务必执行 `await eda.pcb_Document.startCalculatingRatline()` 并等待 `1200–1500ms`，即可准确刷新全板连通性与 `getRatlines().total`。
7. **丝印 API 区分、紧贴器件重排与手工焊接可读性**：
   - 器件位号属于 **`PCB_PrimitiveAttribute`**（`key === 'Designator'`），自定义引脚/板名标注属于 **`PCB_PrimitiveString`**（`Layer 3`，`alignMode: 5` 居中）。
   - **避免“位号飘太远”三大铁律**：① **绝不过度膨胀避障半径**（过孔取真实外径 `od/2 + 0.16mm`、0603 焊盘取 `0.48mm`，而不是把气泡放大 4 倍吞掉贴边空位）；② **高密区小阻容采用紧凑清晰字号**（常规阻容 `22mil / 5.5mil`，极密簇降档 `20mil / 5.0mil`，符合嘉立创 4 层绿油最小 `5mil` 丝印线宽；核心 IC/接插件保持 `28mil / 6.0mil`）；③ **按局部邻域密度从高到低排序**（让最拥挤的 0603 优先抢占 `≤1.0mm` 贴边空位），并以**边缘距离严格排序** + 细网格二次收敛，实测中位边距离可压至 `~0.78mm`、`>96% ≤2.5mm` 且保持 `0` 文字重叠、`0` 压过孔、`0` DRC。
   - **务必在最终布线与全部过孔定型之后再次运行 `pcb_polish_silkscreen.js`**（或 `lceda_runner.py polish-silkscreen --reuse-gui`），实时读入 `pcb_PrimitiveVia.getAll()`，确保无任何位号或功能标注压到新增过孔。
8. **`PCB_ManufactureData` 生产资料导出防超时与防 8MB 截断**：
   - 切勿在单次 `invoke` 内串联 `getGerberFile` + `getBomFile` + `getPickAndPlaceFile` + `getInteractiveBomFile` + `getPdfFile`（极易触发 120s 超时或超过 `8,388,608 bytes` 的 `RESULT_TOO_LARGE` 上限，尤其是大型板的 `iBOM` HTML）。
   - **正确做法**：使用 `scripts/pcb_export_mfg.js`（或 `lceda_runner.py export-mfg`）**逐项独立调用**（`signoff` → `gerber` → `bom` → `cpl`）；同时注意 `getBomFile(..., 'csv')` 与 `getPickAndPlaceFile(..., 'csv', 'mm')` 导出内容实际为带 `FF FE` BOM 的 **UTF-16LE 制表符分隔（TSV）**，读取/转换时须按 UTF-16LE + `\t` 解码。
