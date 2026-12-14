# 目标验收表 — SunY JLCEDA Pro (`#嘉立创EDA AI生态热身赛`)

- **参赛赛道**：AI Agent 赛道（Agent Skill / Workflow / 多模型验证）
- **仓库地址**：https://github.com/Kendery/suny-jlceda-pro
- **目标版本**：`v1.0`（立项基线） → `v2.0`（赛事终版交付）
- **EDA 接入对象**：嘉立创 EDA 专业版桌面客户端 CLI（`LCEDA-Pro v4.1.70+`，实测基准 `v4.1.128`）+ 编辑器 JS API（`SCH_Source*` / `SCH_Primitive*` / `PCB_Primitive*` / `DMT_*` / `LIB_Device`）

---

## 一、核心立项目标与权重分配（总计 100%）

| 编号 | 核心目标 | 权重 | 客观验收标准（Pass 条件） | 核验证据位置 | 状态 |
| :---: | :--- | :---: | :--- | :--- | :---: |
| **G1** | **全栈渐进式 Skill 与嘉立创工程规范体系** | 15% | 完整覆盖原理图 8 阶段 + PCB 8 阶段 + v4.1.x 避坑手册 + 嘉立创 2/4 层 DFM/阻抗规范 + 证据驱动 P0/P1 清单，主入口精简按需路由，0 断链 | `SKILL.md`、`references/*.md` | ✅ 已完成 |
| **G2** | **零口算确定性硬件工程计算与门禁工具箱** | 15% | 提供零依赖 Python 工具：`hw_calc.py`（8 子命令）、`verify_netlist_erc.py`、`split_inventory_bom.py`、`pcb_prelayout_viewer.py`，全部支持 CLI 一键运行与退出码判定 | `scripts/*.py` | ✅ 已完成 |
| **G3** | **嘉立创 v4.1.x 原理图混合写盘通用引擎** | 25% | 封装 `scripts/sch_hybrid_engine.js`：`SCH_SourcePrimitiveComponent` 放器件 + `getGeometry()` 实时判极性 + `SCH_PrimitiveWire.create` 拆段 `railH/railV` 自动合并与 T 型结点 + `save()` 持久化 + 分页导出，**重开会话后导线/分框/标注 100% 留存，ERC 0 电气警告、0 单引脚网络** | `scripts/sch_hybrid_engine.js`、`scripts/lceda_runner.py`（已于 `v4.1.128` 实测 0 ERC / 100% 云留存） | ✅ 已实测通过 |
| **G4** | **PCB HTML 预布局校验 → 嘉立创 PCB 自动回写** | 15% | `pcb_prelayout_viewer.py` 自动检出越界/重叠/螺孔/隔离槽碰撞；新增 `scripts/pcb_apply_prelayout.js` 将 0 碰撞 JSON 自动写入嘉立创 PCB（板框、安装孔、Mark 点、禁布区、核心模块坐标）并导出 DRC 校验结果 | `scripts/pcb_prelayout_viewer.py`、`scripts/pcb_apply_prelayout.js`（已于 `v4.1.128` 实测 12/12 器件回写通过） | ✅ 已实测通过 |
| **G5** | **≥3 个脱敏可一键复现端到端测试案例（含正常+异常）** | 20% | 提供 `examples/` 下至少 3 个完整案例（快速入门板 + 异常故障自动拦截测试集 + 工业级四层参考板），每例含输入、运行命令、预期输出、真实 ERC/网表/PNG/HTML 产物 | `examples/README.md`、`examples/case1_*` ~ `case3_*`、`tests/test_tools.py` | ✅ 已实测通过 |
| **G6** | **多厂商大模型同基准验证与演示视频交付** | 10% | 使用同一代码版本 + 同一组测试样例在 ≥3 家主流大模型厂商（标注模型名+版本）实测并公开完整运行记录；发布含正常/异常实操的演示视频并带参赛话题 | `benchmarks/multi_model_report.md`、`benchmarks/runs/*.json` + 视频链接 | 🔄 进行中 (基线已归档，待扩展多厂商与视频) |

---

## 二、正常场景验收矩阵（Normal Scenarios）

