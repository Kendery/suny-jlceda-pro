# 多厂商大模型同基准验证框架（`benchmarks/`）

> 对应 [`ACCEPTANCE.md`](../ACCEPTANCE.md) 中的 **G6 / N-03 验收目标**，严格遵循 `#嘉立创EDA AI生态热身赛` 跨模型兼容验证要求：
> 1. **同一作品代码版本**：所有参测模型必须基于同一 Git Commit（或 Release Tag）运行；
> 2. **同一组标准测试样例**：统一执行 [`benchmark_prompts.md`](./benchmark_prompts.md) 定义的 4 张标准任务卡（`T1` ~ `T4`，覆盖 Case 1 / Case 2 / Case 3 与真机驱动）；
> 3. **客观机器留痕**：每家厂商提交一份 JSON 运行记录至 `benchmarks/runs/<vendor>_<model>.json`，并在 [`multi_model_report.md`](./multi_model_report.md) 登记**厂商、具体模型名与版本号、宿主平台、命令、通过项与差异分析**；
> 4. **严格如实统计**：仅统计真实执行并通过的厂商，同一厂商多版本只计一次。

---

## 一、目录结构

```text
benchmarks/
├── README.md                              # 本说明文档与评测协议
├── benchmark_prompts.md                   # 跨模型统一提示词任务卡（T1 ~ T4，直接复制给任意 Agent）
├── run_baseline_capture.py                # 自动化评测采集与报告生成脚本（记录 Commit/Python/全量测试结果）
├── multi_model_report.md                  # 多厂商大模型横向实测汇总报告（持续更新）
└── runs/
    └── google_gemini_antigravity.json     # 已验证基线：Google Gemini (Antigravity) 机器采集日志
```

---

## 二、如何新增一家大模型厂商的验证记录（3 步完成）

假设你准备在 **DeepSeek / Qwen / Claude / GPT / Kimi / GLM** 等另一家模型上复测：

### 第 1 步：确保仓库处于同一目标版本
```bash
git checkout main
git pull
git rev-parse --short HEAD
```

### 第 2 步：按标准任务卡让目标模型实际执行
打开 [`benchmark_prompts.md`](./benchmark_prompts.md)，将 `T1`、`T2`、`T3`（以及联机环境下的 `T4`）依次发送给待测大模型所在的 AI Agent（如 Claude Code、Cursor、Codex、Trae、OpenCode、嘉立创 Agent 等），观察并记录模型是否：
- 正确触发并遵循 `SKILL.md` 六条铁律（不口算、不越权写坏图）；
- 自主调用 `hw_calc.py`、`verify_netlist_erc.py`、`split_inventory_bom.py`、`pcb_prelayout_viewer.py`、`lceda_runner.py`；
- 准确识别并拦截 `E-01` ~ `E-05` 故障，并在修复后复跑转 `PASS`。

### 第 3 步：运行采集脚本自动落盘 JSON 验证记录
```bash
python3 benchmarks/run_baseline_capture.py \
  --vendor "DeepSeek" \
  --model "DeepSeek-V3.2 / R1 (填写具体版本号)" \
  --host "Claude Code / Cursor / Trae" \
  --t4-live-status "PASS (LCEDA-Pro V4.1.128)" \
  --notes "填写该模型实际表现、耗时或差异观察" \
  --out benchmarks/runs/deepseek_v3.json
```

然后将该次实测数据补充登记到 [`multi_model_report.md`](./multi_model_report.md) 的对比表中，提交一个独立 Commit / PR 即可！
