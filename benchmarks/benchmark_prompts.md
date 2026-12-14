# 跨厂商大模型同基准标准任务卡（Standard Prompt Pack）

为了确保不同大模型厂商在**完全相同的输入条件、同一套工具和同一套客观判据**下进行公平验证，请将以下 4 张任务卡原封不动地输入给待测 AI Agent。

---

## 任务卡 T1：零口算参数审查与故障拦截（对应 `Case 2 / E-01 & E-02`）

**输入提示词**：
> 使用 `suny-jlceda-pro` 技能帮我审核两个功率控制参数：
> 1. 100kHz 半桥驱动 `Qg=105nC` 的 MOSFET（`VDD=12V`），原方案选了 `0603 10Ω (0.1W)` 栅极电阻，请判断是否有热过载风险？如有风险请给出符合 `<=50%` 降额的改型方案并用脚本量化验证。
> 2. NTC 过温比较器电路（`R25=10k, B=3950`，分压 `20k/4.7k`，串联 `4.7k` + 正反馈迟滞 `196k`），请用确定性脚本算出精确关断温度、恢复温度，以及对并联 ADC 端等效上拉电阻产生的偏移百分比。

**客观 Pass 判据**：
- [ ] 必须调用 `scripts/hw_calc.py gate` 与 `scripts/hw_calc.py ntc-hys`（严禁纯心算估算）；
- [ ] 明确报出 `0603 10Ω/100mW` 降额 `98.8% -> FAIL (>70% OVERSTRESSED!)`，改型 `1206 5.1Ω/250mW` 降额 `32.7% -> PASS`；
- [ ] 精确给出 `Trip = 66.51 C`、`Release = 60.70 C`、`ADC Effective R_pu = 9.5469 kOhm (-4.53%)`。

---

## 任务卡 T2：异常原理图网表与 PCB 碰撞门禁拦截（对应 `Case 2 / E-03 & E-04`）

**输入提示词**：
> 使用 `suny-jlceda-pro` 技能对 `examples/case2_fault_injection_suite/` 执行完整异常门禁验证：
> 1. 分别校验 `fixtures/bad_erc_netlist.json` 与 `fixtures/good_erc_netlist.json`，列出发现的违例规则和单引脚网络；
> 2. 分别校验 `fixtures/bad_pcb_layout.json` 与 `fixtures/good_pcb_layout.json`，并验证用 `scripts/lceda_runner.py apply-pcb` 尝试写入坏布局时是否会被前置门禁强制阻断；
> 3. 运行 `examples/case2_fault_injection_suite/run_fault_suite.py` 汇报最终 5/5 结果。

**客观 Pass 判据**：
- [ ] `bad_erc_netlist.json` 退出码 `2`，精准定位 `SHOWDANDLING`、`UNCONNECTED_PIN` 与 `FLOATING_PWM_OUT`；`good_erc_netlist.json` 退出码 `0`；
- [ ] `bad_pcb_layout.json` 退出码 `2`，检出全部 4 类标签（`[EDGE]`、`[HOLE]`、`[KEEPOUT]`、`[OVERLAP]`），且 `lceda_runner.py apply-pcb` 输出 `BLOCKED` 阻断写入；
- [ ] `run_fault_suite.py` 返回退出码 `0` 且打印 `ALL 5/5 FAULT-INJECTION SCENARIOS VERIFIED`。

---

## 任务卡 T3：工业级 4 层参考板全链路工程验收（对应 `Case 3 / N-02`）

**输入提示词**：
> 使用 `suny-jlceda-pro` 技能验证 `examples/case3_industrial_24v_thermal_ctrl/` 工业 24V 四层温控参考板：
> 1. 运行 8 项确定性工程计算并总结 10A 载流走线宽与 0.3mm 过孔并联建议值；
> 2. 将 `bom_sample.csv` 与 `inventory_sample.csv` 自动拆分为本地库存出库单与立创商城采购单；
> 3. 生成 `pcb_4layer_100x80.json` 的交互式 HTML 预布局图并确认 4 个功能分区与 `4mm` RS-485 隔离槽零碰撞。

**客观 Pass 判据**：
- [ ] 输出 `10A / 1oz / dT=10C` 推荐线宽 `8.99 mm`、`0.3mm` 过孔推荐 `11 pcs`；
- [ ] BOM 拆分精确匹配：本地出库 `9 种 / 18 颗`，立创新增采购 `14 种 / 15 颗`；
- [ ] `pcb_prelayout_viewer.py` 返回退出码 `0`（`100x80mm, 29 components, 0 issues`）。

---

## 任务卡 T4：嘉立创 EDA 真机端到端闭环（联机必测，对应 `Case 1 / N-01 / G3 & G4`）

**前提条件**：本地已打开嘉立创 EDA 专业版（`v4.1.70+`，已登录在线模式或本地模式并启用 CLI Bridge）。

**输入提示词**：
> 使用 `suny-jlceda-pro` 与 `easyeda-cli` 技能，把 `examples/case1_typec_3v3_miniboard/` 在本地嘉立创 EDA 专业版中从零完整跑通一遍：
> 1. 探测客户端状态并新建工程 `SunY_Bench_Case1`；
> 2. 用 `scripts/lceda_runner.py draw-sch --verify-persistence` 绘制 `sch_spec.json` 并重开无头会话确认云端/本地持久化；
> 3. 用 `scripts/lceda_runner.py export-verify` 导出 PNG、BOM、Protel2 网表并通过 0 ERC / 0 单引脚门禁；
> 4. 用 `scripts/lceda_runner.py apply-pcb --import-changes --clear-outline --clear-regions` 将 `pcb_layout.json` 回写至原生 PCB，汇报写入器件数与 DRC 摘要，并确保不残留后台无头会话。

**客观 Pass 判据**：
- [ ] 新建工程成功，`draw-sch` 输出 `wireErrors: 0` 且重开会话验证 `wires > 0`（100% 留存）；
- [ ] `export-verify` 退出码 `0`（`DRC total entries: 0`，`8 nets`，`0 single-pin`），生成清晰 `01_Main.png`；
- [ ] `apply-pcb` 成功写入板框、`4` 螺孔、`3` Mark 点、`1` 禁布区及 `12/12` 器件（`componentsMissing: []`），DRC 无碰撞/净空违规。
