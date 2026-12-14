# 多厂商大模型同基准验证报告（Multi-Model Benchmark Report）

> 对应 [`ACCEPTANCE.md`](../ACCEPTANCE.md) 中 **G6 / N-03**。  
> **严格统计口径**：所有参测模型均基于统一标准任务卡 [`benchmark_prompts.md`](./benchmark_prompts.md)（`T1` ~ `T4`）及同一代码版本运行；**仅统计已实际跑通并落盘机器证据的厂商，绝不虚标未测厂商**。

---

## 一、实测通过厂商总表（Verified Vendors）

| 厂商 | 模型名称及版本 | 宿主平台 | 测试代码版本 | T1（计算/拦截） | T2（异常门禁） | T3（工业 4L 板） | T4（嘉立创真机闭环） | 原始证据日志 |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **Google** | **Gemini (Antigravity Runtime)** | Google Antigravity | `09c4efe` | ✅ PASS | ✅ PASS | ✅ PASS | ✅ PASS (`LCEDA-Pro V4.1.128`) | [`google_gemini_antigravity.json`](./runs/google_gemini_antigravity.json) |

---

## 二、待扩展交叉验证厂商队列（Same Version & Same Prompt Pack）

> 以下厂商已规划使用同一份 [`benchmark_prompts.md`](./benchmark_prompts.md) 与 `benchmarks/run_baseline_capture.py` 在截止日期（`2027-02-12`）前完成交叉验证，实测通过后将逐一移入上表并公开 JSON 日志：

| 计划厂商 | 拟测模型（示例） | 拟用宿主平台 | 当前状态 |
| :--- | :--- | :--- | :---: |
| **DeepSeek（深度求索）** | DeepSeek-V3.2 / DeepSeek-R1 | Claude Code / Cursor / Trae | 📅 待实测 |
| **Alibaba（阿里云千问）** | Qwen3-Coder / Qwen-Max | Cursor / OpenCode / 嘉立创 Agent | 📅 待实测 |
| **Anthropic** | Claude Sonnet 4 / Opus 4 | Claude Code | 📅 待实测 |
| **OpenAI** | GPT-4.1 / GPT-5 / o3 | Codex CLI / Cursor | 📅 待实测 |
| **Moonshot（月之暗面）** | Kimi-K2 | OpenCode / Cursor | 📅 待实测 |

---

## 三、Google Gemini（Antigravity）实测详情与工程观察

- **运行环境**：macOS (`arm64`) / Python `3.9` / 嘉立创 EDA 专业版 `V4.1.128`（`ONLINE` 云端模式 + CLI Bridge）
- **T1 + T2（Case 2 五类故障注入）**：
  - 全量 `E-01` ~ `E-05` 自动化拦截验证 `5/5 PASS`（`0.199s`），`lceda_runner.py apply-pcb` 成功阻断含 4 类几何碰撞的坏布局，杜绝把错误坐标写入嘉立创 PCB。
- **T3（Case 3 工业 24V 四层参考板）**：
  - 8 项确定性工程计算、`23 行/33 颗` BOM 本地出库（`9 种/18 颗`）vs 立创采购（`14 种/15 颗`）自动拆分、以及 4 层 `100×80mm`（29 器件 + `4mm` RS-485 隔离槽）HTML 预布局全部一次通过（`0.213s`，`0 issues`）。
- **T4（Case 1 真机全自动闭环）**：
  - `detect` → `create-project` → `draw-sch --verify-persistence` → `export-verify` → `apply-pcb` 全自动跑通：
  - 原理图混合写盘 `12 器件 + 67 段导线`，重开全新无头会话验证留存 `17 元件(含5网络旗标) + 22 合并导线组 + 2 分框 + 5 标注`（**100% 云端持久化**）；
  - 原生 ERC `0` 违例，Protel2 网表 `8` 网络、`0` 单引脚网络，导出高清 [`01_Main.png`](../examples/case1_typec_3v3_miniboard/expected/01_Main.png)；
  - 原生 PCB 成功写入板框（`Layer 11`）、`4/4` M3 安装孔与圆形禁布区、`3/3` SMT Mark 点、`1/1` 禁布区、`12/12` 器件预摆放坐标（`componentsMissing: []`），幂等复跑无重复焊盘，DRC 仅剩 `["Connection Error"]`（布线前飞线，**0 净空/碰撞违规**），无头会话均在 `finally` 自动销毁无残留。
- **跨模型适配关键设计结论**：
  - 本技能将容易导致不同模型发挥不稳定的高风险环节（复杂公式计算、极性/引脚坐标、导线防斜线投影、ERC/单引脚门禁、PCB 几何碰撞校验、v4.1.x 云持久化保存与重开校验）**全部下沉到了零依赖 Python + 声明式 JS 引擎中**，因此不论上层接入哪家大模型厂商，只要能读懂 `SKILL.md` 并调用命令行脚本，即可稳定复现同等工程精度。