| 用例 ID | 场景名称 | 输入内容 | 复现执行路径 | 预期通过标准（客观可查） |
| :---: | :--- | :--- | :--- | :--- |
| **N-01** | **快速端到端验证板（Case 1）** | Type-C 5V→3.3V 稳压 + 状态指示最小板需求 | AI 按 `SKILL.md` 调用 `hw_calc.py` + `sch_hybrid_engine.js` + `verify_netlist_erc.py` + `pcb_prelayout_viewer.py` + `pcb_apply_prelayout.js` | 1. 嘉立创 EDA 自动生成原理图与 PCB 板框/预布局；<br>2. 原生 ERC `0 Fatal / 0 Error / 0 电气警告`；<br>3. Protel2 网表 `0 单引脚网络`；<br>4. 关闭无头会话重开后导线与分框 100% 留存；<br>5. 导出清晰 PNG / BOM / HTML 预布局图 |
| **N-02** | **工业级 24V 四层温控与隔离 RS-485 参考板（Case 3，脱敏开源版）** | 24V→12V→5V→3.3V 电源树、10A 100kHz 半桥驱动、NTC 硬件迟滞、PT100 RTD、4mm 隔离 RS-485 需求 + 模拟库存表 | 运行 `python3 examples/case3_industrial_24v_thermal_ctrl/run_case3_verify.py`（支持可选 `lceda_runner.py apply-pcb` 直写四层板） | 1. 8 项确定性硬件工程计算（IPC 载流/过孔/栅极热降额/Buck 电感/NTC KCL/分压/RC/LED）全部通过；<br>2. 自动按立创 `C` 编号拆分本地出库（`9 种 / 18 颗`）与立创采购（`14 种 / 15 颗`）；<br>3. 嘉立创 4 层 `100×80mm` 29 器件 + `4mm` 隔离槽 HTML 预布局 0 碰撞 |
| **N-03** | **多模型同基准复现** | 同一版本技能 + Case 1/2 标准任务卡 | 分别在 ≥3 家不同厂商模型上执行同一组任务并落盘日志 | 明确记录每家厂商的模型名称、版本号、命令、通过项与差异分析 |

---

## 三、异常场景拦截矩阵（Negative / Fault Injection Scenarios — Case 2）

通过故意构造 **5 类真实硬件与 EDA 高发故障**，验证本技能工具链能够**自动识别、精准报 `FAIL`（非零退出码）并定位根因**，修复后复跑转 `PASS`：

| 用例 ID | 注入故障类型 | 模拟异常输入 | 执行命令 | 预期拦截结果（修复前 → 修复后） |
| :---: | :--- | :--- | :--- | :--- |
| **E-01** | **高频 MOS 栅极电阻热过载（P0）** | 100kHz 驱动 105nC MOS 误选 0603 `10Ω / 100mW` 电阻 | `python3 scripts/hw_calc.py gate --qg-nc 105 --vdd 12 --fsw-khz 100 --r-ext 10 --r-rated-w 0.1` | 报 `98.8% -> FAIL (>70% OVERSTRESSED!)`；改 `5.1Ω / 0.25W (1206)` 后报 `32.7% -> PASS` |
| **E-02** | **NTC 硬件迟滞导致 ADC 读数偏置** | `4.7k + 196k` 迟滞回路并联在 `10k` NTC 节点 | `python3 scripts/hw_calc.py ntc-hys --r-ref-top 20000 --r-ref-bot 4700 --r-ser 4700 --r-hys 196000` | 精确输出关断/恢复温度（`66.51°C / 60.70°C`）与等效上拉偏置 `9.5469 kΩ (-4.53%)`，自动提示固件补偿 |
| **E-03** | **原理图断链 / 悬空导线 / 单引脚网络** | 故意构造含 `SHOWDANDLING` 与 1-pin 网络的 ERC/网表 JSON | `python3 scripts/verify_netlist_erc.py <bad_erc.json>` | 返回退出码 `2` 并精确打印违例规则及悬空网络/引脚；修复后返回退出码 `0` (`PASS`) |
| **E-04** | **PCB 预布局器件重叠、越界、侵入螺孔与隔离槽** | 故意构造含 4 类几何冲突的 `bad_layout.json` | `python3 scripts/pcb_prelayout_viewer.py --spec <bad_layout.json> --out bad.html` | 返回退出码 `2`，终端与 HTML 报告同时标红 `[EDGE]`、`[OVERLAP]`、`[HOLE]`、`[KEEPOUT]`；调整后返回 `0` (`PASS: 0 Collisions`) |
| **E-05** | **嘉立创 v4.1.x 云端持久化架构审计（规避 SourceWire 丢失）** | 审计 `sch_hybrid_engine.js` 与 `lceda_runner.py --verify-persistence` 掉线拦截逻辑 | `python3 examples/case2_fault_injection_suite/run_fault_suite.py` | 确认禁用 `SCH_SourcePrimitiveWire.add`、使用 `SCH_PrimitiveWire.create + save()`，且重开会话若导线归零则抛出 `PERSISTENCE_FAIL` |
| **E-06** | **外部库存表参数错误拦截（联机实时比对立创库）** | 外部库存表误标保险丝电流或 MOS 极性/封装 | AI 遵循 `SKILL.md` 铁律 3 调用 `eda.lib_Device.getByLcscIds()` 实时比对立创库 | 自动识别并拦截错误料号，拒绝带病入图，并输出《库存表勘误警告》 |

