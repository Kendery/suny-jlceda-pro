# Case 2：异常故障注入与自动拦截测试套件（`E-01` ~ `E-05`）

> 对应验收目标：`ACCEPTANCE.md` 中 **E-01 ~ E-05 / G2 / G5**。  
> 专为评审和 CI 验证设计：无需安装嘉立创 EDA 客户端，一条命令自动完成 **5 类真实硬件工程典型故障注入 → 门禁精准拦截（返回非零退出码 / 明确告警）→ 修复后复检通过（退出码 `0`）** 的全流程验证。

---

## 一、一键运行

在仓库根目录（`suny-jlceda-pro/`）下执行：

```bash
python3 examples/case2_fault_injection_suite/run_fault_suite.py
```

---

## 二、覆盖的 5 类故障注入与预期表现

| 编号 | 注入的真实硬件/EDA 故障 | 门禁拦截行为（修复前） | 修复后复检结果 |
| :---: | :--- | :--- | :--- |
| **E-01** | `100kHz / Qg=105nC` 驱动路径误用 `0603 10Ω (0.1W)` 栅极电阻 | `hw_calc.py gate` 计算总驱动功耗 `126mW`、`R_ext` 承担 `98.8mW / 100mW`（降额 `98.8%`），输出 **`FAIL (>70% OVERSTRESSED!)`** | 换用 `1206 5.1Ω (0.25W)` 后降额 `32.7%`，输出 **`PASS (<=50% derating)`** |
| **E-02** | NTC 硬件比较器迟滞网络直觉估算 + 忽略 ADC 端 `R_pu` 并联效应 | `hw_calc.py ntc-hys` 用精确 KCL 节点方程给出真实保护/恢复温点与并联等效电阻，杜绝温点飘移 | 精确输出 **`Trip 66.51 C / Release 60.70 C`** 与 **`R_pu_eff = 9.5469 kOhm`** |
| **E-03** | 原理图注入 `SHOWDANDLING` 悬浮线段、`UNCONNECTED_PIN` 与单引脚网络 `FLOATING_PWM_OUT` | `verify_netlist_erc.py` 返回退出码 **`2`**，逐项打印错误规则与 `SINGLE-PIN: FLOATING_PWM_OUT` | 修复悬空引脚并重连后返回退出码 **`0`**，输出 `PASS: 0 fatal/error, 0 electrical warnings, 0 single-pin nets.` |
| **E-04** | PCB 预布局同时注入 4 类碰撞：`[EDGE]` 贴边、`[HOLE]` 撞螺孔、`[KEEPOUT]` 跨隔离槽、`[OVERLAP]` 器件重叠 | `pcb_prelayout_viewer.py` 返回退出码 **`2`** 并检出全部 4 类标签；`lceda_runner.py apply-pcb` **强制阻断写入嘉立创 PCB**（输出 `BLOCKED`） | 调整坐标后返回退出码 **`0`**，HTML 显示 `PASS: 0 Collisions` |
| **E-05** | 嘉立创 v4.1.x 在线模式 `SCH_SourcePrimitiveWire.add` 云端丢失导线陷阱 | 自动审计 `sch_hybrid_engine.js` 禁用 `SourceWire.add`、启用 `PrimitiveWire.create + save()`，并核验 `lceda_runner.py --verify-persistence` 重开会话掉线告警逻辑 | 静态架构不变量 + 重开会话校验全部 **`PASS`** |

---

## 三、单独运行某个夹具（可选）

如果想单独查看 `E-04` 故障注入的交互式红框碰撞 HTML 效果：

```bash
# 生成带 4 类红框碰撞告警的 HTML 预览（预期退出码 2）
python3 scripts/pcb_prelayout_viewer.py \
  --spec examples/case2_fault_injection_suite/fixtures/bad_pcb_layout.json \
  --out /tmp/e04_bad_collisions.html

# 生成修复后 0 碰撞的绿色 PASS HTML 预览（预期退出码 0）
python3 scripts/pcb_prelayout_viewer.py \
  --spec examples/case2_fault_injection_suite/fixtures/good_pcb_layout.json \
  --out /tmp/e04_good_clean.html
```
