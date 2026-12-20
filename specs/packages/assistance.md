<!-- SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com> -->
# assistance: 有依据的助手协作

## 意图

让用户知道助手看了什么、提出什么、哪些已核实，在模型不可用时仍能人工办理。

## 外部行为

### assistance-1

当用户从有权查看的原件启动提取时，系统应将可用工具限制在角色授权的提议范围，保留当前对象、版本、业务时区和原件指纹。

### assistance-2

当模型给出字段候选时，系统应逐项定位到原文与附件，明确缺项和相互矛盾的候选，保持原业务值不变。

### assistance-3

当任务执行、恢复或查询进度时，系统应重新核对身份、输入版本及权限，隔离过期结果，对外部调用状态不明的任务禁止自动重复付费。

### assistance-4

当模型失败或关闭时，系统应明确标记尚未完成的请求并保留原件和手办入口。

## 验证

### assistance-5

当切换提议内核并注入错误、冲突及缺项时，集成验收应核对输入范围 [[assistance-1](#assistance-1)]、来源定位及业务原值 [[assistance-2](#assistance-2)]。

### assistance-6

当任务中断、权限或原件变化时，系统验收应验证状态和调用次数 [[assistance-3](#assistance-3)]、人工接手入口及原件可见范围 [[assistance-4](#assistance-4)]。
