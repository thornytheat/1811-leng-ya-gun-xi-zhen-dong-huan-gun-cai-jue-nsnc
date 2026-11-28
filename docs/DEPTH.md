# 深度登记 · AI/ML

## 功能模块

| 模块 ID | 职责 | 算法与约束 | 核心实现 | 独立测试 |
| --- | --- | --- | --- | --- |
| M1 | roll_signal · 单据规范校验、同版冲突隔离和来源对账 | 辊系换辊单 | `src/millbearing/roll_signal/service.py` | `tests/test_roll_signal.py` |
| M2 | bearing_history · 按收件与标签成熟时点分别回放三套时间窗 | 辊系换辊单 | `src/millbearing/bearing_history/service.py` | `tests/test_bearing_history.py` |
| M3 | strip_features · 按工艺派生指标、锁定训练窗口尺度和异常边界 | 辊系换辊单 | `src/millbearing/strip_features/service.py` | `tests/test_strip_features.py` |
| M4 | vibration_lda · 训练主模型、逐单推断并留存可追溯参数 | 辊系换辊单 | `src/millbearing/vibration_lda/service.py` | `tests/test_vibration_lda.py` |
| M5 | roll_validation · 使用独立校准与留出窗，报告区间覆盖和历史基线 | 辊系换辊单 | `src/millbearing/roll_validation/service.py` | `tests/test_roll_validation.py` |
| M6 | stand_drift · 按历史分桶和工位构成报告分布变化 | 辊系换辊单 | `src/millbearing/stand_drift/service.py` | `tests/test_stand_drift.py` |
| M7 | roll_crew · 按多条状态约束和可用容量形成处置单 | 辊系换辊单 | `src/millbearing/roll_crew/service.py` | `tests/test_roll_crew.py` |
| M8 | maintenance_permit · 原子签发、并发拦截和 CSV 守恒导出 | 辊系换辊单 | `src/millbearing/maintenance_permit/service.py` | `tests/test_maintenance_permit.py` |

## 陷阱登记

| TRAP | 输入情况 | 设计 | 实现 | 测试锚点 |
| --- | --- | --- | --- | --- |
| TRAP-14 | 同修订版本冲突 | 显式边界验证与可定位回执 | `src/millbearing/roll_signal/service.py` | `tests/test_roll_signal.py::test_revision_collision_quarantines_both` |
| TRAP-19 | 异常证据优先于容量条件 | 显式边界验证与可定位回执 | `src/millbearing/roll_crew/service.py` | `tests/test_roll_crew.py::test_rule_order_is_explicit_when_failures_overlap` |
| TRAP-23 | 迟到记录只有收件后才可见 | 显式边界验证与可定位回执 | `src/millbearing/bearing_history/service.py` | `tests/test_bearing_history.py::test_event_and_receipt_must_both_be_visible` |
| TRAP-24 | 分配总量与剩余容量守恒 | 显式边界验证与可定位回执 | `src/millbearing/roll_crew/service.py` | `tests/test_roll_crew.py::test_default_reservation_reconciles` |
| TRAP-32 | 恒定观测列稳健缩放 | 显式边界验证与可定位回执 | `src/millbearing/strip_features/service.py` | `tests/test_strip_features.py::test_zero_spread_is_well_defined` |
| TRAP-42 | 未来修订隔离 | 显式边界验证与可定位回执 | `src/millbearing/bearing_history/service.py` | `tests/test_bearing_history.py::test_future_correction_cannot_reach_training` |
| TRAP-43 | 空正例平均精确率 | 显式边界验证与可定位回执 | `src/millbearing/roll_validation/service.py` | `tests/test_roll_validation.py::test_class_prior_never_explodes` |
| TRAP-44 | 分布外警戒转人工 | 显式边界验证与可定位回执 | `src/millbearing/strip_features/service.py` | `tests/test_strip_features.py::test_ood_can_veto_a_high_point_forecast` |
| TRAP-53 | 逐笔与批量推断一致 | 显式边界验证与可定位回执 | `src/millbearing/vibration_lda/service.py` | `tests/test_vibration_lda.py::test_batch_and_singleton_agree` |
| TRAP-54 | 上游变化更新预览指纹 | 显式边界验证与可定位回执 | `src/millbearing/maintenance_permit/service.py` | `tests/test_maintenance_permit.py::test_changed_input_rejects_old_preview` |

## 对账与不变量规则

- 维修工位分钟 = 已预留量 + 剩余量。
- 预览绑定输入数据、建模结果和容量参数。签发凭当前版本比较并返回可回放快照。
- 原始交付数量等于接收笔数和隔离笔数之和。
