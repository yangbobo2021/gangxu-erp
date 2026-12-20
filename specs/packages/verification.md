<!-- SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com> -->
# verification: 复验与交接

## 意图

让接手人能靠本次工作树和可复查的运行证据判断进度。

## 外部行为

### verification-1

当检查变更范围时，工具应对照指定基线列出提交与工作区全部实际改动，包含未跟踪、移动或删除的相关文件及可能影响的公开入口。

### verification-2

当选取复验项时，工具应保留基础检查和既有关键反例，按真实改动增加检查，在不确定时扩大范围。

### verification-3

当必要用例缺失、预期被替换或实际运行列表不完整时，合并检查应阻止沿用旧的通过结论。

### verification-4

当查看交接状态时，报告应给出当前任务、依据版本、未提交现场与复验方法，区分通过、未通过、未验证和有依据的不适用。

### verification-5

当证据缺失、损坏、依赖或版本已经变化时，系统应保留原始记录并将当前相应结果列为未验证。

## 验证

### verification-6

当在受控副本改变页面、扩大业务写入或削弱验收时，系统验收应确认差异 [[verification-1](#verification-1)]、选验 [[verification-2](#verification-2)] 和基线拦截 [[verification-3](#verification-3)]。

### verification-7

当两份分别验过的工作合并或取走一项证据时，系统验收应确认接续信息 [[verification-4](#verification-4)] 与失效结果 [[verification-5](#verification-5)]。
