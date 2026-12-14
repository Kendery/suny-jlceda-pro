# SunY JLCEDA Pro 可复现端到端测试案例集（`examples/`）

本目录提供 **3 套由浅入深、完全脱敏、第三方可直接运行复现** 的标准测试案例（涵盖正常流程 `N-01 ~ N-03` 与 5 类异常故障注入 `E-01 ~ E-05`），直接对应 [`ACCEPTANCE.md`](../ACCEPTANCE.md) 中的 **G5 验收目标**。

---

## 一、案例总览

| 案例目录 | 定位与覆盖目标 | 是否需嘉立创客户端 | 一键运行命令（仓库根目录执行） | 预期结果 |
| :--- | :--- | :---: | :--- | :--- |
| [**Case 1：`case1_typec_3v3_miniboard/`**](./case1_typec_3v3_miniboard/README.md) | **快速入门端到端闭环**（USB-C 5V→3.3V LDO + ESD，12 器件，50×35mm；含 `V4.1.128` 实机 PNG/BOM/网表/HTML 产物） | 离线可验门禁；在线可全自动重跑 | `python3 scripts/verify_netlist_erc.py examples/case1_typec_3v3_miniboard/expected/erc_netlist.json --check-nets USB_VBUS,+3.3V,GND,USB_DP,USB_DN` | 退出码 `0`；`0 ERC / 0 单引脚 / 0 碰撞` |
| [**Case 2：`case2_fault_injection_suite/`**](./case2_fault_injection_suite/README.md) | **5 类异常故障注入与自动拦截套件**（`E-01` 栅极过载、`E-02` NTC 迟滞偏置、`E-03` 悬浮/单引脚、`E-04` PCB 四类碰撞+CLI 阻断、`E-05` 云持久化架构审计） | 无需客户端（零依赖） | `python3 examples/case2_fault_injection_suite/run_fault_suite.py` | 退出码 `0`；`ALL 5/5 FAULT-INJECTION SCENARIOS VERIFIED` |
| [**Case 3：`case3_industrial_24v_thermal_ctrl/`**](./case3_industrial_24v_thermal_ctrl/README.md) | **工业级 24V 四层温控与隔离 RS-485 参考板**（8 项确定性计算 + 本地库存/立创采购拆分 + 4L `100×80mm` 29 器件与 `4mm` 隔离槽 0 碰撞预布局） | 离线全流程；在线可直写 PCB | `python3 examples/case3_industrial_24v_thermal_ctrl/run_case3_verify.py --out-dir /tmp/case3_out` | 退出码 `0`；3 阶段全通过，`29 components, 0 issues` |

---

## 二、一条命令跑完全部测试与案例回归

仓库内置的自动化单元测试套件已集成全部工具单测与上述 3 套 `examples/` 离线端到端回归：

```bash
python3 tests/test_tools.py -v
```
