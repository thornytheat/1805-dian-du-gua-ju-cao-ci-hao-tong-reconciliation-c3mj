# 深度登记 · AI/ML

## 功能模块

| 模块 ID | 职责 | 算法与约束 | 核心实现 | 独立测试 |
| --- | --- | --- | --- | --- |
| M1 | rack_slip · 单据规范校验、同版冲突隔离和来源对账 | 挂具领铜工单 | `src/platecell/rack_slip/service.py` | `tests/test_rack_slip.py` |
| M2 | tank_chronicle · 按收件与标签成熟时点分别回放三套时间窗 | 挂具领铜工单 | `src/platecell/tank_chronicle/service.py` | `tests/test_tank_chronicle.py` |
| M3 | copper_signals · 按工艺派生指标、锁定训练窗口尺度和异常边界 | 挂具领铜工单 | `src/platecell/copper_signals/service.py` | `tests/test_copper_signals.py` |
| M4 | dose_tree · 训练主模型、逐单推断并留存可追溯参数 | 挂具领铜工单 | `src/platecell/dose_tree/service.py` | `tests/test_dose_tree.py` |
| M5 | bath_backtest · 使用独立校准与留出窗，报告区间覆盖和历史基线 | 挂具领铜工单 | `src/platecell/bath_backtest/service.py` | `tests/test_bath_backtest.py` |
| M6 | bath_shift · 按历史分桶和工位构成报告分布变化 | 挂具领铜工单 | `src/platecell/bath_shift/service.py` | `tests/test_bath_shift.py` |
| M7 | anode_issue · 按多条状态约束和可用容量形成处置单 | 挂具领铜工单 | `src/platecell/anode_issue/service.py` | `tests/test_anode_issue.py` |
| M8 | plating_issuebook · 原子签发、并发拦截和 CSV 守恒导出 | 挂具领铜工单 | `src/platecell/plating_issuebook/service.py` | `tests/test_plating_issuebook.py` |

## 陷阱登记

| TRAP | 输入情况 | 设计 | 实现 | 测试锚点 |
| --- | --- | --- | --- | --- |
| TRAP-14 | 同修订版本冲突 | 显式边界验证与可定位回执 | `src/platecell/rack_slip/service.py` | `tests/test_rack_slip.py::test_revision_collision_quarantines_both` |
| TRAP-19 | 异常证据优先于容量条件 | 显式边界验证与可定位回执 | `src/platecell/anode_issue/service.py` | `tests/test_anode_issue.py::test_rule_order_is_explicit_when_failures_overlap` |
| TRAP-23 | 迟到记录只有收件后才可见 | 显式边界验证与可定位回执 | `src/platecell/tank_chronicle/service.py` | `tests/test_tank_chronicle.py::test_event_and_receipt_must_both_be_visible` |
| TRAP-24 | 分配总量与剩余容量守恒 | 显式边界验证与可定位回执 | `src/platecell/anode_issue/service.py` | `tests/test_anode_issue.py::test_default_reservation_reconciles` |
| TRAP-32 | 恒定观测列稳健缩放 | 显式边界验证与可定位回执 | `src/platecell/copper_signals/service.py` | `tests/test_copper_signals.py::test_zero_spread_is_well_defined` |
| TRAP-42 | 未来修订隔离 | 显式边界验证与可定位回执 | `src/platecell/tank_chronicle/service.py` | `tests/test_tank_chronicle.py::test_future_correction_cannot_reach_training` |
| TRAP-43 | 空正例平均精确率 | 显式边界验证与可定位回执 | `src/platecell/bath_backtest/service.py` | `tests/test_bath_backtest.py::test_class_prior_never_explodes` |
| TRAP-44 | 分布外警戒转人工 | 显式边界验证与可定位回执 | `src/platecell/copper_signals/service.py` | `tests/test_copper_signals.py::test_ood_can_veto_a_high_point_forecast` |
| TRAP-53 | 逐笔与批量推断一致 | 显式边界验证与可定位回执 | `src/platecell/dose_tree/service.py` | `tests/test_dose_tree.py::test_batch_and_singleton_agree` |
| TRAP-54 | 上游变化更新预览指纹 | 显式边界验证与可定位回执 | `src/platecell/plating_issuebook/service.py` | `tests/test_plating_issuebook.py::test_changed_input_rejects_old_preview` |

## 对账与不变量规则

- 可发铜料千克 = 已预留量 + 剩余量。
- 预览绑定输入数据、建模结果和容量参数。签发凭当前版本比较并返回可回放快照。
- 原始交付数量等于接收笔数和隔离笔数之和。
