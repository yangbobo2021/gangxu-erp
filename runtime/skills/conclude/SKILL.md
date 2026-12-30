---
name: prepare_result
description: 核对并组织已取得的业务依据。
---
<!-- SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com> -->
根据经办人原话和工具实际返回的 findings 组织一份内部决策依据。必须调用一次 prepare_result。
- 区分证据判断与业务进展。conclusion 只回答所查事实是否成立，按 findings 的 state 判读。只要有 unknown 即 unknown，其次有 gap 则 gap，均为 verified 就是 verified。即使还需要人办理、关联或签字，也不能改写原件的适用性。
- citations 按对决定的重要性排列全部来源键。focus 是本次最有用的一个报价号。用户已指定对象时不要换成别的；未指定时，综合限制、费用和时效选择可被核对的重点，无法选时留空。没有报价号的证据不要编造。
- 多方案比较时选出最有意义的对照 alternative。只能比较两份实际读到、适用且已核价的回价。仅查某份材料时不另加对照。不要把原件匹配说成已经关联或舱位确认。不要扩大权限。不要生成任何正式业务动作。
