<!-- SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com> -->
# collaboration: 同票协作

## 意图

让不同岗位各自使用具名助理，持续跟进同一票，明确哪些已核实、哪些还要人决定。

## 外部行为

### collaboration-1

当后台代表经办人分析来件时，系统应同时核对企业许可及当前有权主责本人针对该用途、范围和期间的有效委托，保留实际代表人、委托版本和出站依据。

### collaboration-2

当发生换人、停权、撤销或过期时，系统应在领取、实际请求、返回、展示和办理前按现权限制使用 [[assistance-3](assistance.md#assistance-3)]，不得继承原人的委托、私聊或旧预览。

### collaboration-3

当待核、交接、首次回复或承诺尚未履行时，系统应保留唯一具名主责、责任起点、原期限和下次检查，只有实际接手、有效替补或有凭据的办结才结束当前责任。

### collaboration-4

当检查到期时，系统应在无人在线时复查当前事项 [[collaboration-3](#collaboration-3)]，每个检查点至多产生一次有效结果，按时续查、提醒或升级至指定有权人。

### collaboration-5

当经办人确认请指定同事按期限协助核价时，系统应只在接手后转移该项协助的责任，凭当前核价回执交回或明确退回原因，对客主责保持不变。

### collaboration-6

当有权人明确选择把收件核实用于本票相同用途时，系统应核对每项原件、位置、版本、决定及现行要求，保留未核项，分别核实身份、付款、限制与采购判断。

### collaboration-7

当启用邮箱后使用已有运价时，系统应限于本机构逐份批准的运价及补证，按当前询价条件复核 [[procurement-5](procurement.md#procurement-5)]，不得开放旧客户批次或生成联系记录。

### collaboration-8

当经办人提问时，助理应按当前授权、业务日期和明确范围分别核查本人待办、登记前的来件或已登记的询价，保留每项限制、未决问题与结果，拒绝未核定的对象和联合办理。

### collaboration-9

当同一用户同时发起多项工作时，系统应按身份、范围、用途、输入和版本复用相同在办请求，分别提供进度、调用记录、停止和接管，禁止停止后的结果改写业务或人工输入。

### collaboration-10

当助理提出定位或预填时，系统应在目标窗口核实实际对象、字段、人工修改与版本，分别报告真实落点、未保存输入与正式回执 [[contracts-3](contracts.md#contracts-3)]。

### collaboration-11

当用户跨设备或重启后接续时，系统应按当前权限恢复已保存的范围、决定和未完工作，隔离无法确认的旧授权、调用和提议。

### collaboration-16

当助理核对工作时，系统应只提供当前范围可核实的工具选项，明确要求但无法核实的部分仍须列为缺口 [[collaboration-8](#collaboration-8)]。

### collaboration-18

当用户核对时限时，系统应在对应问题下逐项给出当前范围内可核实的完整期限和下次复查时点，区分业务日与跨日时点 [[collaboration-8](#collaboration-8)]。

### collaboration-20

当本人明确要求定位当前一封原件时，系统应在不办理正式操作的前提下独立核对落点，区分禁止办理、独立的未支持请求及限制定位的条件，遇到漏段、联合办理、定位条件不明或禁止切换时保持原页 [[collaboration-8](#collaboration-8)] [[collaboration-10](#collaboration-10)]。

### collaboration-22

当助理核对选中的一封来件时，系统应独立核对是否展示原件及所据问题，依据缺失或互相矛盾时保留其他有效答复并提示未核实的部分，保持原页 [[collaboration-20](#collaboration-20)]。

### collaboration-24

当按已交回的核价 [[collaboration-5](#collaboration-5)] 准备定价时，系统应在销售本人的工作项中展示当前可用与排除依据 [[procurement-1](procurement.md#procurement-1)]、原稿与新成本、同重试算与原稿两种差额、预计时效及仍未证实的条件。

### collaboration-25

当销售调整售价时，系统应分清本机编辑、已同步的私人输入 [[cowork-4](cowork.md#cowork-4)] 和已确认的单份内部稿 [[pricing-1](pricing.md#pricing-1)]，只按最后核定的编辑和采购版本保存，不自动送选。

### collaboration-26

当本票对客销售明确送选时，系统应只向另一名有独立选用资格的在岗人员提交一份当前有效稿 [[pricing-3](pricing.md#pricing-3)]，绑定询价、核价回执、方案、稿版、双方资格、交回期限和理由，禁止并存第二份在办送选。

### collaboration-27

当指定人处理送选时，系统应在接手前由发起人跟进，接手后只转移该次选稿责任 [[collaboration-3](#collaboration-3)]，拒接或退回应交还具名跟进人和原因，保留原对客责任与时钟。

### collaboration-28

当任一入口请求选用受保护的方案时，系统应只允许当前有效且已接手的指定人确认指定稿 [[pricing-4](pricing.md#pricing-4)]，在同一事务 [[contracts-3](contracts.md#contracts-3)] 提交唯一选择、目标标记和办结凭据，保留无送选约束的原有业务。

### collaboration-29

当送选依据或人员资格失效时，系统应阻止旧预览、越权接手和选用，向有权人指出待核原因与退路，落实有效跟进人 [[collaboration-2](#collaboration-2)]。

### collaboration-30

当送选进展变化时，系统应按本人权限在原工作项显示当前责任、期限、正式稿版、下一决定或结果回执，在询价责任履历可查同一交接，区分内部选用和未履行的客户回复，不传递私人输入。

### collaboration-34

当升级或暂停送选时，系统应保留旧记录和在途责任 [[collaboration-27](#collaboration-27)]，阻止暂停后新送选及撤表丢失既有交接。

### collaboration-36

当工作项、助理或交接引用回价时，系统应以同一供应商、报价号和原件版本解释简称，仅在当前范围内唯一明确时使用，缺失或多义不得改指其他回价 [[collaboration-10](#collaboration-10)]，历史交接保留原指向 [[collaboration-30](#collaboration-30)]。

### collaboration-37

当采购交回核价 [[collaboration-5](#collaboration-5)] 时，系统应核对委托范围和本次获准材料 [[collaboration-7](#collaboration-7)] 中本票适用的回价 [[procurement-1](procurement.md#procurement-1)]，列明尚未关联、待核和排除原因，禁止用已关联子集冒充交齐。

### collaboration-38

当未交齐或未正式交回的核价退回后重新安排时，系统应让具名接手人按本轮范围继续核价 [[collaboration-5](#collaboration-5)]，只允许经本人复核仍与当前依据、版本、人员一致的凭据 [[procurement-14](procurement.md#procurement-14)] 计入交付，保留原记录且不改变对客责任。

### collaboration-39

当已交回的票又有待核补件时，工作项应把上次核定内容与尚未采信的更正分开，指明本次处理人和有权核对的入口，继续暂停受影响的依据 [[inquiry-11](inquiry.md#inquiry-11)]。

### collaboration-40

当销售核对已存稿的送选资格时，系统应只在当前有可选的未来交回时间且早于稿件失效和客户回复期限时提供送选入口 [[collaboration-26](#collaboration-26)]，无解时保留原期限、跟进责任和处理途径 [[collaboration-3](#collaboration-3)]。

### collaboration-41

当历史交接与新工作并存时，系统应在本人入口独立展示当前可办事项、负责人和期限 [[collaboration-30](#collaboration-30)]，保留可查的历史凭据和未保存输入，新到的待接事项不被旧结果遮挡。

### collaboration-42

当同一人跨端调整内部稿 [[collaboration-25](#collaboration-25)] 时，系统应保留最后同步的内容，拒绝以旧窗口的编辑或旧预览覆盖更新，指出冲突及重新核对的途径。

### collaboration-47

当整票依据改变时，系统应仅在本人授权、所改回价的核价依据和该稿版本仍一致时，供本人对照取回已同步的人工输入 [[collaboration-42](#collaboration-42)]，仍须按当前条件预览确认。

### collaboration-48

当经办人打开或停留在工作入口时，系统应按当前身份与实际责任 [[collaboration-3](#collaboration-3)] 呈现本人待接、需办、等待和已办的事项及办理入口，更新时不得覆盖正在核对的输入或替人确认。

### collaboration-49

当同票从来件进入询价或收到补件时，工作项应结合可查的原件和未决事项 [[intake-13](intake.md#intake-13)]，说明本人的下一决定、尚待谁履行和何时再查，给出可调整的复查时间并区分登记、同用途核实和对客承诺。

### collaboration-50

当经办人办理协助核价时，工作项应从当次范围 [[collaboration-37](#collaboration-37)] 指向可关联的原件 [[procurement-16](procurement.md#procurement-16)]、仍待本人核对的回价或确切阻断，正式交回后让销售从同票进入定价 [[collaboration-25](#collaboration-25)]。

### collaboration-53

当对客主责核对待采信的改重原话 [[collaboration-39](#collaboration-39)] 时，工作项应列明暂停的核价与对应稿件，仅在单一同票重量、授权、原核价和新旧适用条件均可核对时，按原计价口径 [[procurement-1](procurement.md#procurement-1)] 展示有条件的成本差额，禁止据此恢复旧稿或替代新核价。

### collaboration-55

当已接手人提前退回核价 [[collaboration-38](#collaboration-38)] 时，系统应让对客主责从本票查到当时已核、仍待核、未能辨明的数量及退回理由，未获准查阅的原件不得因交接而公开。

### collaboration-56

当具名核价协助 [[collaboration-37](#collaboration-37)] 尚在待接或办理时，系统应在比选与定价入口提示本次交回进度，暂停按零散回执存稿，仅交整份方案的受托人在本轮核齐后可拟价 [[work-5](work.md#work-5)]，保留没有在办协助的独立定价 [[pricing-1](pricing.md#pricing-1)]。

### collaboration-57

当交回依据不再全部有效时，工作项应区分历史交回与当前可用结果 [[collaboration-50](#collaboration-50)]，明确待核原因和责任，禁止把上次完成表达成当前核价完成。

### collaboration-58

当有权人查看核价依据或选稿回执时，工作项应按当时核价回执展示获准的原报价和逐份补证 [[pricing-7](pricing.md#pricing-7)] 及当时适用结论，跨页复查仍指向本人点选的同一版本，版本不符或不可见时明确缺证，不得以其他原件替代。

### collaboration-60

当同票补件在登记中到达时，收件台应允许本人就地核对新原件与尚未保存的手填值 [[collaboration-48](#collaboration-48)]，只在主责、登记对象和可核对来源仍一致时保留输入供对照，冲突输入不得覆盖新候选，旧勾选及核价授权不得自动沿用 [[intake-9](intake.md#intake-9)]。

### collaboration-62

当本人打开一项询价工作时，页面应把本次需要阅读的业务事实、影响本人判断的原因和决定的实际后果放在办理入口旁 [[collaboration-48](#collaboration-48)]，区分接手、核实、交回和选用。

### collaboration-63

当本人等待他人核实更正时，页面应指出当前跟进人和本人的继续条件 [[collaboration-39](#collaboration-39)]，只对有权读取且可定位的原件提供核对入口 [[evidence-3](evidence.md#evidence-3)]。

### collaboration-65

当值班人、销售或采购预览本票办理时，页面应把本次影响判断的业务内容与确认后果 [[collaboration-62](#collaboration-62)] 放在前面，原件指纹、内部关联标识和校验版本按需展开，完整保留补证是否适用的结论 [[procurement-9](procurement.md#procurement-9)]。

### collaboration-67

当经办人安排来件跟进时，系统应保留本人所定时刻与原回复期限 [[collaboration-3](#collaboration-3)]，到点后持续突出人的未办事项，改期或新进展后显示新安排或待办，后台续查 [[collaboration-4](#collaboration-4)] 只作为系统检查记录，不得视为人工处理或对外联系。

### collaboration-68

当经办人查看本次操作结果时，页面应按本人和操作对象区分整票责任、协助责任及各自的完成范围 [[collaboration-62](#collaboration-62)]，换人、换票或依据改变后不得将旧提示作为当前结果。

### collaboration-69

当有权人核对采购或拟选稿时，界面应按本次原件列明计费重的取值依据 [[procurement-4](procurement.md#procurement-4)]、币种与计价单位、补证适用范围和未定风险，区分影响估算 [[collaboration-53](#collaboration-53)] 与本轮实际核价，同一份回价不得重复分类为已估和未估。

### collaboration-72

当采购准备交回时，页面应区分本轮费用核对与本票直飞证据的范围 [[procurement-18](procurement.md#procurement-18)]，在对应回价和交回前向接手人提示相符但未关联的证明，按客户限制说明能否先交回，未采用时仅传递有权共享的结论，不得据此承诺直飞。

### collaboration-73

当经办人准备、复核或查阅内部稿时，系统应分别说明客户原话、本次路线依据和对客主责仍需取得的确认 [[collaboration-68](#collaboration-68)]，区分货好时间、回价期限与内部稿期限，内部选用不构成客户同意。

### collaboration-74

当交接退回时，原负责人应能从列表识别仍待本人处理的事项，在办理处看见退回方、原话、原有进度和未变的期限 [[collaboration-55](#collaboration-55)]。

### collaboration-76

当跟进时间到了而收件清单已过时或有缺件时，收件台与本人待办应就近说明最后可核对的范围 [[intake-3](intake.md#intake-3)]、可能遗漏的新信和核对办法，不能据此断定客户未回复。

### collaboration-77

当从邮件摘取原话登记时，经办人应能辨别文字是否已经用于另一字段、纠正选错的片段并主动决定哪些内容已核实，摘录本身不代表确认。

### collaboration-78

当双方核对送选范围时，页面应区分已核实的客户原话、送选人意见、本轮其他仍有效的核价及其时效、成本和路线差异 [[collaboration-73](#collaboration-73)]，不能把比较对象当作可一并选用的稿件。

### collaboration-80

当同事选稿或交回时，送选人即使展开只读对照仍须能获知办理结果 [[collaboration-78](#collaboration-78)]，切换到历史稿也应按所看版本的路线校对。

### collaboration-81

当首次回复或承诺反馈已到期时，办理处应明确提醒对客负责人立即核对跟进 [[collaboration-74](#collaboration-74)]，原时限与核价交回时间分别显示，不能把等同事当作回复客户。

### collaboration-82

当查看已失效的稿件时，界面应在历史正文附近标明不能沿用、当时的毛重和计费重 [[collaboration-80](#collaboration-80)]，保留原文而不把旧条件当作当前可执行的方案。

### collaboration-84

当核价人交回结果时，核价人和有权接收的销售应能分别核对每份核价回执所据的费用、时效与路线限制和个人说明，修改说明不得改变、代替或截去回执事实或扩大未关联资料的可见范围。

### collaboration-85

当已完成本次内部选用练习时，双方应能区分练习终点与对客人仍应核对的期限、回复记录和联系情况，不能凭未登记就认定从未联系或要求代办人回复客户 [[collaboration-81](#collaboration-81)]。

## 验证

### collaboration-12

当在隔离邮箱变换主责及授权并切断模型时，系统验收应核对身份与真实调用 [[collaboration-1](#collaboration-1)]、在途失效及各角色可见范围 [[collaboration-2](#collaboration-2)]。

### collaboration-13

当后台竞争、重启及用户接手交错时，集成验收应核对每一事项归属 [[collaboration-3](#collaboration-3)]、检查次数与下一期限 [[collaboration-4](#collaboration-4)]、独立协助与交回依据 [[collaboration-5](#collaboration-5)]。

### collaboration-14

当手办新信、改重和指定选用时，系统验收应按原始证据核对每项沿用与失效 [[collaboration-6](#collaboration-6)]、授权批次和金额 [[collaboration-7](#collaboration-7)] 及旁观票不变。

### collaboration-15

当使用不同角色、终端和新旧工作区交替办理时，系统验收应逐项核对原话和范围 [[collaboration-8](#collaboration-8)]、并发及停止 [[collaboration-9](#collaboration-9)]、页面落点 [[collaboration-10](#collaboration-10)] 和重开后的实际结果 [[collaboration-11](#collaboration-11)]。

### collaboration-17

当切换总览、询价和来件时，集成验收应比对实际提供的工具、越界提议、逐问缺口及页面指向 [[collaboration-16](#collaboration-16)]。

### collaboration-19

当多个事项跨午夜且复查与到期不同步时，集成验收应按来件时间逐问比对期限、复查和选定范围 [[collaboration-18](#collaboration-18)]。

### collaboration-21

当用户同时提出原文定位、连续限制和其他请求时，集成验收应逐段核对限制与缺口、两处可见原文、页面回执及未变化的业务事实 [[collaboration-20](#collaboration-20)]。

### collaboration-23

当同一条核对含原件展示与其他问题时，集成验收应对照原话分别核实展示依据、实际落点和其他答复，并验证只问出处、撤回展示及无效指向不改变页面 [[collaboration-22](#collaboration-22)]。

### collaboration-31

当从已交回的两轮价格在桌面及窄屏改价时，集成验收应复算两种差额 [[collaboration-24](#collaboration-24)]，核本人编辑接续、过期、独立保存和未改对象 [[collaboration-25](#collaboration-25)]。

### collaboration-32

当销售送选、采购接手或说明原因退回时，系统验收应核对受邀人及范围 [[collaboration-26](#collaboration-26)]、每次责任变化 [[collaboration-27](#collaboration-27)] 和两端实际显示、剩余责任及回执 [[collaboration-30](#collaboration-30)]。

### collaboration-33

当旧入口、他稿、双端重交或中途故障干预选用时，集成验收应对照实际作用、未选版本和唯一事务 [[collaboration-28](#collaboration-28)]，另核停权、过期、改重或替补时失效与恢复 [[collaboration-29](#collaboration-29)]。

### collaboration-35

当核对升级和暂停送选时，集成验收应比对历史回执、恢复后的在途工作和已有记录的回退保护 [[collaboration-34](#collaboration-34)]。

### collaboration-43

当撤去首家、恢复、调整顺序或加入同号回价时，集成验收应对照卡片、原件、指代、送选与回执中的同一对象和歧义处理 [[collaboration-36](#collaboration-36)]。

### collaboration-44

当两种关联顺序下漏挂、只核一份或核完退回后重新接手时，系统验收应比对范围和排除依据 [[collaboration-37](#collaboration-37)]、实际交付、原回执和接续责任 [[collaboration-38](#collaboration-38)]。

### collaboration-45

当收到更正、时限临近或在途稿件失效时，系统验收应核对原值与待核依据 [[collaboration-39](#collaboration-39)]、合法时间边界 [[collaboration-40](#collaboration-40)]、历史与真实待接入口及退回后再办 [[collaboration-41](#collaboration-41)]。

### collaboration-46

当跨端连续改价、改理由、另一窗口预览前后同步或另一份回价撤下后再交齐时，系统验收应核对本人历史输入的取回范围 [[collaboration-47](#collaboration-47)]、冲突提示和实际存稿 [[collaboration-42](#collaboration-42)]。

### collaboration-51

当一票在值班、销售和采购之间流转时，系统验收应从没有预建询价的收件开始，逐岗核对等待和接手 [[collaboration-48](#collaboration-48)]、澄清和更正 [[collaboration-49](#collaboration-49)]、交回和再核 [[collaboration-50](#collaboration-50)]、指定稿回执与未完回复 [[collaboration-30](#collaboration-30)]，核实旁观票不变。

### collaboration-52

当同一票遇到重复到件、拒接、部分退回、复查超时或撤权时，集成验收应核对各人的继续入口 [[collaboration-48](#collaboration-48)]、唯一责任 [[collaboration-3](#collaboration-3)]、退回时的交付缺口 [[collaboration-55](#collaboration-55)] 和各次检查的实际结果 [[collaboration-4](#collaboration-4)]。

### collaboration-54

当补件只改重量、同时修改其他条件、超出适用档或使必需的直飞补证不再适用时，集成验收应核对有条件差额的可见范围和缺口 [[collaboration-53](#collaboration-53)]，对照正式重量、回执和未改稿件。

### collaboration-59

当三岗经历补证和改重时，系统验收应核对交回前的存稿边界 [[collaboration-56](#collaboration-56)]、改重前后核价人的进度 [[collaboration-57](#collaboration-57)] 和不同岗位从工作项及选用回执查验的原件 [[collaboration-58](#collaboration-58)]，覆盖跨岗更新期间的明确定位、补证失效和不受影响的独立报价。

### collaboration-61

当已手填并勾选后收到补件或发生交接时，系统验收应核对原件、表单、重选范围、实际登记和不同经办人之间的隔离 [[collaboration-60](#collaboration-60)]。

### collaboration-64

当三岗从收件办到内部选用时，系统验收应按每岗首见说明逐项对照确认后的真实责任和结果 [[collaboration-62](#collaboration-62)]，在更正到达后分别核对等待人和办理人的可见原件及入口 [[collaboration-63](#collaboration-63)]。

### collaboration-66

当按来信核对付款人和客户原话并逐份核价时，系统验收应分别对照预览中可直接阅读的业务内容、可展开的来源信息 [[collaboration-65](#collaboration-65)] 和实际办理结果。

### collaboration-70

当关闭页面经历多次计时、改期、换人和收到新信时，系统验收应按角色比对工作列表、收件详情、系统记录和未变的客户期限 [[collaboration-67](#collaboration-67)]，另验同一浏览器切换身份与协助未交齐时的实际提示 [[collaboration-68](#collaboration-68)]。

### collaboration-71

当对原件改重前后两轮核价及指定稿选用进行复演时，集成验收应独立复算重量、单票金额和差额，逐项核对原件、补证、预览、未纳入集合及实际选择 [[collaboration-69](#collaboration-69)]。

### collaboration-75

当三岗核对退回、部分核价、补证取舍和内部选用时，集成验收应覆盖退回后本人续办 [[collaboration-74](#collaboration-74)]、未关联与正式采纳两条路径的依据和可见范围 [[collaboration-72](#collaboration-72)]、预览与回执中的未定责任 [[collaboration-73](#collaboration-73)]，并核对成功提示出现时下一项操作仍可辨认和办理。

### collaboration-79

当收件迟到并需继续办理时，系统验收应核对个人提醒与旧清单同时出现、补件到达和恢复核对后的变化 [[collaboration-76](#collaboration-76)]，验证误选片段的纠正 [[collaboration-77](#collaboration-77)]，并在选用后核对同价不同稿的实际取用 [[collaboration-78](#collaboration-78)]、交回反馈和对客状态 [[collaboration-80](#collaboration-80)]。

### collaboration-83

当核价未交回而客户期限已至时，集成验收应分别核对跨过截止时刻的提示与未变的责任 [[collaboration-81](#collaboration-81)]，改重后还应核对失效历史与当前可办范围 [[collaboration-82](#collaboration-82)]。

### collaboration-86

当改写交回说明、采用或放弃补证、改重重核及选定一份稿件时，集成验收应对比交回前后回执与个人说明 [[collaboration-84](#collaboration-84)]，核对销售和选用人能从结果页判断哪一步已完成、原有回复状态和仍在谁名下的责任 [[collaboration-85](#collaboration-85)]。
