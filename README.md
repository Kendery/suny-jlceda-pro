# SunY JLCEDA Pro (`suny-jlceda-pro`)

> `#嘉立创EDA AI生态热身赛`（AI Agent 赛道 · Agent Skill / Workflow）
>
> Production-grade AI Agent Skill for **JLCEDA Pro / EasyEDA Pro (嘉立创EDA专业版)** — End-to-End Schematic (8 Stages) → Deterministic Hardware Math → PCB Layout & HTML Pre-Layout (8 Stages) → JLCPCB DFM / SMT Release.

一套面向 **嘉立创 EDA 专业版（JLCEDA Pro / EasyEDA Pro）** 的**生产级 AI 硬件工程总控技能（Skill）**，与官方底层 CLI 驱动技能 [`easyeda-cli-skill`](https://github.com/easyeda/easyeda-cli-skill) 配套协同，解决 AI 画板常见的“盲画乱连、云端丢线、口算出错、文字重叠、脱离嘉立创工艺”等实战痛点。

---

## 核心特性

- **双 8 阶段标准化闭环**：
  - **原理图 8 阶段**：需求边界冻结 → 库存优先与立创库真规格核验 → 确定性脚本硬算 → A2 连续主干版式规划 → Source+Canvas 混合落盘 → 原生 ERC + Protel2 零单引脚门禁 → 分页高清 PNG 视觉复检 → 独立子代理证据驱动 P0/P1 对抗审核与 BOM 拆分。
  - **PCB 8 阶段**：板框/安装孔/限高与嘉立创层叠冻结 → 强电/数字/模拟三区物理隔离 → **HTML5/SVG 交互式预布局与自动碰撞检测** → 载流/过孔/阻抗预算 → 关键路径优先布线（热环路/Kelvin/ESD 流经式/晶振孤岛/隔离槽） → 写入 PCB → L2 完整地平面与丝印精修 → 0 DRC + 2D/3D + Gerber/BOM/CPL 投产放行。
- **嘉立创 EDA v4.1.x 实战避坑沉淀**：总结实测混合写盘法（解决 `ONLINE` 云工程下 `Source` 导线不合并与会话重开丢线问题）、T 型结点圆点拆段写法、8MB 分页导出规避、多页标题栏逐页保存、`getGeometry()` 实时极性判别。
- **零依赖 Python 工程工具箱（告别大模型口算）**：
  - `scripts/hw_calc.py`：IPC-2221 载流/压降与高压爬电/电气间隙（`creepage`）、过孔并联数、MOS 栅极驱动高频功耗与开关损耗、Buck 电感纹波、NTC 比较器精确 2 节点 KCL 迟滞与 ADC 偏置、分压、RC 滤波、LED 限流（9 个子命令）。
  - `scripts/verify_netlist_erc.py`：原生 ERC + Protel2 网表自动化门禁（0 Fatal / 0 Error / 0 电气警告 / 0 单引脚网络）。
  - `scripts/split_inventory_bom.py`：将嘉立创导出的 BOM 自动按立创编号拆分为「现有库存出库」与「立创商城新采购」对照清单。
  - `scripts/pcb_prelayout_viewer.py`：输入 JSON 布局规划，自动生成带 5mm 网格的交互式 HTML5/SVG 预布局图，并自动报出重叠、越界、侵入安装孔与隔离槽问题。
- **渐进式上下文架构（极省 Token）**：顶层 `SKILL.md` 仅作精简总纲与路由表，按当前任务阶段按需读取 `references/` 对应手册。

---

## 目录结构

```text
suny-jlceda-pro/
├── SKILL.md                              # 总控入口：六条铁律 + 按需路由表
├── ACCEPTANCE.md                         # 赛事目标验收表（正常/异常场景量化标准与多模型验证矩阵）
├── references/
│   ├── schematic-workflow.md             # 原理图 8 阶段设计、绘图与验收规范
│   ├── pcb-workflow.md                   # PCB 8 阶段布局布线与投产规范
│   ├── lceda-pro-pitfalls.md             # 嘉立创 EDA v4.1.x API/云持久化避坑手册
│   ├── jlcpcb-dfm-stackup.md             # 嘉立创 2/4 层层叠（7628/3313）、阻抗与 SMT/DFM 红线
│   ├── schematic-audit-checklist.md      # 原理图证据驱动 P0/P1 独立审核清单
│   └── pcb-layout-emi-checklist.md       # PCB 功率/混合信号/EMI/安规/DFT/DFA 签收清单
├── scripts/
│   ├── lceda_runner.py                   # 跨平台统一 CLI 编排器（建工程/画图/持久化/PCB规则/丝印/生产导出）
│   ├── sch_hybrid_engine.js              # 嘉立创 v4.1.x 原理图声明式混合写盘引擎（支持符号引脚引用）
│   ├── sch_export_erc_bom.js             # ERC + Protel2 网表 + BOM 导出脚本
│   ├── sch_export_png.js                 # 分页高清 PNG 导出脚本（规避 8MB 上限）
│   ├── pcb_apply_prelayout.js            # HTML 预布局 JSON 自动回写嘉立创 PCB（板框/螺孔/Mark/禁布/器件）
│   ├── pcb_setup_4layer_rules.js         # 4 层板叠层、DRC 规则预设、网络类/差分对、禁铜隔离槽与覆铜配置
│   ├── pcb_polish_silkscreen.js          # 零重叠位号与接插件逐脚功能丝印引擎（自动避让焊盘与全部过孔）
│   ├── pcb_export_mfg.js                 # 0-DRC 签收门禁 + 逐项无超时 Gerber/BOM/CPL 生产包导出
│   ├── pcb_audit_board.js                # 存量 PCB 严格只读深度体检（板框/孤铜/板边/丝印/同步/P0-P2评分）
│   ├── sch_audit_topology.py             # 现成原理图网表拓扑、电源树、MCU/I2C/USB-C/MOS 规则与 BOM 审计
│   ├── audit_mfg_package.py              # 离线生产包体检器（无需 EDA：Gerber 层校验 + BOM/CPL 1:1 碰撞体检）
│   ├── presets/                          # 通用 4 层规则预设模板（标准 Sig-GND-PWR-Sig 与 Rick Hartley 双地层）
│   ├── hw_calc.py                        # 确定性硬件工程计算器（9 个子命令，含 IPC-2221 爬电间隙）
│   ├── verify_netlist_erc.py             # ERC + Protel2 零单引脚门禁校验
│   ├── split_inventory_bom.py            # 库存出库 vs 立创采购单自动拆分
│   └── pcb_prelayout_viewer.py           # 交互式 HTML5/SVG PCB 预布局与碰撞检测
├── examples/
│   ├── README.md                         # 3 套可一键复现端到端测试案例总览
│   ├── case1_typec_3v3_miniboard/        # Case 1: Type-C 5V->3.3V 快速入门全闭环（含 V4.1.128 实机产物）
│   ├── case2_fault_injection_suite/      # Case 2: E-01~E-05 异常故障注入与自动拦截测试套件
│   └── case3_industrial_24v_thermal_ctrl/# Case 3: 工业 24V 四层温控参考板（脱敏开源版）
├── benchmarks/
│   ├── README.md                         # 多厂商大模型同基准评测协议与参与指南
│   ├── benchmark_prompts.md              # 统一标准提示词任务卡（T1 ~ T4）
│   ├── run_baseline_capture.py           # 一键自动化采集与隐私脱敏 JSON 证据生成脚本
│   ├── multi_model_report.md             # 多厂商大模型横向实测汇总报告
│   └── runs/                             # 各厂商原始机器实测 JSON 留痕（已含 Google Gemini 基线）
└── tests/
    └── test_tools.py                     # 自动化单元测试 + 3 套 examples 端到端回归套件
```

---

## 安装与使用

### 1. 前置依赖
1. 安装 **嘉立创 EDA 专业版桌面客户端（v4.1.70+，推荐 v4.1.128+）**。
2. 与官方 CLI 驱动技能并列安装到你的 AI Agent 技能目录（支持 **Antigravity / Claude Code / Cursor / Codex**）：

```bash
# 示例：安装到项目工作区 .agents/skills/ 目录（或 ~/.claude/skills/）
mkdir -p .agents/skills
git clone https://github.com/easyeda/easyeda-cli-skill.git .agents/skills/easyeda-cli
git clone https://github.com/Kendery/suny-jlceda-pro.git .agents/skills/suny-jlceda-pro
```

### 2. 日常调用方式
安装后无需手动拼长提示词，直接向 AI 发出自然语言指令即可自动联动 `easyeda-cli` + `suny-jlceda-pro`：
- **画原理图**：`使用 suny-jlceda-pro 技能，结合我目录里的需求文档和库存表，先做方案规划和关键参数计算，再画原理图。`
- **打磨/审核原理图**：`按 suny-jlceda-pro 规范重构连续主干走线、跑 ERC 门禁，并启动独立审核排查 P0/P1 风险。`
- **做 PCB 预布局与 DFM**：`按 suny-jlceda-pro 进行 4 层板分区规划，先生成 HTML 预布局图确认净空与碰撞，再转嘉立创 PCB。`
- **体检现有/开源板子（只读审计）**：`用 suny-jlceda-pro 只读分析我当前打开的原理图与 PCB（或这包 Gerber/BOM/CPL），输出 P0/P1/P2 风险与降本报告，先不要修改原工程。`

### 3. 脚本命令行速查

```bash
# 1. 计算 10A 外层 1oz 走线宽与 0.3mm 过孔并联数
python3 scripts/hw_calc.py trace --current 10 --temp-rise 10 --oz 1
python3 scripts/hw_calc.py via --current 10 --drill-mm 0.3

# 2. 校验 100kHz MOS 栅极电阻热降额
python3 scripts/hw_calc.py gate --qg-nc 105 --vdd 12 --fsw-khz 100 --r-ext 5.1 --r-rated-w 0.25

# 3. 精确计算 NTC 比较器迟滞窗口与 IPC-2221 电气间隙/爬电距离
python3 scripts/hw_calc.py ntc-hys --r-ref-top 20000 --r-ref-bot 4700 --r-ser 4700 --r-hys 196000
python3 scripts/hw_calc.py creepage --voltage 325

# 4. 校验 ERC 与 Protel2 网表（0 错误 / 0 单引脚网络）
python3 scripts/verify_netlist_erc.py step5a_result.json --check-nets +24V_BUS,GND,AGND

# 5. 自动拆分本地库存 vs 立创商城采购清单
python3 scripts/split_inventory_bom.py --bom BOM.csv --inventory 芯片汇总.xlsx --out 采购对照清单.md

# 6. 生成交互式 HTML PCB 预布局与自动碰撞报告
python3 scripts/pcb_prelayout_viewer.py --spec layout.json --out prelayout.html

# 7. 运行全部自动化单测 + 3 套 examples 端到端回归（零依赖，3 秒完成）
python3 tests/test_tools.py -v

# 8. 单独运行 Case 2 五类故障注入测试套件 & Case 3 工业四层参考板验证
python3 examples/case2_fault_injection_suite/run_fault_suite.py
python3 examples/case3_industrial_24v_thermal_ctrl/run_case3_verify.py --out-dir /tmp/case3_out

# 9. 一键端到端驱动嘉立创 EDA（支持 --reuse-gui 复用桌面半离线/在线会话）
python3 scripts/lceda_runner.py detect
python3 scripts/lceda_runner.py draw-sch --project-id <UUID> --spec examples/case1_typec_3v3_miniboard/sch_spec.json --verify-persistence
python3 scripts/lceda_runner.py export-verify --project-id <UUID> --out-dir ./out --prefix Case1
python3 scripts/lceda_runner.py apply-pcb --project-id <UUID> --spec examples/case1_typec_3v3_miniboard/pcb_layout.json --out-dir ./out --import-changes --clear-outline --clear-regions
python3 scripts/lceda_runner.py setup-pcb --reuse-gui --spec rules_4l.json
python3 scripts/lceda_runner.py polish-silkscreen --reuse-gui --spec layout_and_silk.json
python3 scripts/lceda_runner.py export-mfg --reuse-gui --out-dir ./mfg_out --prefix MyBoard

# 10. 存量/第三方原理图、PCB 与离线生产包严格只读深度体检（输出 JSON + Markdown P0/P1/P2 报告）
python3 scripts/lceda_runner.py audit-sch --netlist Project_Netlist.net --bom Project_BOM.csv --md-out sch_audit.md
python3 scripts/lceda_runner.py audit-pcb --reuse-gui --netlist Project_Netlist.net --md-out pcb_audit.md
python3 scripts/lceda_runner.py audit-mfg --gerber Board_Gerber.zip --bom Board_BOM.csv --cpl Board_CPL.csv --md-out mfg_audit.md
```

---

## 目标验收与评审复现

- 完整量化目标、正常/异常验收标准与多模型兼容性验证矩阵见：[`ACCEPTANCE.md`](./ACCEPTANCE.md)。
- 3 套开箱即用的脱敏测试案例（快速入门板 / 5 类故障注入拦截套件 / 工业四层参考板）见：[`examples/README.md`](./examples/README.md)。
- 跨厂商大模型同基准评测任务卡与机器采集报告见：[`benchmarks/multi_model_report.md`](./benchmarks/multi_model_report.md)。
- 本仓库按功能模块持续迭代提交（`M1` 规范与确定性工具箱 → `M2` 混合写盘引擎与 PCB 预布局回写 → `M3` 3 个可一键复现的脱敏测试案例 `examples/` → `M4` 多厂商大模型同基准评测 `benchmarks/` 与实操演示视频）。

## 参考与致谢

本技能的工程规范与审核清单综合了实际项目打磨经验以及以下优秀开源社区资源的设计理念：
- [`easyeda/easyeda-cli-skill`](https://github.com/easyeda/easyeda-cli-skill)（嘉立创 EDA 专业版官方 CLI 驱动规范）
- [`azonenberg/pcb-checklist`](https://github.com/azonenberg/pcb-checklist)（工业级 Schematic & Layout Sign-off 清单）
- 行业权威开源硬件与原厂应用指南设计哲学：VESC / ODrive（大功率驱动与 Kelvin 采样）、TI / ADI（开关电源 Hot Loop 布局）、Henry Ott & Rick Hartley（统一地平面与双地层 4 层低 EMI 叠层）、ST `AN4488`（MCU 硬件基线）、IPC-2221B（载流与电气间隙标准）及嘉立创 2/4 层 DFM 工艺规范

## License

[MIT License](./LICENSE)
