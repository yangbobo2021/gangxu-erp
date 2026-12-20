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

## 验证

### procurement-3

当同票存在机场价和送仓价、缺项或过期时，集成验收应对照每份原件的适用性 [[procurement-1](#procurement-1)]，确认缺证未被混排 [[procurement-2](#procurement-2)]。

### procurement-6

当客户改重、证据失效或操作人越权时，集成验收应对照首票手算与档位 [[procurement-4](#procurement-4)]、旧决定停用及核价后的唯一选用 [[procurement-5](#procurement-5)]。
