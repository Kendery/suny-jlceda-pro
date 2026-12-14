# Case 3：工业 24V 双路功率温控与隔离 RS-485 参考板（脱敏开源四层板全流程）

> 对应验收目标：`ACCEPTANCE.md` 中 **N-02 / N-03 / G2 / G4 / G5**。  
> 本案例为完全脱敏的通用开源工业级硬件参考工程，演示 `suny-jlceda-pro` 在**复杂多级电源树、10A 高频功率驱动、PT100 高精度模拟前端、4mm 隔离 RS-485 禁布槽、本地库存与立创采购单自动拆分、嘉立创 4 层 `JLC04161H-3313` 预布局规划**中的全链路工程能力。

---

## 一、参考板架构与嘉立创 4 层工艺规格

- **供电体系**：`24V DC` 工业输入（XT30 + 15A 保险丝 + `SMBJ28A` TVS）→ `TPS54360B`（24V→12V 栅极驱动电源）→ `TPS54331`（12V→5V 逻辑电源）→ `RT9193-3.3`（3.3V 低噪声模拟/MCU 电源）。
- **10A 功率级与硬件过温保护**：`100kHz` 半桥同步驱动（`EG2104` + 2× `BSC016N06NS` + 1206 `5.1Ω` 栅极电阻 + `10uH 15A` 功率电感）+ `LM393` 独立硬件 NTC 迟滞过温关断保护（`Trip 66.51°C / Release 60.70°C`）。
- **主控、精密测温与隔离通信**：`STM32G431CBU6` + `MAX31865AAP+`（4 线制 PT100 + `430Ω 0.1%` 低温漂基准）+ `B0505S-1WR3` + `SIT3088EESA` + `SM712`（跨接 `4mm` 全层隔离槽）。
- **嘉立创 4 层层叠规范**：`JLC04161H-3313`（`1.6mm` 板厚，外层 `1oz` / 内层 `0.5oz`，`Top Signal / L2 Solid GND / L3 Power Split / Bottom Signal`，板框 `100 × 80 mm`，`R3.0mm` 圆角，4× M3 安装孔，3× SMT Mark 点）。

---

## 二、目录结构

```text
examples/case3_industrial_24v_thermal_ctrl/
├── README.md                            # 本说明文档
├── run_case3_verify.py                  # 一键运行全链路 3 阶段验证（8项计算 + BOM拆分 + 4L预布局）
├── bom_sample.csv                       # 23 行 / 33 颗真实立创编号参考 BOM
├── inventory_sample.csv                 # 模拟实验室现有库存表（9 类常备料）
├── pcb_4layer_100x80.json               # 4 层 100x80mm 四分区 + 4mm 隔离槽预布局规格（29 核心器件）
└── expected/
    ├── bom_split_report.md              # 自动生成的本地出库 vs 立创采购对照清单
    └── pcb_4layer_prelayout.html        # 交互式 HTML5/SVG 4 层预布局图（PASS: 0 Collisions）
```

---

## 三、一键复现命令

在仓库根目录（`suny-jlceda-pro/`）下执行：

### 1. 离线一键全流程验证（无需打开嘉立创 EDA）

```bash
python3 examples/case3_industrial_24v_thermal_ctrl/run_case3_verify.py --out-dir /tmp/case3_out
```

**预期结果（退出码 `0`）**：
- **Stage 1（8 项零口算硬件计算全部通过）**：
  - `10A / 1oz / ΔT=10°C` 外层载流：推荐走线宽 **`8.99 mm`**（单面铺铜或双面并联）；`0.3mm` 过孔并联推荐 **`11 pcs`**。
  - `100kHz / Qg=105nC` 栅极驱动：`1206 5.1Ω / 250mW` 降额 **`32.7%`（PASS）**。
  - `24V→12V / 10A` Buck 电感：纹波 `6.00 A_pp`，`Isat >= 16.90 A`，`Irms >= 12.18 A`。
  - NTC 硬件迟滞比较器：`Trip = 66.51 C / Release = 60.70 C`，`ADC Effective R_pu = 9.5469 kOhm (-4.53%)`。
  - `24V` ADC 分压（`100k/10k`）：`Vout = 2.1818 V`；RC 滤波（`10k/1uF`）：`fc = 15.92 Hz`；LED 限流：`1.06 mA`。
- **Stage 2（库存出库 vs 立创采购单拆分）**：
  - 生成 `bom_split_report.md`：本地库存直接出库 **`9 种 / 18 颗`**，立创商城新增采购 **`14 种 / 15 颗`**，精确按立创 `C` 编号自动对齐。
- **Stage 3（4 层 `100×80mm` HTML 预布局与 `4mm` 隔离槽门禁）**：
  - 生成 `pcb_4layer_prelayout.html`：`100x80mm, 29 components, 0 issues`（4 大功能区 + 4× M3 孔 + 3× Mark 点 + `4mm` 隔离槽零越界、零碰撞）。

### 2. 真机一键写入嘉立创 PCB（可选，需运行嘉立创 EDA 专业版）

若已在嘉立创 EDA 中建好该 4 层板工程（取得 `PROJ_ID`），可直接用统一编排器一键把 `100×80mm` 板框、4× M3 安装孔、3× SMT Mark 点、`4mm` 全层禁布隔离槽与 29 个核心器件预摆放坐标写入原生 PCB：

```bash
python3 scripts/lceda_runner.py apply-pcb \
  --project-id "$PROJ_ID" \
  --spec examples/case3_industrial_24v_thermal_ctrl/pcb_4layer_100x80.json \
  --out-dir ./case3_pcb_out \
  --clear-outline --clear-regions
```
