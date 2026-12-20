<!-- SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com> -->
# 从最后的业务结果往回找

每个子目录拥有自己的数据、历史规则和迁移。模块之间由 `runtime` 按公开契约组合，入口是 `runtime/operations.py` 和 `runtime/discovery.py`。在 `api.py` 中找声明或对应应用组合，业务代码不读页面和模型。只在自己的模块写数据。网页组件在 `web/static/gx`，按权查到的字段来自相同目录。

| 业务 | 公开入口 | 规约及反例 |
| --- | --- | --- |
| 询价、责任、核实 | [inquiry](inquiry/api.py) | [边界](../specs/packages/inquiry.md) · [交接和并发](../acceptance/test_inquiry.py) · [核实](../acceptance/test_verify.py) |
| 原件、归属、纠正 | [mailroom](mailroom/api.py) | [边界](../specs/packages/evidence.md) · [错配](../acceptance/test_mailroom.py) |
| 往来单位与付款人 | [parties](parties/api.py) | [边界](../specs/packages/parties.md) · [同名](../acceptance/test_parties.py) |
| 已有运价、核价和选择 | [procurement](procurement/api.py) | [边界](../specs/packages/procurement.md) · [范围和资格](../acceptance/test_compare.py) |
| 内部草稿及历史差额 | [pricing](pricing/api.py) | [边界](../specs/packages/pricing.md) · [另一稿](../acceptance/test_drafts.py) |

接手前以 `./gx context` 搜索实际动作、词义、调用者和测试，核对拒绝、无变化及并发。对话引擎仅通过公开的技能和投影获取提议。服务端和人工入口共用业务规则。未覆盖的隐式关系依靠从最终动作反查和独立保留题。
