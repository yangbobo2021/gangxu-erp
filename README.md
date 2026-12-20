<!-- SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com> -->
# 港序 · Gangxu

一个面向小货代团队的 AI 原生货代系统。当前进行阶段 1 的 R0 参考场景，只供隔离演练，不能接管真实业务。

## 从干净检出验证

在非 root 的 macOS 或 Linux 使用 Git、uv 0.11.8、Node 22+ 和带服务端工具的 PostgreSQL 14–16。`pg_config --bindir` 下应有 `initdb`、`pg_ctl`、`createdb`。无需启动系统数据库。

```sh
git clone https://github.com/yangbobo2021/gangxu-erp.git
cd gangxu-erp
npx --yes @sublang/spex@6.0.0 lint
uv sync --locked
uv run --no-sync -m dev.isolated check
uv run --no-sync -m dev.isolated serve 8136
```

打开 [本机入口](http://127.0.0.1:8136/)。每次命令都用独立的临时数据库，不读工作站数据库设置。按 Ctrl+C 退出会丢弃这次演练数据，重新启动即可还原。若进程被强杀，仅按启动记录核实本次临时目录和进程后用 `pg_ctl -D <本次目录>/data -m fast -w stop` 停下该实例再清理。本项目没有生产部署配置。

[已确认的范围](specs/decisions/001-reference-scope.md) · [当前意图](specs/intents/001-reference.md) · [规约索引](specs/map.md)

`third_party/sublang/LICENSE` 仅适用于带上游声明的 SPEX 模板。仓库未另行为本项目代码指定开源许可证。

## 研发和演练

运行 `./gx status` 查看现场和[变更台账](changes/README.md)。`./gx check` 完整复验本地工程和浏览器。如本机没有 macOS 版 Google Chrome，先用 `uv run playwright install chromium --only-shell` 安装锁定版本的浏览器。CI 在 Linux 独立安装。

`./gx serve 8136` 启动时在本机终端打印临时训练口令。不要分享口令或将终端日志加入版本库。账号 `su` 值班登记，`lin` 销售接手，`zhou` 采购，`tang` 操作，`xu` 财务，`chen` 主管，`b` 是隔离对照机构。演练时钟和真实写入时刻分开，空出询价使用上海时区。
