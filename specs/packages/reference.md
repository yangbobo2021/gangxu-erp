<!-- SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com> -->
# reference: 参考询价复演

## 意图

让接手人仅靠仓库中的虚构材料和独立数据库复演一次询价，核实每次确认的实际作用。

## 外部行为

### reference-1

当经办人选择演练时点时，系统应从隔离空库按 [[contracts-3](contracts.md#contracts-3)] 的公开预览与确认动作建立当时可见的业务状态，不提前提供后续来件或替换材料。

### reference-2

当在同一票上复验人工办理时，验收入口应分别记录采购比选到生成两份内部草稿时的字段变更、导航操作和自动执行用时，未测真人工时保持未知。

## 验证

### reference-3

当经办人分别从空库和指定时点接手时，系统验收应检查当时的材料与有效草稿 [[reference-1](#reference-1)]，核对每次改口前后可用的回价和实际选中的草稿。

### reference-4

当三名经办人通过浏览器完成参考询价时，系统验收应核对实际字段与按钮事件 [[reference-2](#reference-2)] 及业务回执，不把模拟运行用时算作人工工时。
