<!-- SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com> -->
# intake: 主动接住来件

## 意图

让值班人员从未建票的新信开始核对原件、草稿和责任。

## 外部行为

### intake-1

当只读授权范围内出现新来件时，系统应在无需打开网页或预建询价的情况下记录来源、原始时间、取得时间、可复核原件 [[evidence-1](evidence.md#evidence-1)] 或缺口、具名主责及下一期限。

### intake-2

当重复收件、转发或补收时，系统应保留每次独立到达且按可核实的同一业务范围去重 [[evidence-2](evidence.md#evidence-2)]，保留新正文与附件变化的独立影响。

### intake-3

当核对邮箱同步进度时，系统应分列授权清单、已取得、缺失、人工补入、最后可信位置及其时效，无法核实时明确覆盖未知。

### intake-4

当渠道授权失效时，系统应停止相关读取与依赖旧授权的在途动作，保留可核范围、未决主责及已获准的人工接续。

### intake-5

当一封信含多项业务或受限资料时，系统应分别落实处理责任，并在所有读取和传递入口隔离无权查看的原件、附件及其派生信息 [[evidence-3](evidence.md#evidence-3)]。

### intake-6

当企业委托允许分析新的业务内容时，助手应主动给出有来源的询价候选 [[assistance-2](assistance.md#assistance-2)]、差异、缺项、适用范围、跟进建议及依据，不得自行登记、采信或发送。

### intake-7

当材料无法可靠理解、超出业务范围或缺少联系人权限时，系统应保留证据、未决问题和人工去向，阻止受影响的正式动作。

### intake-8

当模型失败、停用或结果不明时，系统应保留实际运行状态、已知调用及手办入口 [[assistance-4](assistance.md#assistance-4)]，不得对可能已经计费的请求自动重试。

### intake-9

当经办人修改、拒绝或部分采信候选时，系统应按原文和当前版本留存决定与原因，并防止晚到提议覆盖人工修改。

### intake-10

当有权人正式确认来件时，系统应复查联系人与更改授权 [[parties-4](parties.md#parties-4)]、范围和原件版本，沿统一确认入口 [[contracts-3](contracts.md#contracts-3)] 一次提交选定的登记或关联、责任、历史及回执，其他目标保持原状。

### intake-11

当已识别的更正可能使已有决定不再有效时，系统应及时暂停受影响的旧依据 [[inquiry-11](inquiry.md#inquiry-11)]，保留原值直至新的核实。

### intake-12

当来件被派出、接手、退回或原经办人停权时，系统应延续具名主责和原期限 [[inquiry-2](inquiry.md#inquiry-2)]，没有合格经办人时由主管落实跟进。

### intake-13

当从来件或询价继续办理时，页面应按当前权限定位原文、修订、有效归属、已办结果与未决事项，分别展示到件、登记和实质回复时点 [[inquiry-9](inquiry.md#inquiry-9)]。

## 验证

### intake-14

当中断后补收并重放时，集成验收应在未预建询价的情况下核对每次到达 [[intake-1](#intake-1)]、转发与新正文 [[intake-2](#intake-2)]、清单差额 [[intake-3](#intake-3)] 和撤权后零取件 [[intake-4](#intake-4)]。

### intake-15

当投放原样冲突、受限及无法识别的材料时，系统验收应核实际可见范围 [[intake-5](#intake-5)]、提议和原文 [[intake-6](#intake-6)]、未决责任 [[intake-7](#intake-7)] 以及模型不可用时的接续 [[intake-8](#intake-8)]。

### intake-16

当人工修订后发生迟到、并发或角色变动时，系统验收应核手改 [[intake-9](#intake-9)]、唯一生效对象 [[intake-10](#intake-10)]、旧依据 [[intake-11](#intake-11)]、交接区间 [[intake-12](#intake-12)] 与实际页面及回执 [[intake-13](#intake-13)]。
