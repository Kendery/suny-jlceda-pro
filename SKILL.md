---
name: suny-jlceda-pro
description: >-
  SunY JLCEDA Pro — unified production-grade hardware engineering workflow for
  JLCEDA Pro / EasyEDA Pro (嘉立创EDA专业版), covering end-to-end schematic design
  (8 stages), deterministic hardware math, continuous-bus A2 drafting, v4.1.x
  cloud-persistence rules, evidence-first independent review, BOM/inventory
  splitting, PCB layout & HTML interactive pre-layout verification (8 stages),
  JLCPCB 2/4-layer stackup/impedance/DFM/SMT rules, and Gerber/CPL sign-off.
  Always pair with `easyeda-cli` whenever designing, drawing, polishing,
  auditing, analyzing existing boards, laying out, or exporting schematics,
  PCBs, BOMs, netlists, or Gerbers in JLCEDA Pro (触发词: "SunY", "suny-jlceda-pro",
  "画原理图", "原理图打磨", "审核原理图", "分析原理图", "画PCB", "PCB布局",
  "PCB布线", "分析PCB", "体检板子", "审查开源板", "转PCB", "阻抗计算",
  "嘉立创打样", "导出BOM", "导出Gerber", "DFM检查", "降本优化").
---

# SunY JLCEDA Pro — 嘉立创 EDA 全栈硬件工程技能

本技能是 SunY 专属的**端到端硬件工程总控技能**，与官方底层驱动技能 **`easyeda-cli`**（保留独立以便 `git pull` 升级）配套协同。凡在嘉立创 EDA 专业版中开展方案选型、原理图绘制/打磨、网表与独立审核、PCB 布局布线、嘉立创 DFM 检查或导出制造文件，**必须同时加载 `easyeda-cli` 与本技能**。

---

## 一、六条全局不可违背的工程铁律

1. **项目目录归位**：工作区下所有正式方案、原理图导出、PCB 导出与采购清单统一写入 `<workspace>/<项目名>/`（分别建 `原理图导出/`、`PCB导出/`）；临时脚本放在会话 scratch 目录，绝不污染项目根目录。
2. **确定性算题（禁止大模型口算）**：凡涉及大电流线宽/压降、过孔并联数、高频栅极电阻热降额、Buck 电感纹波、NTC 比较器迟滞窗口与 ADC 负载偏置、分压、RC 滤波、LED 电流、IPC-2221 高压电气间隙/爬电距离，**必须先运行 [scripts/hw_calc.py](./scripts/hw_calc.py)** 获取精确结果再落盘。
3. **库存优先 + 真规格核验 + 嘉立创降本**：
   - 若工作区存在本地库存表（如 `芯片汇总.xlsx`），**优先复用库存料号**；
   - **严禁盲信外部表格参数**，所有关键器件必须调用 `eda.lib_Device.getByLcscIds()` 核对立创库真实耐压、电流、极性、封装与温漂；
   - 新采购阻容/常规半导体在规格一致时优先选立创 **Basic Part（基础库）** 省去扩展库换料费；默认 `0603` 易焊封装。
4. **嘉立创 EDA v4.1.x 混合写盘与持久化铁律**：详见 [references/lceda-pro-pitfalls.md](./references/lceda-pro-pitfalls.md)。
   - **原理图（`ONLINE` 云工程）**：放器件 / NetFlag / NoConnect 用 `SCH_SourcePrimitiveComponent`；**画导线 / 虚线分框 / 文字标注必须在打开图页后用画布 API `SCH_PrimitiveWire.create` + `Rectangle.create` + `Text.create` + `eda.sch_Document.save()`**（自动合并 WIRE 组、自动生成 T 型结点圆点、100% 落盘云端）；所有极性与连线坐标必须由 `SCH_SourcePin.getGeometry()` 实时读取。
   - **PCB**：`PCB_Source*` 目前为 alpha，自动化操作优先用稳定的 **`PCB_Primitive*` 画布 API**。
