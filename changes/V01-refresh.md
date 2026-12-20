<!-- SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com> -->
# V01 补验 · 跨页过程中打开了旧收件列表

基线 `e44f0fb`。集成会话 R0-01 在单独的 `work/refresh` 复现，保留 Q12a 签出不动。受控拦住刷新请求时，页面仍能打开旧来件选择框，列表止于 05，缺少 10:40 已到的 06。直到新快照就绪才允许按它办理。检查后端时钟、原件下载、可见表单和中断释放，复验 `./gx test acceptance.test_navigation` 并走一遍同票办理。
