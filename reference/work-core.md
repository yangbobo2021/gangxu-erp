<!-- SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com> -->
# 接入一项内部协作

基于 [DR-006](../specs/decisions/006-work-core.md)。公开的纯判断入口在 `core.work`，只依赖标准库。独立复验用 `.venv/bin/python -S -m unittest acceptance.test_work_core`。

- 业务提供有资格的人员标识集合。先应用企业强制要求，再把本票明确选择或已确认的偏好交给 `choose`。缺条件或互相冲突时传 unknown，空结果需当前主责核对。
- 归属模块给出不可混用的效果名与可查证的版本化对象键。全部必交用 `Bounds.all(effect, refs)`，择一用 `Bounds(effect, frozenset(refs), frozenset(), exactly_one=True)`。预览和执行同验 permits。经业务核准的有效贡献才能传给 complete。单个贡献成立不等于整件事完成。
- 从当前事务记录组装 `Assignment(owner, pending, state, due)`。邀请前后为 offered、accepted，只有被邀人能接。接受后只有实际负责人能交回。move 接收事件、执行人、当前主责、业务时间以及资格和完成证明，返回新状态。拒接 decline、退回 release、主责收回 recall 都回到具名主责。到期或撤权时不允许推进，可由有权人收回。不存第二套状态。
- 应用服务在预览和执行时分别核机构、身份、来源、期限、工作和人工版本。提交时锁定相关记录，同事务写入业务、回执和事件，重读结果。禁止把模型提供的对象、人员、完成标志或说明直接当作已核证据。