5. **证据驱动验收（Verify-Before-Assert）**：绝不凭脚本返回 `ok: true` 宣布完工；原理图须连过 **原生 ERC + Protel2 零单引脚门禁 + 分页 PNG 视觉复检 + 独立子代理 P0/P1 对抗审核**；PCB 须连过 **HTML 预布局碰撞检测 + 0 DRC / 0 飞线 + 2D/3D 视觉复检 + 制造文件核对**。
6. **无头会话卫生、存量板“只读优先”与白话报告纪律**：自建无头会话结束时必须执行 `session close --session <id> --destroy`，绝不 `stop` 服务或触碰用户桌面 GUI 窗口；分析**现有/第三方原理图或 PCB** 时，**必须先执行严格只读体检**（`audit-sch` / `audit-pcb` / `audit-mfg`，零修改原工程、零 `save()`）。**无论是导出的 Markdown 报告（默认 `--style friendly`）还是对话中的分析解读，一律默认采用“人话优先、专业兜底”风格**：先给红绿灯一句话总评（能不能直接打样），再按「发现了什么 → 通俗解释 → 不改会怎样（烧板/不通电/开裂/加价） → 怎么改最省事」四步展开说明，并列出已通过的白话体检清单与省钱/焊接贴士，将原始底层数据收拢至文末附录（需极简纯技术格式时再传 `--style concise`）。

---

## 二、按需路由表（渐进式读取，严禁一次全量塞入上下文）

根据当前任务阶段，**仅读取对应的一至两份参考手册**并调用配套脚本：

| 当前任务类型 | 必读参考文档 | 配套可执行脚本 |
| :--- | :--- | :--- |
| **原理图设计、绘图、A2 连续主干重构与打磨** | [references/schematic-workflow.md](./references/schematic-workflow.md)<br>[references/lceda-pro-pitfalls.md](./references/lceda-pro-pitfalls.md) | [scripts/hw_calc.py](./scripts/hw_calc.py)<br>[scripts/sch_hybrid_engine.js](./scripts/sch_hybrid_engine.js)<br>[scripts/lceda_runner.py](./scripts/lceda_runner.py) |
| **原理图 ERC/网表校验、BOM 拆分与独立对抗审核** | [references/schematic-audit-checklist.md](./references/schematic-audit-checklist.md) | [scripts/verify_netlist_erc.py](./scripts/verify_netlist_erc.py)<br>[scripts/split_inventory_bom.py](./scripts/split_inventory_bom.py)<br>[scripts/lceda_runner.py](./scripts/lceda_runner.py) |
| **PCB 板框/层叠规划、模块分区与 HTML 预布局** | [references/pcb-workflow.md](./references/pcb-workflow.md)<br>[references/jlcpcb-dfm-stackup.md](./references/jlcpcb-dfm-stackup.md) | [scripts/pcb_prelayout_viewer.py](./scripts/pcb_prelayout_viewer.py)<br>[scripts/pcb_apply_prelayout.js](./scripts/pcb_apply_prelayout.js)<br>[scripts/lceda_runner.py](./scripts/lceda_runner.py) |
| **PCB 功率/EMI/安规布线、规则/覆铜、丝印精修与投产签收** | [references/pcb-layout-emi-checklist.md](./references/pcb-layout-emi-checklist.md)<br>[references/jlcpcb-dfm-stackup.md](./references/jlcpcb-dfm-stackup.md)<br>[references/lceda-pro-pitfalls.md](./references/lceda-pro-pitfalls.md) | [scripts/hw_calc.py](./scripts/hw_calc.py)<br>[scripts/pcb_setup_4layer_rules.js](./scripts/pcb_setup_4layer_rules.js)<br>[scripts/pcb_polish_silkscreen.js](./scripts/pcb_polish_silkscreen.js)<br>[scripts/pcb_export_mfg.js](./scripts/pcb_export_mfg.js)<br>[scripts/lceda_runner.py](./scripts/lceda_runner.py) |
| **现有/第三方原理图、PCB 与生产包深度体检与降本分析（只读审计）** | [references/schematic-audit-checklist.md](./references/schematic-audit-checklist.md)<br>[references/pcb-layout-emi-checklist.md](./references/pcb-layout-emi-checklist.md)<br>[references/jlcpcb-dfm-stackup.md](./references/jlcpcb-dfm-stackup.md) | [scripts/sch_audit_topology.py](./scripts/sch_audit_topology.py)<br>[scripts/pcb_audit_board.js](./scripts/pcb_audit_board.js)<br>[scripts/audit_mfg_package.py](./scripts/audit_mfg_package.py)<br>[scripts/audit_report_friendly.py](./scripts/audit_report_friendly.py)<br>[scripts/lceda_runner.py](./scripts/lceda_runner.py) |

