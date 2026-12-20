<!-- SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com> -->
# engineering: 研发交付

## 意图

使新会话能从版本库复验当前阶段，限制误用旧环境及缺证合并。

## 外部行为

### engineering-1

当从干净检出运行基础检查时，检查入口应在独享的本地空库完成迁移和页面验证后回收临时库。

### engineering-2

如果必要检查失败或缺失，当请求合并候选提交时，主分支应拒绝合并。

## 验证

### engineering-3

当独立检出并运行检查时，系统验收应核对数据库供应方、迁移状态、响应及临时目录回收 [[engineering-1](#engineering-1)]。

### engineering-4

当在受控分支破坏一项必检行为并恢复时，系统验收应核对失败、合并阻断及恢复后的通过记录 [[engineering-2](#engineering-2)]。
