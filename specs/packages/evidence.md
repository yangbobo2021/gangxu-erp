<!-- SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com> -->
# evidence: 原件和归属

## 意图

让每次业务判断可以回到当时的原文和附件。

## 外部行为

### evidence-1

当链接授权离线来件时，系统应按机构保存邮件原始字节、正文、发件人、到件时间及附件原文的独立指纹。

### evidence-2

当同一来源重复出现或被转发时，系统应保留不同来源的关联，避免同一原件重复生效或依据主题合并独立需求。

### evidence-3

当经办人纠正一对多归属时，系统应保留原关联、变更人、原因和版本，并按当前权限检查原件和各个附件的读取。

## 验证

### evidence-4

当交换转发顺序并替换同名附件时，集成验收应逐字节核对附件 [[evidence-1](#evidence-1)] 和独立需求数 [[evidence-2](#evidence-2)]。

### evidence-5

当更正关联并切换机构或角色时，系统验收应核实旧关系可追溯且受限内容无法取得 [[evidence-3](#evidence-3)]。
