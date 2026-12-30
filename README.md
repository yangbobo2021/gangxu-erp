<!-- SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com> -->
# 港序 · Gangxu

一个面向小货代团队的 AI 原生货代系统。[1.3-R](changes/QR13R.md) 用一票普通空运出口询价，验证从隔离收件、核价和改重到内部选用的协作。限本地虚构演练，选用后仍由销售跟进客户。尚未开放对客发信、订舱或成交转单。

**在一个入口办完一票**　按[隔离工作区指南](reference/inbound.md)准备同一库和邮箱。从「待办与进度」接续工作。按[三人接续步骤](reference/collaboration.md)核实原件，销售接手后请采购核价，再由销售保存内部稿，具备本次资格的同事接手指定稿并做内部决定。读信和内部准备各有委托与时限，启用真实模型须另有授权。原 [M1-R](changes/M1-R.md) 和 [Q03](changes/Q03.md) 留作历史记录。

**在另一个团队复用**　[协作判断](reference/work-core.md)只解决责任、权限范围和交付。业务模块提供[可核实的事实与证据](reference/evidence.md)。[个人助理](reference/preparation.md)按授权选来源，准备比较和交接内容。团队可以选择有资格的销售自办、采购一并拟价、低毛利指定复核或单票限时代办。个人建议须本人确认，不能改变企业授权。企业条件由隔离样本设置，尚无自助开通向导。

**回看 R0 既有询价**　用下方环境运行 `./practice 8136 restricted`。以采购 `zhou` 登录，打开 LC-184 的「采购比选」，核对甲为什么不符合、乙还差哪份证据。再以 `proven` 时点重启并使用新口令，核对乙的补证和实际可办动作。两个时点都保留原稿，均未发给客户。

## 从干净检出验证

在非 root 的 macOS 或 Linux 使用 Git、uv 0.11.8、Node 22+ 和带服务端工具的 PostgreSQL 14–16。`pg_config --bindir` 下应有 `initdb`、`pg_ctl`、`createdb`。无需启动系统数据库。

```sh
git clone https://github.com/yangbobo2021/gangxu-erp.git
cd gangxu-erp
npx --yes @sublang/spex@6.0.0 lint
uv sync --locked
# 若没有 macOS 版 Google Chrome，先运行 uv run --no-sync playwright install chromium --only-shell
python3 -m acceptance.gates --base origin/main
./practice 8136
```

