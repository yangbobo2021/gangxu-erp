<!-- SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com> -->
# contracts: 统一业务能力

## 意图

让不同入口按同一规则办事，禁止模块越过数据和授权边界。

## 外部行为

### contracts-1

当有权人发现能力时，目录应只返回对当前身份开放的查询字段、视图及有明确类型和规则的操作，并标出仍需预览确认。

### contracts-2

当查询、汇总或导出时，系统应只使用获准字段按全部显式条件返回同一业务范围的结果与缺失数量，拒绝未知条件。

### contracts-3

当用户确认业务操作时，应用应复查预览内容、当下权限和依据版本，同一事务内提交结果与事件，失败则整体回滚。

### contracts-4

当运行工程检查时，项目应拒绝业务依赖页面或助手、跨模块私有引用、无主迁移和失效能力引用。

## 验证

### contracts-5

当使用不同岗位的询价样本时，集成验收应逐项比对角色目录和操作入参 [[contracts-1](#contracts-1)]、查询与导出结果 [[contracts-2](#contracts-2)]。

### contracts-6

当预览后变更依据或事件写入失败时，集成验收应确认无部分改写 [[contracts-3](#contracts-3)]。

### contracts-7

当在隔离样本引入越界依赖和无效声明时，集成验收应确认边界检查失败 [[contracts-4](#contracts-4)]。
