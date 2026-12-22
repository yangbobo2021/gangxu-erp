<!-- SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com> -->
# 在同一个港序工作区验证主动收件

[M1-R 同票办理](collaboration.md) · [原 Q03 工作单](../changes/Q03.md) · [原收件意图](../specs/intents/002-inbound.md) · [收件规则](../specs/packages/intake.md)

员工不必预建询价。关闭网站后向隔离信箱投递一封虚构来件。等独立观察者核到原始来件、值班主责和提议，再开页面。在同一库里核实、登记和接手。客户主线只涵盖 PVG 到 FRA 的机场到机场普货。本轮无外发渠道、外部收件人、生产凭据或真实客户。

## 1. 不用账号就能复验的范围

按[仓库环境](../README.md#从干净检出验证)准备工具。以下用例会启动独立 PostgreSQL。邮件投递和模型响应受控，浏览器用例操作实际页面，全部命令均不访问外部邮箱或模型。

```sh
./gx status
./gx test acceptance.test_channel acceptance.test_custody acceptance.test_reading
./gx test acceptance.test_adopt acceptance.test_inbound_values acceptance.test_inbound_scope
./gx test acceptance.test_intake_consistency acceptance.test_inbox_web
./gx check --base b3f5411e28183eb156c9940719ed5b4b71fef7d1
./gx report --base b3f5411e28183eb156c9940719ed5b4b71fef7d1
```

分项验收覆盖两个重量引用、更正后的人工决定、旁观票、撤权及补收，另验同一请求丢回执、两端同时办理和事务中断。受控样本见各测试文件。原始验收材料、独立保留题和真实账本不随项目发布。CI 绿灯只代表其中的自动化覆盖。

## 2. 真实渠道另建持久的隔离副本

只供已获授权的本机虚构演练。测试人员负责隔离邮箱和独立投件，港序负责只读。不能连接工作邮箱或上线。预备独立 PostgreSQL，使用同一套库和时钟。初始化示例仅在非 root 的干净 shell 运行一次，使用带服务端工具的 PostgreSQL 14–16。应用通过私有 Unix 套接字连接，不要给工作站已有实例设置这些环境变量。

```sh
set -eu
umask 077
uv sync --locked --extra agent
export PATH="$(pg_config --bindir):$PATH"
export GX_LAB="$(mktemp -d /tmp/gx-inbound.XXXXXXXX)"
export GX_SOCKET="$GX_LAB"
export GX_INBOX="$GX_LAB/inbox.json"
export GX_SESSION_SECRET="$(.venv/bin/python -c 'import secrets; print(secrets.token_urlsafe(48))')"
printf '%s' "$GX_SESSION_SECRET" > "$GX_LAB/session"
printf '本次私有实例目录 %s\n' "$GX_LAB"
initdb -D "$GX_LAB/pg" -U gx_runner --auth-local=trust --auth-host=reject --encoding=UTF8 --locale=C
pg_ctl -D "$GX_LAB/pg" -l "$GX_LAB/pg.log" -o "-c listen_addresses='' -k $GX_SOCKET -c unix_socket_permissions=0700" -w start
createdb -h "$GX_SOCKET" -p 5432 -U gx_runner gangxu
.venv/bin/python manage.py migrate --noinput
.venv/bin/python manage.py shell <<'PY'
import os, secrets, json
from pathlib import Path
from dev.scenario import seed, ROSTER
from core.models import Team
access = {name:secrets.token_urlsafe(12) for name in ROSTER}
people = seed(access)
Team.objects.filter(pk="SHA-A").update(exercise_at=None)
Path(os.environ["GX_LAB"], "users.json").write_text(json.dumps(access))
PY
```

空库只初始化一次。SHA-A 使用实际上海时间，虚构客户的联系地址为 `he.cheng@lc-paper.example`。在私有目录内查看 `users.json`。主线机构没有预建单号，另一机构有独立的旁观票。

### 邮箱由独立投件人准备

在本机回环地址提供有受信证书的 IMAPS 测试服务。只开放只读 INBOX，服务端须支持 MYRIGHTS，权限仅 l 和 r。端口、只读授权、独立投件清单和撤销方法由测试人员保存。使用支持原件逐字节清点的工具独立投递到此专用邮箱。投件人不得借用港序账号，不能用“补入原信”冒充渠道。收件配置文件为 `$GX_INBOX`，权限 0600，位于仓库外。下列字段说明不含可用凭据。

| 字段 | 值 |
| --- | --- |
| `scope`、`team`、`folder` | 分别为 `synthetic-read-only`、`SHA-A`、`INBOX` |
| `port`、`ca` | 测试 IMAPS 的端口号和校验证书的 CA 文件绝对路径。证书须匹配回环 IP |
| `login`、`password` | 这一次的只读测试账号和独立口令 |

```sh
.venv/bin/python manage.py receive enable --team SHA-A
.venv/bin/python manage.py receive once --team SHA-A
.venv/bin/python manage.py receive status --team SHA-A
```

先检查空箱和授权有效。`enable` 会关闭模型。每次变更委托后，旧委托下的在途结果都要复查。仅设置环境变量或访问 `/ready/` 无法证明已收全。看页面「清点详情」和独立渠道账，分别检查 UIDVALIDITY、UID、到件时刻、SHA-256、缺口及最后可信位置。每轮结束后等 5 秒再清点，超过 60 秒未清点会标覆盖待核。单件最多 2,000,000 字节。超限保留缺口。正文采用纯文本，文字 PDF 按页、有限的非公式 XLSX 按表格位置核对。图片查看原图，无 OCR。混合或无法确定披露范围的原件由本次获授权的许晴核对。

### 可选的真实起草

**仅在另有明确费用授权和虚构材料批准时**准备以下文件。默认关模型。从头测手办时跳过此节。标准 API 使用 `glm-5.3-flash`，只向模型提供经逐件授权的主题、本次正文、可读材料片段、位置和时间。不传整箱访问权、口令或用户权限。只开放一次提议工具。个人主动提问另行授权，见[协作指南](collaboration.md)。

- 仓库外 0600 的 JSON 配置包含 `team` 为 `SHA-A`、`scope` 为 `synthetic-originals`、`key_file` 为独立标准 API 密钥文件路径、`ledger` 为本批独立账本路径、`approved` 为获准原件的完整 SHA-256 字符串数组。两份被引用的文件同样为私有 0600，使用绝对路径。
- 新授权批次账本为 JSON Lines，首行为 `{"authorized":"synthetic-only","max_calls":10,"max_fen":1000}`。这是单批保守上限。保留既有预留、回执、已知用量和未知结果，不得重建账本以重试或绕过上限。服务商实际收费另对账。
- 设置 `GX_INTAKE_MODEL` 只给 `understand` 进程。仅开启企业许可还不够。本人还需从「我的助理」确认「限时委托」，之后可以关闭页面。关闭模型时已转手办的材料不会自动补调用。

```sh
.venv/bin/python manage.py receive model-on --team SHA-A
GX_INTAKE_MODEL="$GX_LAB/approval.json" .venv/bin/python manage.py understand --team SHA-A
```

## 3. 服务、交接和停止

每条长期命令使用各自终端，均从仓库根目录运行。新终端先指定同一 `GX_LAB`，再恢复 `GX_SOCKET`、`GX_INBOX` 和 `GX_SESSION_SECRET`。始终使用刚刚创建的私有实例。

```sh
export GX_SOCKET="$GX_LAB" GX_INBOX="$GX_LAB/inbox.json"
export GX_SESSION_SECRET="$(cat "$GX_LAB/session")"
.venv/bin/python manage.py receive poll --team SHA-A
# 默认不接模型。若运行真实提问进程，请用 work --monitor-only 代替下一行
.venv/bin/python manage.py work
# 可先登录办理个人委托，再关页投件，观察后台摄取后重开
.venv/bin/python manage.py runserver 127.0.0.1:8146 --noreload --insecure
```

1. 关闭网页，投递同一客户参考的首封及文字装箱单，确保此时没有正式询价。比对到达时间、值班主责、原件、正文和附件中的两处毛重。测试真模型时先独立检查回执和可核候选。手办时应看到模型已关闭。
2. 在[同一个入口](http://127.0.0.1:8146/)用 `su` 查看主动收件。复核联系人与两个引文，退回错误值，保存部分核对。投递后续澄清时保留独立时间，确认整组范围后再登记。时间证据相同且数值有冲突时，继续澄清。不要按显示顺序选数。
3. 用另一个浏览器配置文件登录 `lin`，先退回，原主责不变。再派发并明确接手，检查时限和原始依据。`xu` 查看受限资料，`chen` 验证离岗替补。手机与桌面用同一测试库。没有发送、审批或对外承接。
4. 在新副本逐项演练中断。首 9 封同步后撤销邮箱授权，独立投递 10–12，人工补入 10，核原渠道仍 9 封，恢复服务端授权不会自行恢复业务委托。重新 `enable`，按本次授权另开模型，再核 12/12。投 13 后只更改一票，核另一票没变。分别检查原件、责任、事件、回执、未读标记和发送数。

紧急停止时先执行 `receive model-off --team SHA-A`、`receive pause --team SHA-A`（均通过 `.venv/bin/python manage.py`），再停止相关后台进程。渠道授权与人工补入分别管理，停止收件会拦截新的受控调用。个人委托保留自己的截止时间，需要撤销时由本人另行确认。重复调用、混票或越权时同时停用网页办理，保留未决和证据，通知具名值班人核对。进程退出后用 `pg_ctl -D "$GX_LAB/pg" -m fast -w stop` 正常停本次库。重启时只重复 `pg_ctl ... start` 和服务启动步骤，复核清单和最后确认结果。切勿再次初始化。回退版本前核对迁移兼容和备份，禁止把旧版问题副本直接重新上线。
