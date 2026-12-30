## Specs (Source of Truth)

- Canonical specs live in @specs/.
  Start with @specs/map.md for a quick-reference index and @specs/meta.md for the spec format; spec packages live in @specs/packages.
- Before making changes or suggestions in an area that has a spec, read the relevant spec file(s) first and follow them.
- Whenever your changes involve any spec, or you make a decision worth recording, keep the specs in sync — don't let them drift.
- Resolve conflicts spec-first, then iterate freely: an intended change that conflicts with existing spec items is resolved in the specs — or dropped — before coding against it; implementing first to explore an approach is fine, and implementation lessons update this intent's specs, but no intent completes until its specs and code agree.
- Keep specs lawful per @specs/meta.md — the law itself, not this summary: complete and exact (meta-34), minimal (meta-23), one requirement per item (meta-29), cohesive packages for a shared intent (meta-13), sections per meta-30, relationships and test evidence only as inline citations (meta-14, meta-16, meta-20), integration/system tests only (meta-21, meta-32).
- Run `npx @sublang/spex lint` (or `spex lint` where the CLI is installed) to check structure, item IDs, and citations after editing specs; never add trace lines to satisfy an older checker.

## 港序研发入口

先运行 `./gx status`，读所领 `changes/<编号>.md`、`specs/map.md` 和 `specs/meta.md`，按影响范围找规约与模块入口。没有旧对话也能从 [变更台账](changes/README.md) 继续。保留中断现场，每处可写工作区同时只有一位执行者。

- 研发 Skill 见 [gx-change](.agents/skills/gx-change/SKILL.md)。使用或跳过 Skill 都要执行 `python3 -m acceptance.gates --base 开发前提交`。该入口先跑 `./gx check`，再独立核界面组。原 `./gx report` 只代表基础组。合并要求同一版本的 `r0-gate`、`ux-gate` 都通过。只验某例用 `./gx test acceptance.test_boot`，不能据此签全量。提交前先审实际差异、授权、规约与反例。
- R0 仅虚构资料。禁止接入生产、外发、转单、发布或读取旧系统凭据。真实模型须单独在受控环境授权。不得提交密钥、个人路径、独立保留题或业务原件。
- 涉及用户可见的办理、状态或提醒，先读[界面验收规约](specs/packages/usability.md)和[逐屏复验方法](reference/usability.md)。在原工作单列出首见、异常、责任和真实后果，分开记录自动检查、独立首见、岗位实办和未测。关键误判或场外指导才能走通时不得签收。
- 页面、业务助手只走公开能力。模型不能直接写业务、执行脚本或扩大用户权限。各模块只写自己的表与迁移。改动从最终动作反查，检查旁观对象、权限收回、重复与失效，保留失败和修复两次证据。
- 阶段 1 验收按工作单要求使用无历史对话的 Codex 独立会话。D02 验入口，Q12a 先改到失败再换人接续，J01 由未参与实现的会话独立复核。同一时间只交出一个可写副本，隔离技术复核不能代签客户投产。
- 在工作分支按任务提交，遵循 [Git 规约](specs/packages/git.md) 和版权头约定。合并后重核证据。保留阶段 1 的 J01 历史。保留阶段 2 的 Q03 历史。保留 [M1-R](changes/M1-R.md) 的 MR06 历史。保留 [QR12](changes/QR12.md) 和 [异常续办](changes/QR12R.md)。历史授权止于 [QR13](changes/QR13.md) 的 1.3 三岗内部协作、[决策体验复核](changes/QR13D.md)和[新人独立办理](changes/QR13U.md)，未授权下一步或 M2。
- M1 按 changes/Q03.md 验隔离只读邮箱、虚构材料、受控 GLM 和停模型手办。独立保留题由无历史上下文的复核会话另存。不得向外部收件人发信。

- 当前工作单 [QR13R](changes/QR13R.md) 和 [DR-006](specs/decisions/006-work-core.md) 仅允许使用虚构材料、隔离只读邮箱、受控 GLM 和 Deep Agents 验内部选用。独立会话复核，无权外发、投产或进入 2.1 和 M2。
