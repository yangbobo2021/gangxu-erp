<!-- SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com> -->
# 接入有出处的专业判断

[办理契约](work-core.md)只处理交接。新增判断由业务模块维护，[公开返回类型](../core/evidence.py)不依赖数据库与模型。

1. 在本模块定义 `Source(key,title,meaning,roles,read,version=1)`，从本模块 api 导出。key 和版本标识稳定含义，名称与顺序可以变。角色是能发现的上限。运行时再按本机构、本人、对象和来源核实。说明要写出能查什么以及不能据此下什么结论。
2. 在 [受信清单](../runtime/sources.py) 静态导入该 api，加一项 SOURCES。不能让用户或模型传模块名、查询语句、代码。重复键拒用。GX_DISABLED_SOURCES 按键停用只读入口，不会取消动作约束。
3. read(context) 只读。context.actor 是本次已验证的人，context.uid 是申请对象。使用本模块按机构和当前权限重新取的记录。对非询价题可完全不读取 q、rates。对询价可用 q、rates、supplements、inventory、revision，由应用按需装配。当前入口限成本岗。不能把其他角色的数据、正文、私聊或敏感原文塞进结果。
4. 返回 Finding(state,summary,value,origins)。verified 必须有可复验来源，gap 表示能指出缺口，unknown 表示判断依据不完整。summary 是归属模块核准的简明结论。value 只放支持该结论的最少结构化信息。origins 是带对象、版本或原件指纹的引用序列。来源未获授权时不透露存在性、数量或名称。补充原件的匹配不等于已关联、已选用或订舱。
5. 通过 POST /api/catalog 查 sources，用 POST /api/query 和 `{"topic":"evidence","object":"对象 UUID","where":{"source":"rate.total"}}` 读取一项。本票只核部分回价时，可在指定来源的请求中附 `targets`，填写去重的当前关联 UUID 数组。必须与本人的业务范围取交集，找不到其中一份就拒绝，不得以此证明全量。请求全部时先按角色过滤。limit 只截断返回，不影响授权范围内总数、聚合和来源核对。是否取完看 complete，是否能下结论看 state，是否交齐看对应交接回执，是否完成看实际业务记录。
6. 可照 [采购判断](../modules/procurement/facts.py) 和 [集成反例](../acceptance/test_work_evidence.py)。只在获准并封闭的虚构供应商批次上核全量。独立目录清点、授权指纹和实际有效关联须一致。额外对象、撤权、同数换版、停用、调换顺序、改展示名、授权到期均须按现状处理。单项判断不能自行写入、改人或解除限制。

跨进程只保留已提交的事件、业务记录和个人准备。POST /api/notices 按当前人重建待办，以业务对象归并同时到达的提醒。旧事件不能盖掉新主责。跳转后仍从具体业务入口重新读取，不以提醒作授权。
