# 原理图 8 阶段生产级设计、绘制与审核规范

> 执行本流程前须先遵守顶层 [../SKILL.md](../SKILL.md) 的六条铁律，并与 [./lceda-pro-pitfalls.md](./lceda-pro-pitfalls.md) 配合使用。

---

## 阶段 1：需求澄清与系统边界冻结
- 明确供电电压范围与峰值/稳态电流、功率负载与驱动方式、通信/传感器接口、人机/调试接口、安规与硬件保护底线。
- 凡涉及不明确规格（如外接模块电平、散热/装配约束、屏幕/端子型号），先向用户确认，绝不臆测。

## 阶段 2：库存匹配、立创真规格核验与方案评审
- 解析工作区现有库存表（如 `芯片汇总.xlsx`），优先复用库存料号，并**记录通过 `eda.lib_Device.getByLcscIds()` 揪出的外部表格参数勘误**。
- 缺件在立创商城筛选现货，优先 `Basic Part（基础库）` 降低 SMT 换料费，常规阻容默认 `0603`、易手工焊接封装。
- 输出《控制电路设计方案》供用户确认架构、关键 IC 与核心保护策略后再动手建工程。

## 阶段 3：确定性工程计算与安全拓扑定型
- 使用 [../scripts/hw_calc.py](../scripts/hw_calc.py) 逐项硬算关键参数并留档：
  - `hw_calc.py gate`：高频栅极电阻功耗（必须 ≤ 50%–70% 额定功率）与 MOS 开关损耗；
  - `hw_calc.py buck`：Buck 电感纹波电流、$I_{peak}$（$I_{sat} \ge 1.3 I_{peak}$）、$I_{rms}$ 与输出纹波；
  - `hw_calc.py ntc-hys`：比较器超温关断/恢复迟滞温度与对 ADC 的等效并联偏置；
  - `hw_calc.py divider` / `rc` / `led`：ADC 分压、滤波截止频率、3.3V 蓝/绿 LED 真实电流。
- 核对 [./schematic-audit-checklist.md](./schematic-audit-checklist.md) 的关键拓扑约束（LDO 输出 ESR、PPTC 上下游限流选择性、热焊盘网络属性、JTAG 复用引脚、硬件互斥、星形单点接地）。

## 阶段 4：A2 分页规划与出版级版式规范
- 统一采用 **A2 标准图框（`2338×1652`）**，有效绘图安全区严格控制在 `x ∈ [80, 2250]`, `y ∈ [200, 1510]`（完全避让右下角标题栏）。
- 每页按功能划分 3–5 个虚线分区框（钢蓝 `#4A6FA5` 虚线框、加粗标题 `#1B365D`、工程说明 `#334155`）。
- 信号与电流方向严格遵循 **左输入 → 右输出，上电源 → 下接地**；主功率链路与差分总线采用**连续主干线 + 拆段 T 型分支（`railH`/`railV`）**，仅跨页或高密 MCU 引脚使用短线标签。
- 全图坐标与线长强制为 **5 或 10 的整数倍**（杜绝 `NETOBJECTONGRID`）；相邻长型号器件（如成排 LED）采用错层布局防止丝印文字碰撞。

## 阶段 5：脚本化绘图与云端落盘
1. 建工程/建页并**逐页打开调用 `modifySchematicPageTitleBlock`** 统一写入图幅、项目名与版本号后保存（不能只在第 1 页调一次）。
2. 批量放置器件、电源/地 NetFlag 与 NoConnect 标记（`SCH_SourcePrimitiveComponent`），等待 `waitForPersistReady`。
3. 逐页 `openDocument` → `waitForDocumentReady` → 用画布 API (`SCH_PrimitiveWire.create` / `Rectangle.create` / `Text.create`) 完成全页连线与分框标注 → `eda.sch_Document.save()`（详见 [./lceda-pro-pitfalls.md](./lceda-pro-pitfalls.md)）。

## 阶段 6：原生 ERC + Protel2 网表自动门禁
- 遍历打开全页并 `waitForAllDocsConsistent()` 后，导出原生 DRC、`Protel2` 网表、`BOM.csv` / `BOM.xlsx`。
- 运行 [../scripts/verify_netlist_erc.py](../scripts/verify_netlist_erc.py) 强制验收：
  - **门禁底线**：`0 Fatal`、`0 Error`、`0 电气类警告`（`SHOWFLOATING` / `SHOWDANDLING` / `CHECKFLOATPIN` / `ONENETNAME` / `NETOBJECTONGRID` 全清零）、**`0 单引脚网络`**。
  - 通过 `--check-nets` 抽查所有核心功率、保护、通信、模拟采样网络的逐脚连接清单。

## 阶段 7：按页导出高清 PNG 并逐页视觉自查
- **按页分次**调用 `getExportDocumentFile(..., 'PNG', { theme: 'Black on White', lineWidth: 'Always 1px' }, 'Current Schematic Page')`（绕开 8MB `RESULT_TOO_LARGE` 上限）。
- **必须用 `read_file` 逐页打开全部 PNG 肉眼复核**：
  - 排查文字重叠、多余悬空线头、电源符号贴近导线误导、符号越框、标题栏版本号不一致；
  - 核对二极管、TVS、电解电容、蜂鸣器、XT30 等有极性器件的视觉朝向与网表一致。

## 阶段 8：证据驱动独立对抗审核 → 闭环修复 → BOM/文档同步
1. 派发**全新上下文的独立 `research` 子代理**，仅读取导出的 Protel2 网表、BOM CSV 与全套 PNG，严格对照 [./schematic-audit-checklist.md](./schematic-audit-checklist.md) 输出带逐脚证据与公式验算的 **P0 / P1 / Pass 审单**。
2. 所有 **P0 阻塞项** 与高价值 **P1 项** 原地修复，升级版本号，重跑阶段 6 与阶段 7 全部验证。
3. 运行 [../scripts/split_inventory_bom.py](../scripts/split_inventory_bom.py) 生成《库存出库 vs 立创采购清单》，同步更新设计方案文档与固件避坑备忘（如 JTAG 复用、NTC 等效上拉、串口上拉）。
4. 用 `session close --session <id> --destroy` 销毁自建无头会话，提示用户在桌面嘉立创 EDA 刷新/重开工程页签，准备转入 PCB 阶段（[./pcb-workflow.md](./pcb-workflow.md)）。
