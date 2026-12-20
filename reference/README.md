<!-- SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com> -->
# R0 · 三处可复用的参考实现

只适用于普货空出 PVG–FRA 的询价至内部草稿。起点是 Q12a 集成提交 `c9881e5`。复验必须使用自己的 `git rev-parse HEAD`、工作树和检查记录，不能仅凭这个起点判定新版可用。入口均从 [授权操作](../runtime/operations.py) 进入，按 [目录](../runtime/discovery.py) 取本角色可用参数。

## 询价更正

适用范围是客户补件、改重、明确禁转或仍需澄清。主责对照原件，其他岗位不能替客户做决定。

- 调用 `mail.link`，查 `inquiry`，用 `inquiry.verify` 逐项核实。见 [核实入口](../runtime/verification.py)、[更正行为](../specs/packages/inquiry.md)。
- 反例包括迟到件、混合变化、双重否定和部分区段。运行 `./gx test acceptance.test_changes acceptance.test_transfer_review acceptance.test_transfer_clarification`。

## 采购判断

适用范围是已有的同口径询价回价。核价未确认舱位。来件解析只支持样本所示的有限格式。

- 查 `rates` 与 `compare`，由采购执行 `buy.check`。见 [采购入口](../modules/procurement/api.py) 和 [适用条件](../specs/packages/procurement.md)。
- 不同服务范围、计费档位、到期、补证错配以及仅称不换飞机均不能凭价格自动选用。运行 `./gx test acceptance.test_rates acceptance.test_compare acceptance.test_transfer_buying`。

## 实际作用范围

适用范围是同一询价有多个草稿时的内部选用。没有正式出具或外发入口。

- 用 `draft.save` 保存，对照 `drafts` 后执行 `buy.select`。核对预览中的目标方案、指定草稿版本、实际回执和留存历史。见 [草稿入口](../modules/pricing/api.py) 和 [版本约束](../specs/packages/pricing.md)。
- 按相反顺序建稿，都只选乙。错配甲稿、补件后重提、撤权和恢复偏好都须复核。运行 `./gx test acceptance.test_drafts acceptance.test_variants`。

## 从头复验

1. 在仓库根目录按 [准备说明](../README.md) 安装依赖和浏览器。运行以下命令，另查 [J01](../changes/J01.md) 的复核范围。
2. 验收截图、时间、字段变化和对象明细保存在本机临时目录。`journey-original.json`、`journey-amended.json`、`journey-restricted.json`、`journey-chosen.json` 按每个阶段保留数据库记录。`t02.json` 只量采购比选至两份内部草稿，记录页面变化次数，未测真人用时。
3. `acceptance.measure` 在另一个空库中启动两名并发经办人，用 Django 测试客户端测注册与查询，模拟工作进程中断。输出不包含网络、真人或模型耗时。

```sh
export GX_SHOTS="$(mktemp -d)"
git rev-parse HEAD
./gx check --base e44f0fb20e1bb96581e75d885f0ecef9e1a07ecb
./gx report --base e44f0fb20e1bb96581e75d885f0ecef9e1a07ecb
uv sync --locked --extra agent
./gx test acceptance.adapter_probe
GX_MEASURE="$GX_SHOTS/measurement.json" uv run --no-sync -m acceptance.measure
printf '本机复核目录 %s\n' "$GX_SHOTS"
```

普通检查无须模型密钥。`acceptance.adapter_probe` 使用本机隔离响应核对适配，不能用来证明第三方模型应答质量。真实模型验收、独立判定和故障实验结果由复核人另存。