---

## 三、端到端阶段总览（原理图 8 步 → PCB 8 步）

- **上半场（原理图 8 阶段，详规见 [schematic-workflow.md](./references/schematic-workflow.md)）**：
  `1. 需求边界冻结` → `2. 库存优先与立创真规格核验` → `3. hw_calc 定量硬算与安全拓扑` → `4. A2 分页与连续主干规划` → `5. Source放器件 + Canvas连线云落盘` → `6. 原生 ERC + Protel2 零单引脚门禁` → `7. 分页高清 PNG 视觉复检` → `8. 独立子代理 P0/P1 证据审核与 BOM 拆分`。
- **下半场（PCB 8 阶段，详规见 [pcb-workflow.md](./references/pcb-workflow.md)）**：
  `1. 结构/层叠/嘉立创工艺冻结` → `2. 三区物理隔离预布局` → `3. HTML 交互式预布局与自动碰撞检测` → `4. 载流/过孔/阻抗预算` → `5. 关键路径优先布线（热环路/Kelvin/模拟/ESD/差分）` → `6. 写入嘉立创 EDA PCB 与封装核实` → `7. L2 完整地平面/铺铜/散热过孔/丝印精修` → `8. 0 DRC + 2D/3D 复检 + Gerber/BOM/CPL 投产放行`。

---

## 四、工具箱速查

- **统一 CLI 编排器（支持 `--reuse-gui` 半离线协同，涵盖正向设计 + 存量板只读体检全链路）**：
  - `python3 <skill-dir>/scripts/lceda_runner.py {detect|create-project|draw-sch|export-verify|apply-pcb|setup-pcb|polish-silkscreen|export-mfg|audit-pcb|audit-sch|audit-mfg} --help`
- **确定性硬件计算器**：`python3 <skill-dir>/scripts/hw_calc.py {trace|via|gate|buck|ntc-hys|divider|rc|led|creepage} --help`
- **通用 4 层规则预设模板**：[scripts/presets/4l_sig_gnd_pwr_sig.json](./scripts/presets/4l_sig_gnd_pwr_sig.json)（标准混合信号/电源）与 [scripts/presets/4l_low_emi_dual_gnd.json](./scripts/presets/4l_low_emi_dual_gnd.json)（Rick Hartley 双地层极低 EMI），可直接传给 `lceda_runner.py setup-pcb --spec` 套用。
- **ERC + Protel2 网表门禁**：`python3 <skill-dir>/scripts/verify_netlist_erc.py <erc_netlist.json> --check-nets NET1,NET2`
- **库存出库 vs 立创采购拆分**：`python3 <skill-dir>/scripts/split_inventory_bom.py --bom <BOM.csv> --inventory <库存表> --out <输出.md>`
- **HTML 交互式 PCB 预布局与碰撞检测**：`python3 <skill-dir>/scripts/pcb_prelayout_viewer.py --spec <layout.json> --out <prelayout.html>`
- **自动化正常+异常测试集**：`python3 <skill-dir>/tests/test_tools.py`