打开 [本机入口](http://127.0.0.1:8136/)。每次命令都用独立的临时数据库，不读工作站数据库设置。按 Ctrl+C 后等终端显示 `PostgreSQL · removed`，确认这次临时库已回收。重新启动会生成新的演练数据与口令。若进程被强杀，仅按启动记录核实本次临时目录和进程，仍在运行时用 `pg_ctl -D <本次目录>/data -m fast -w stop` 停下该实例再清理。本项目没有生产部署配置。

[已确认的范围](specs/decisions/001-reference-scope.md) · [R0 意图](specs/intents/001-reference.md) · [M1 意图](specs/intents/002-inbound.md) · [规约索引](specs/map.md)

`third_party/sublang/LICENSE` 仅适用于带上游声明的 SPEX 模板。仓库未另行为本项目代码指定开源许可证。

## 研发和演练

用户看得见的改动按[界面评审与验收](reference/usability.md)从首次判断核到另一岗位和实际记录。在[工作单](changes/README.md)分别写明程序验收、独立体验与未覆盖项。

R0 离线演练使用 `./practice`，在更新项目后先执行 `uv sync --locked`。较早的 `./gx serve` 在终端中断时可能提前停止回收，后续检查继续用 `./gx check`。

运行 `./gx status` 查看现场和[变更台账](changes/README.md)。完整复验用上面的联合入口。`./gx check` 单独执行只验基础组。如本机没有 macOS 版 Google Chrome，先用 `uv run playwright install chromium --only-shell` 安装锁定版本的浏览器。CI 在 Linux 独立安装。

`./practice 8136` 启动时在本机终端打印临时训练口令。不要分享口令或将终端日志加入版本库。账号 `su` 值班登记，`lin` 销售接手，`zhou` 采购，`tang` 操作，`xu` 财务，`chen` 主管，`b` 是隔离对照机构。演练时钟和真实写入时刻分开，空出询价使用上海时区。

### 按演练时点打开

在 `./practice 8136` 后加一个场景。每次启动都从空库通过相同的预览与确认动作准备演练。时钟固定，避免今天的系统时间让回价全部过期。

| 场景 | 从哪里开始 |
| --- | --- |
| `empty` | 10:30，值班手办首票 |
| `inquiry` | 10:40，已核客户，保留历史实质回复与 14:00 的承诺 |
| `rates` | 11:20，采购进入 LC-184 的比选，点选回价并核对原件 |
| `drafts`（默认） | 11:20，比较两版内部方案，采购可只选乙 |
| `changed` | 11:30，客户更正已到，林悦核对 10 号来件，原方案暂停 |
| `revised` | 11:40，打开内部草稿并核对新毛利和前版差异 |
| `restricted` | 12:00，甲含中转，乙缺证。两家都不能直接选用 |
| `proven` | 12:09，采购查乙的补证，仍然需要核价和确认 |
| `selected` | 12:09，已选乙。回看五份内部草稿、历史及未完成的承诺 |

[三个参考入口与复验步骤](reference/README.md) · [J01 适用边界](changes/J01.md)

这些是同一业务不同时间点的离线副本，实际渠道没有启用。采购与销售分开登录，可用两个不同的浏览器配置文件。生产账号、模型凭据与外部联系人均不需要。

### 接续本票

在 LC-184 右上角打开「询价助手」。每票按账号和岗位隔离。点击「同步手改」后，可在另一浏览器以同一账号重新打开这票，在助手里点「接续任务」。预填不产生报价，需另点「预览变化」和「确认办理」。打开临时比选后，点不同回价时，费用及原件一起切换。点击「还原标准比选」退出临时布局。

本地默认关闭外部模型，提问将明确显示未调用。运行 `./gx test acceptance.test_cowork_web` 可观察受控工具响应的整套浏览器断言，包含页面回报中断再接续。真实调用只在单独授权的虚构验收中进行。R0 不提供通用聊天、任意脚本或无人授权的业务执行。

### 从一条工作单接手

先查 [台账](changes/README.md) 和 [模块入口](modules/README.md)。一处工作区同一时刻一位执行者。下方命令用当前主线举例，已领单请改用交接单冻结的提交。

```sh
./gx status
./gx context 'buy.select'
./gx impact --base origin/main
python3 -m acceptance.gates --base origin/main
./gx report --base origin/main
```

- 名称或词组用 `--all` 展开。索引现场重建，不能从零命中推定没有依赖。实际差异包括 Git 已跟踪和未忽略的新文件，移动按删、增两端检查。
- [两组必检](reference/usability.md#两组必检)在本机依次运行，GitHub 并行。检查同一提交的 `r0-gate` 与 `ux-gate`，两项都必须通过。基础组结果由 `./gx report` 读取，界面组另存 `.local/ux-proofs/`。不可把其中一份作为全部验收。
- 基础组仅登录页标题的无业务含义调整可缩小到结构、迁移、启动与浏览器交接。其余变更扩大到原组离线全套。界面组每次完整运行。局部调试用 `./gx test`，不会签发全量结果。含模型适配时 CI 另装可选依赖做隔离 HTTP 检查，不需要任何模型账户。
- `.local/proofs/` 只保留本副本的执行证据。报告对照内容、版本、收集项和日志指纹。提交后、合并后和异地检出均需复验。CI 从目标版本取得原有验收、工具及检查规则，先比对再运行。保留原题，在单独文件新增反例。替换老题或改检查机制需独立复核后另行更新受保护基线，仓库内没有自助豁免开关。
- 本地记录可以重现技术结果，不能代替独立检查或防范管理者主动篡改。当前信任边界是受保护主线、GitHub 的具名检查和另存的独立验收。保留题和真实调用证据由集成人在公开仓库外单独核对。
