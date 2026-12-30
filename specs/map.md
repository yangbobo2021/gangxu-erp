<!-- SPDX-License-Identifier: Apache-2.0 -->
<!-- SPDX-FileCopyrightText: 2026 SubLang International <https://sublang.ai> -->
<!-- spex-i18n-source: map.md sha256-5dbf6d5bf1f09c74f8bf71209986eca460723957c6861f0a73654b88d9e522d9 -->

# 规约地图

用于快速定位决策和规约包的索引。
规约条目是事实来源。
开发过程中，代码可能与规约暂时不一致。

## 编写和审阅规约

在编写、修改或审阅 DR、IR 或条目前，先了解 [`meta.md`](meta.md) 中的规则。

## 目录结构

```text
decisions/    决策记录（DRs）
intents/      意图记录（IRs）
packages/     规约包（每包一个文件）
map.md        本索引
meta.md       规约的规约
```

## 决策

| ID | 文件 | 摘要 |
| --- | --- | --- |
| [DR-000](decisions/000-spec-structure-format.md) | 000-spec-structure-format.md | 规约结构、格式和命名约定 |
| [DR-001](decisions/001-reference-scope.md) | 001-reference-scope.md | 首线、责任、政策及 R0 边界 |
| [DR-002](decisions/002-structure.md) | 002-structure.md | R0 技术基线 |
| [DR-003](decisions/003-inbound.md) | 003-inbound.md | 未登记来件的授权、归属与接续 |
| [DR-004](decisions/004-collaboration.md) | 004-collaboration.md | 具名委托与内部核价协同 |
| [DR-005](decisions/005-draft-review.md) | 005-draft-review.md | 已核价决定与指定稿选用 |
| [DR-006](decisions/006-work-core.md) | 006-work-core.md | 协作判断与企业分工 |

## 规约包

| 文件 | 摘要 |
| --- | --- |
| [git.md](packages/git.md) | 提交信息格式和 AI 共同作者 trailers |
| [licensing.md](packages/licensing.md) | SPDX 头要求与验证检查 |
| [engineering.md](packages/engineering.md) | 可复现交付及可信检查 |
| [usability.md](packages/usability.md) | 办理界面、风险与无提示验收 |
| [inquiry.md](packages/inquiry.md) | 登记、交接、隔离和版本 |
| [contracts.md](packages/contracts.md) | 目录、授权字段、操作、模块依赖 |
| [evidence.md](packages/evidence.md) | 原件、指纹和关联历史 |
| [parties.md](packages/parties.md) | 客户、联系人和付款依据 |
| [assistance.md](packages/assistance.md) | 助手提议、进度和降级 |
| [procurement.md](packages/procurement.md) | 回价证据与适用性 |
| [pricing.md](packages/pricing.md) | 草稿、差异与单份选用 |
| [cowork.md](packages/cowork.md) | 协作任务、临时比选与接续 |
| [verification.md](packages/verification.md) | 选验、证据有效性与基线保护 |
| [reference.md](packages/reference.md) | 首票时点、原件边界和办理记录 |
| [intake.md](packages/intake.md) | 主动收件、证据、候选、人工确认与接手 |
| [collaboration.md](packages/collaboration.md) | 单一主责、到期复查、个人助理和同票接续 |
| [work.md](packages/work.md) | 办理方法、证据范围、协作与接管 |
