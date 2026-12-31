<!-- SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com> -->
# pricing: 内部报价草稿

## 意图

让经办人能核对单票销售方案与利润，客户用语不包含内部采购信息。

## 外部行为

### pricing-1

当主责销售、主管或当前获准交整份报价的受托人 [[work-5](work.md#work-5)] 保存一版内部草稿时，报价模块应根据已核价且仍合格的指定方案 [[procurement-5](procurement.md#procurement-5)] 固定服务条款、售价、分项采购成本、预计毛利、负责人、有效期、待核项及依据。

### pricing-2

当查看客户版校对文字时，系统应仅展示本次对客范围、明确排除项、有效条件、时效和含费总额，不提供正式出具或发送能力。

### pricing-3

当业务要求或原件变化时，系统应停止使用旧依据 [[inquiry-11](inquiry.md#inquiry-11)] 的草稿，保留历史并展示同方案前后差异。

### pricing-4

当采购或获准自办的对客人按指定草稿选用时，系统应只更新核准的目标版本并保留唯一决定与回执，拒绝错误方案、过期版本及越权办理。

### pricing-7

当销售核对内部草稿时，报价模块应保留当时的中转要求、回价与适用补证版本 [[procurement-10](procurement.md#procurement-10)]，在客户校对稿明确全程禁转的适用条件和舱位未确认状态 [[pricing-2](#pricing-2)]。

### pricing-9

当客户只表达直达优先时，核实、比选和客户校对稿应区分内部备选与客户实际授权 [[inquiry-14](inquiry.md#inquiry-14)]，按本方案的路径证据说明中转或直飞条件，禁止由偏好推断客户已允许中转 [[pricing-7](#pricing-7)]。

## 验证

### pricing-5

当复演首票改重时，集成验收应对照金额及依据 [[pricing-1](#pricing-1)]、客户文字 [[pricing-2](#pricing-2)] 与旧稿停用和差异 [[pricing-3](#pricing-3)]。

### pricing-6

当两个草稿按相反顺序创建后仅选用其一时，系统验收应逐份核对落库状态和回执 [[pricing-4](#pricing-4)]。

### pricing-8

当撤回并重新关联补证时，集成验收应核对草稿的历史凭据与客户用语 [[pricing-7](#pricing-7)] 及旧稿不可沿用 [[pricing-3](#pricing-3)]。

### pricing-10

当同一偏好下有需中转、直飞缺证和直飞有据三种情形时，系统验收应对照原话、方案限制和各次校对稿 [[pricing-9](#pricing-9)]，核实客户条件未改变。
