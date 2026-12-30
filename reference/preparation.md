<!-- SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com> -->
# 复验一次个人工作准备

只用隔离虚构机构、岗位和材料。企业启用模型后，还要当事人预览并确认 `work.delegate` 的范围、到期时间和是否允许事件触发。读信是另一项本人委托。后台仍要按人和用途核对出站批次、原件或问题指纹及预算。不能把业务访问权当作模型授权。

1. 向 `POST /api/prepare` 提交 `{key, inquiry, question}`。用 `POST /api/preparation` 和 `{id}` 查同一次准备，跨端用 `POST /api/prepared` 和 `{inquiry}` 取最近一轮。本人用 `POST /api/takeover` 和 `{id}` 停止在途处理。自动触发只向实际接手人或收到交回的对客主责排队，无模型时保留正式工作项。
2. 第一轮只含允许的目录与业务上下文。模型选择来源后，用[相同业务查询](evidence.md)读取，最多两项。第二轮按实际结果选重点、对照和引用次序。结论要和引用一致，成本、时效及差额由模块写明。核实证据、关联原件和实际办理是三件事。未获权、过时或不符时不能据此办理。
3. 每轮记录 `steps`、各步状态、调用标识和 Token。最多两次请求，共用准备编号、企业预算、来源指纹与五分钟窗口。未知计费不自动重试。正式判定用 `state`、`result` 与重读的业务记录。没有证据不得认作成功。
4. 只有当事人能把建议带入现有动作。预览和确认的请求均可在 `data` 同层带首步 `preparation` 编号。系统验证同人、对象、版本、目标和范围。已改的决策按手工路径重新预览，不冒充原建议。实际确认后才有 `landing.receipt`，可与对应对象的 `/api/events` 双向核对。交办仍需对方接手，内部选用不对外发出。

离线检查用 `./gx test acceptance.test_work_preparation acceptance.test_work_evidence acceptance.test_work_delivery`。真实模型另在受控批次验收，不在普通测试或仓库保留任何密钥、原件和独立试题。
