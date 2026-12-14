# Case 1：USB Type-C 5V → 3.3V 低噪声电源与 ESD 保护模块（端到端快速复现）

> 对应验收目标：`ACCEPTANCE.md` 中 **N-01 / N-02 / G3 / G4 / G5**。  
> 本案例在 **嘉立创 EDA 专业版 `V4.1.128`（ONLINE 云端模式）** 全流程真机跑通，包含从**零代码工程创建 → 声明式原理图混合写盘 → 会话重开持久化检验 → 0 ERC / 0 单引脚网表与 PNG/BOM 导出 → 0 碰撞 HTML 预布局校验 → 嘉立创 PCB 自动回写**的完整闭环。

---

## 一、设计规格与器件清单

- **功能框图**：USB Type-C（16P，`C165948`）→ CC1/CC2 5.23kΩ 下拉识别（`C861485`）+ USBLC6-2SC6 ESD 防护（`C7519`）→ RT9193-3.3 300mA LDO 稳压（`C22466428`）→ 电源指示蓝灯（470Ω + `LTST-C193TBKT-5A`）+ PH2.0-4P 电源/数据输出（`C722763`）。
- **板框与结构**：`50 × 35 mm`（圆角 `R2.0 mm`），4× M3 安装孔（`Ø3.2 mm` 钻孔 / `Ø6.2 mm` 禁布区），3× SMT Mark 点（`Ø1.0 mm`），1× 顶边净空禁布区，共 `12` 个真实立创商城编号器件、`8` 个完整电气网络。

### 实机导出原理图预览（`JLCEDA Pro V4.1.128` 实测产物）

![Case 1 原理图实机导出](./expected/01_Main.png)

---

## 二、目录结构

```text
examples/case1_typec_3v3_miniboard/
├── README.md                              # 本说明文档
├── sch_spec.json                          # 声明式原理图 JSON（12 器件 + 正交导线/主干/分框/标注）
├── pcb_layout.json                        # PCB 预布局 JSON（50x35mm 板框/孔位/Mark点/禁布区/器件坐标）
└── expected/
    ├── 01_Main.png                        # 真机导出的高清原理图 PNG
    ├── Case1_TypeC_3V3_BOM.csv            # 真机导出的标准立创 BOM 表
    ├── Case1_TypeC_3V3_Netlist_Protel2.net# 真机导出的 Protel2 网表
    ├── erc_netlist.json                   # 真机导出的 ERC + 网表门禁输入文件
    └── pcb_prelayout_preview.html         # 交互式 HTML5/SVG 预布局图（PASS: 0 Collisions）
```

---

## 三、快速复现命令

以下所有命令均在仓库根目录（`suny-jlceda-pro/`）下执行。

### 方式 A：离线零依赖复现（无需安装嘉立创 EDA，30 秒验证计算/门禁/预布局）

```bash
# 1. 复核 LED 限流电流与走线载流计算（零口算）
python3 scripts/hw_calc.py led --vcc 3.3 --vf 2.8 --r-ohm 470
python3 scripts/hw_calc.py trace --current 0.5 --temp-rise 10 --oz 1

# 2. 对实机导出的 ERC + Protel2 网表执行零警告/零单引脚门禁校验
python3 scripts/verify_netlist_erc.py \
  examples/case1_typec_3v3_miniboard/expected/erc_netlist.json \
  --check-nets USB_VBUS,+3.3V,GND,USB_DP,USB_DN,USB_CC1,USB_CC2,LED1_A

# 3. 从 pcb_layout.json 重新生成交互式 HTML 预布局图并校验 0 碰撞
python3 scripts/pcb_prelayout_viewer.py \
  --spec examples/case1_typec_3v3_miniboard/pcb_layout.json \
  --out /tmp/case1_prelayout.html
```

**预期输出**：
- `hw_calc.py led` 输出：`I_led = 1.06 mA`, `P_r = 0.53 mW`。
- `verify_netlist_erc.py` 退出码 **`0`**，输出 `DRC total entries: 0`、`Total Protel2 nets: 8`、`Single-pin nets: 0`、`PASS: 0 fatal/error, 0 electrical warnings, 0 single-pin nets.`。
- `pcb_prelayout_viewer.py` 退出码 **`0`**，输出 `(50x35mm, 12 components, 0 issues)`，浏览器打开 HTML 显示绿色 `PASS: 0 Collisions`。

---

### 方式 B：真机全自动端到端复现（需本地运行嘉立创 EDA 专业版 v4.1.70+ 并开启 CLI Bridge）

```bash
# 1. 探测客户端与 Bridge 状态（确认 connected: true）
python3 scripts/lceda_runner.py detect

# 2. 创建全新云端/本地工程并记录返回的 projectId
python3 scripts/lceda_runner.py create-project \
  --name "SunY_Case1_Demo" \
  --slug "suny-case1-demo" \
  --page-name "01_Main"

# 将上一步返回的 UUID 写入环境变量（示例：export PROJ_ID=<你的projectId>）
export PROJ_ID="<你的projectId>"

# 3. 混合写盘绘制原理图 + 自动销毁并重开无头会话验证 100% 云端持久化
python3 scripts/lceda_runner.py draw-sch \
  --project-id "$PROJ_ID" \
  --spec examples/case1_typec_3v3_miniboard/sch_spec.json \
  --verify-persistence

# 4. 分页导出 ERC / Protel2 网表 / BOM / 高清 PNG，并自动执行 ERC 门禁
python3 scripts/lceda_runner.py export-verify \
  --project-id "$PROJ_ID" \
  --out-dir ./case1_run_out \
  --prefix Case1_TypeC_3V3 \
  --check-nets USB_VBUS,+3.3V,GND,USB_DP,USB_DN

# 5. 先跑 0 碰撞 HTML 校验，通过后自动导入变更并写入 PCB（板框/孔/Mark点/禁布区/12器件坐标）
python3 scripts/lceda_runner.py apply-pcb \
  --project-id "$PROJ_ID" \
  --spec examples/case1_typec_3v3_miniboard/pcb_layout.json \
  --out-dir ./case1_run_out \
  --import-changes --clear-outline --clear-regions
```

---

## 四、实测验收指标对照（已于 `LCEDA-Pro 4.1.128` 实测）

| 验收维度 | 预期指标 | 实测结果 | 结论 |
| :--- | :--- | :--- | :---: |
| 原理图写盘与重开持久化 | `wireErrors=0`，重开后元件/导线/分框/标注 100% 留存 | `components=17 (12器件+5网络旗标), wires=22(合并后), rects=2, texts=5` | ✅ PASS |
| 原理图 ERC 与网表门禁 | 0 Fatal / 0 Error / 0 电气警告 / 0 单引脚网络 | `DRC total entries: 0`, `8 nets`, `0 single-pin` | ✅ PASS |
| PCB HTML 预布局碰撞检测 | 0 `[EDGE]` / 0 `[OVERLAP]` / 0 `[HOLE]` / 0 `[KEEPOUT]` | `50x35mm, 12 components, 0 issues` | ✅ PASS |
| PCB 自动回写与 DRC 摘要 | 板框 + 4 孔 + 3 Mark + 1 禁布区 + 12/12 器件无缺失 | `componentsMissing: []`, `drcSummary: ["Connection Error"]`（仅未布线飞线，0 净空违规） | ✅ PASS |