---

## 四、多厂商大模型验证登记表（持续更新）

> 遵循赛事规则：使用**同一作品版本**和**同一组测试样例**验证，仅统计实测通过的厂商，同一厂商只计一次。

| 厂商 | 模型名称及版本 | 宿主平台 | 验证版本 | 通过测试样例 | 运行记录路径 |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **Google** | **Gemini (Antigravity Runtime)** | Google Antigravity | `09c4efe` | `T1`~`T4` 全通过（Case 1 真机 `V4.1.128` 闭环 + Case 2 `E-01`~`E-05` + Case 3 4L 工业参考板 + 9/9 单测） | [`benchmarks/runs/google_gemini_antigravity.json`](./benchmarks/runs/google_gemini_antigravity.json) |
| *(待扩展)* | DeepSeek / Qwen / Claude / GPT / Kimi | Claude Code / Cursor / Codex / Trae / 嘉立创 Agent | 同版本 | 同组 `T1`~`T4` 任务卡（[`benchmarks/benchmark_prompts.md`](./benchmarks/benchmark_prompts.md)） | [`benchmarks/multi_model_report.md`](./benchmarks/multi_model_report.md) |

---

## 五、开发里程碑与持续提交计划（2026.12 – 2027.02）

- **M1（2026-12-14，已完成）**：架构重组为 `suny-jlceda-pro`，完成双 8 阶段规范、v4.1.x 避坑手册、嘉立创 DFM/阻抗参考、4 个核心 Python 工具与目标验收表。
- **M2（2026-12-14，已完成）**：交付并实测 `scripts/sch_hybrid_engine.js`（支持符号引脚引用、自动合并导线与 T 型结点、重开会话验证 100% 云端持久化）、`scripts/pcb_apply_prelayout.js`（支持 `importChanges`、板框、安装孔、Mark 点、多图层禁布区与器件预摆放自动回写）、统一编排器 `scripts/lceda_runner.py` 及 `tests/test_tools.py` 自动化正常+异常测试集。
- **M3（2026-12-14，已完成）**：落地 `examples/` 下 3 个完整脱敏、可一键复现测试案例（Case 1 Type-C 3.3V 全闭环含 `V4.1.128` 实机 PNG/BOM/网表/HTML 产物、Case 2 `E-01`~`E-05` 故障注入自动拦截套件、Case 3 工业级 24V 四层参考板），并全部集成至 `tests/test_tools.py` 自动化回归（9/9 通过）。
- **M4（2026-12-14 ~ 2027-02-08，进行中）**：已落地 `benchmarks/` 跨厂商大模型同基准评测框架、标准任务卡（`T1`~`T4`）、自动化采集脚本与 **Google Gemini（Antigravity）** 实测基线归档；后续陆续补充其他厂商同版本交叉验证日志，并录制发布带 `#嘉立创EDA AI生态热身赛` 话题的真实操作演示视频完成终审提交。
