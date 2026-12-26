<!-- SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com> -->
# procurement: 采购比选

## 意图

让采购和销售知道哪些已有供应商回价适用于这份询价，哪些不能比、为什么。

## 外部行为

### procurement-1

当按询价查看已存在的供应商方案时，系统应从当前有权访问的完整集合逐项核对客户、路线、货类、服务、货好日和有效期间，明确标识不同范围及缺少的条件。

### procurement-2

当回价缺少必要费用、范围或有效性证据时，系统应保留原文和待核原因，避免以零费用或默认有效参加比选。

### procurement-4

当对同范围且费用完整的本批空出回价计费时，系统应取毛重与按体积系数折算的重量中较大者向上取整公斤，核对重量档，逐家列明运费和一次安检费。

### procurement-5

当采购核价或选用一份方案时，系统应复核当前客户身份、要求、证据、有效期和权限，仅允许选用已按同一依据核价的合格方案。

### procurement-7

当按本票已核实的中转条件 [[inquiry-14](inquiry.md#inquiry-14)] 比选回价时，采购模块应仅在全程禁止中转时排除明确需要中转的方案并将缺少本票、本方案全程符合证明的回价列为待核，保留各自原因。

### procurement-9

当核对全程直飞证明时，采购模块应按本票和本方案核对明确适用的回价原文或同供应商的直接回复 [[evidence-6](evidence.md#evidence-6)]，不把补证当成独立回价：

- 以回价内的直飞条款为证时，应明确本票、路线和适用区间。
- 单批补证应与原报价号和航线、当前件数、毛重、体积相符，且不改变原核价条款。
- 条款矛盾、证明不完整或超出支持格式的不得作为符合证明，时效与价格不证明直达。

### procurement-10

当采购依据变化时，采购模块应按回价、补证和要求版本重新核对资格 [[procurement-5](#procurement-5)]，保留原决定和证据引用，禁止沿用旧预览、核价及选用。

### procurement-12

当本票客户限制尚待澄清 [[inquiry-17](inquiry.md#inquiry-17)] 时，采购模块应暂停全部方案，供应商补证不能替代客户的新决定。

### procurement-14

当核价依据仍然有效时，比选结果应展示实际作出该次核价的人，依据过期后禁止把历史核价当作本次已办 [[procurement-5](#procurement-5)]。

### procurement-16

当接手人查阅本轮尚未关联的获准运价时，采购模块应以本票的适用范围 [[procurement-1](#procurement-1)] 区分待关联、待补证和排除项，给出原文、费用和限制供核对，禁止把未关联的材料或补证计作已核回价 [[procurement-5](#procurement-5)]。

### procurement-18

当接手人核对已关联回价时，采购模块应在本轮获准范围内单列尚未关联的补证，按唯一原信回复关系、发件方、本票、回价和航线匹配，说明货量限制 [[procurement-9](#procurement-9)]，禁止在确认关联前采信、计费或增减应核回价 [[procurement-16](#procurement-16)]。

## 验证

### procurement-3

当同票存在机场价和送仓价、缺项或过期时，集成验收应对照每份原件的适用性 [[procurement-1](#procurement-1)]，确认缺证未被混排 [[procurement-2](#procurement-2)]。

### procurement-6

当客户改重、证据失效或操作人越权时，集成验收应对照首票手算与档位 [[procurement-4](#procurement-4)]、旧决定停用及核价后的唯一选用 [[procurement-5](#procurement-5)]。

### procurement-8

当直达优先改为全程禁止中转时，集成验收应核对中转、缺证及有适用直飞证明的回价可用性 [[procurement-7](#procurement-7)] 和不合格回价无法核价或选用 [[procurement-5](#procurement-5)]。

### procurement-11

当同票回价有直飞条款或另附证明时，集成验收应核对错配与有效证明 [[procurement-9](#procurement-9)]、撤回和重新关联后的失效决定及回执 [[procurement-10](#procurement-10)]。

### procurement-13

当客户未澄清且供应商已有适用证明时，集成验收应断言仍无可用回价 [[procurement-12](#procurement-12)]。

### procurement-15

当两份回价由不同人员确认后客户改重时，集成验收应核对比选目录、当前核价人和旧凭据留存 [[procurement-14](#procurement-14)]。

### procurement-17

当接手人查看获准批次并逐件关联时，集成验收应对照关联前的来源和限制 [[procurement-16](#procurement-16)]、关联后的比选与实际核价凭据 [[procurement-14](#procurement-14)]，核对非接手人未取得待关联材料。

### procurement-19

当同一补证先不符合货量、后与客户更正一致时，系统验收应分别核对正式关联前的提示与适用范围 [[procurement-18](#procurement-18)]、关联后核价依据的变化 [[procurement-10](#procurement-10)] 及非接手人不可见。
