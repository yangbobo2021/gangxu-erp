<!-- SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com> -->
# 一封来信，一份责任，三个岗位接续

[M1-R 工作单](../changes/M1-R.md) · [收件实例](inbound.md) · [业务约定](../specs/packages/collaboration.md)

所有人访问同一网址，使用不同账号。只对隔离邮箱、独立数据库和虚构资料开放。R0 的 `./practice` 会另建数据库，不能用它继续办理这里的询价。

## 运行边界

1. 按[收件指南](inbound.md)初始化。为每个终端恢复同一个实例的环境变量。只有明确启用本批演练时，才为网页、后台和管理命令统一设置 `GX_TRAINING_RATES=synthetic-dec29`。它只开放本机构四份有指纹的采购材料，不能当作已向供应商发过询价。演练条件为 2026 年 12 月 29 日货好、浦东至法兰克福、纸质笔记本、机场到机场。价格有效期、发件权限和服务器实际时间均要满足。过期后另行准备获准新批次，不回拨时钟。
2. 常驻 `receive poll --team SHA-A` 负责清点。`work --monitor-only` 负责时钟和内部事件。客户询价默认到件后 30 分钟复查、两小时内首次实质回复。未办事项到期后仍有主责，逾期升级给指定主管。提醒在「我的助理」查看。网页关闭后，只要后台运行仍会收件和复查。
3. 真实读信需要企业开启、逐件虚构原件许可和该事项唯一主责已生效的本人委托。值班或销售本人在「我的助理」选择「限时委托」，核实范围、期限和办理依据后确认。期限最长 30 天，可撤销。转责后要按新主责重核。多人权限不能拼用。先关模型时可手办，后开模型不会自动重发已处理、已停止或结果未知的调用。
4. 个人主动提问另设私有的 `GX_WORK_MODEL` 配置，仅提供给提问进程。`team` 为 `SHA-A`，`scope` 为 `synthetic-work`，`roles` 为获准岗位代码数组，`key_file`、`ledger` 按[收件指南](inbound.md)单独配置。`approved` 列明可主动提取的原件 SHA-256。`questions` 列明获准问题指纹，算法见 [fingerprint](../infrastructure/standard.py)。仅在整间培训库、操作者和全部问题均获准且只用虚构信息时，才可明确设置 `synthetic_questions` 为真。系统会向模型提供问题及必要工作上下文，可能包括岗位、时间、同票历史问题、运价或编辑中售价。
5. 受控批次须提前获准，保留每一笔尝试。分别给读信、提问进程指定所需私有配置。多个提问进程可同时领取不同工作。真实提问时不能另开无参数 `work` 抢同一队列。不开外部模型时，用无参数 `work` 代替时钟和提问进程，保留核对和人工操作。

以下为同一实例的独立进程。已运行的进程不重复启动。前两条保留收件与复查，后三条分别对应读信、提问和网页。

```sh
.venv/bin/python manage.py receive poll --team SHA-A
.venv/bin/python manage.py work --monitor-only
GX_INTAKE_MODEL="$GX_LAB/approval.json" .venv/bin/python manage.py understand --team SHA-A
GX_WORK_MODEL="$GX_LAB/personal.json" .venv/bin/python manage.py work --model-team SHA-A
.venv/bin/python manage.py runserver 127.0.0.1:8146 --noreload --insecure
```

## 从一票货核到指定内部稿

| 岗位 | 在同一网址操作 | 必须看到的事实 |
| --- | --- | --- |
| 值班苏禾 `su` | 先不选票问谁在跟、什么时间复查。选中 LC-184 后要求打开有分歧的原文 | 正文 120 kg 与装箱单 125 kg 分开定位。没有自动登记 |
| 值班 | 等客户明确 125 kg，逐项核对 15 箱、1.3 方、日期等。按需勾选同用途核实，预览后确认登记并提请林悦接手 | 待接期间主责仍是苏禾。未勾字段、客户付款依据和中转要求分开核 |
| 销售林悦 `lin` | 接手，核实客户与付款方，在客户原件中核实直达优先。到采购比选请周明核价 | 林悦仍负责对客跟进。协助另有一名责任人和交回时间 |
| 采购周明 `zhou` | 从「我的助理」接手。关联已有 MR-C、MR-B、MR-A 运价。核实两家后交回 | 不合用的丙不能采用。计费重 217 kg，甲乙含安检分别为 562.50 和 627.60 美元，交回有两份当前回执 |
| 销售 | 确认甲内部稿。用询价助手指定只看乙、核价人和成本，按 868 美元预填，先不要保存 | 只看乙，只预填。核实有效期、原因后手动保存。预填和正式版本可分辨 |
| 销售和采购 | 客户仅将本票改为 245 kg，同客户 LC-185 不变。核对新原件及旧确认，按新条件再核价 | 旧预览不可提交。过时的在办协助由接手人退回，已交回记录明确标历史。新成本为 632.50 和 706.00 美元 |
| 销售 | 乙售价改为 891.70 美元，填好期限和原因，按「同步手改」，手机以同一账号打开同票接续 | 预填仍未入账。本人确认保存后，乙稿预计毛利 185.70 美元 |
| 采购 | 从草稿中选乙的当前版本，预览后确认。由「选用与依据」反查内部稿、运价、原件及核价履历 | 只生效一次，甲和另一询价未变。客户回复仍归林悦。没有对外发送、正式报价、成交或转单 |

## 复验和回退

```sh
./gx status
./gx context intake.confirm
./gx context buy.select
./gx test acceptance.test_mr_authority acceptance.test_mr_tracking acceptance.test_mr_runs
./gx test acceptance.test_mr_evidence acceptance.test_mr_measures acceptance.test_mr_results
./gx test acceptance.test_mr_pricing acceptance.test_mr_scope acceptance.test_mr_transport acceptance.test_mr_web
```

按[工作单](../changes/M1-R.md)做完整基线检查。真实来件、模型和独立验收另行核账。保留渠道逐件清单、时间、操作者和业务版本，分别记录原始提议、人工修订、业务回执和调用回执。核对原始附件时要比较字节指纹。

切换前停旧领取，核对未决和已提交的请求，备份隔离库。在副本应用迁移，逐项比对原件、渠道位置、主责、待接、时限、已核事实、工作区和草稿。旧账号不补委托。旧工作区依据或权限不明时不继续套用。未知结果交本人核实，不重买。

只停模型用 `.venv/bin/python manage.py receive model-off --team SHA-A`，停读信和真实提问领取进程，收件与时钟继续运行。必要时再停受影响的办理入口。确认新增记录、人工接管及未知调用后再按当前权限恢复。旧代码不能识别新结构时不直接切回，不覆盖新库。
