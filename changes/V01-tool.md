<!-- SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com> -->
# V01 补验 · 区分依据失效与工具拒绝

集成会话 R0-01 在 `8b3d544` 的受控列实验中观察到，工具拒绝错误字段后显示“执行条件已经变化”。当版本仍然有效时，这会误导用户重试。保留当次工具调用记录，解释失败阶段，不回显模型原文或未授权信息。复核 `./gx test acceptance.test_plan_diagnostics acceptance.test_cowork`。
