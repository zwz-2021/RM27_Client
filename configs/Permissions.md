# 操作许可

保留样例原件，复制到个人配置后再填写。只有在确认本席、编号和操作已获授权后才加入相应操作名。省略整个 `permissions` 时仍可正常接收，业务发布全部关闭。步兵和预览不填写这一节。

下面是指挥席红 6 的最小配置。操作清单为空。如只获准发指挥标记，可将空数组换成 `["mapClick"]`。更换席位或编号要重新核对许可，不能沿用旧清单。

```json
{
  "mode": "official",
  "seat": "commander",
  "mqtt": { "robotId": 6 },
  "permissions": { "robotId": 6, "actions": [] }
}
```

| 席位与接入编号 | 配置名 | 用途 |
| --- | --- | --- |
| 重装 1 或 101 | `customControl` | 重装控制器 |
| 重装 1 或 101 | `assembly` | 装配开始、确认和取消 |
| 重装 1 或 101 | `exchange17mm` | 17 mm 普通兑换 |
| 重装 1 或 101 | `exchange42mm` | 42 mm 普通兑换 |
| 重装 1 或 101 | `confirmRespawn` | 确认免费复活 |
| 重装 1 或 101 | `immediateRespawn` | 付费立即复活 |
| 重装 1 或 101 | `remoteAmmo17mm` | 17 mm 远程补弹 |
| 重装 1 或 101 | `remoteAmmo42mm` | 42 mm 远程补弹 |
| 重装 1 或 101 | `remoteHeal` | 远程回血 |
| 指挥 6 或 106 | `mapClick` | 大地图指挥标记 |
| 指挥 6 或 106 | `sentryMode` | 准备阶段选择哨兵控制方式 |
| 指挥 6 或 106 | `sentryControl` | 哨兵干预 |
| 指挥 6 或 106 | `dartTarget` | 选择飞镖目标 |
| 指挥 6 或 106 | `dartGate` | 飞镖闸门 |
| 指挥 6 或 106 | `dartLaunch` | 飞镖发射确认 |

重装按两季兼容约定用操作 0 开始装配，并显式填入选定的 1～4 级。确认用操作 1，取消用操作 2，均填本次难度。战亡后只允许在撤离时限内核实后取消。指挥席在三分钟准备阶段以空中编号主动选择哨兵方式，仅填 `sentry_control`，自动显式写 0，半自动写 1。自检开始后不再受理。装配和哨兵状态的查看、时限核对以及获准的哨兵干预各自独立。

身份有效后按 F6 查看本机已登记的清单。UI 从 `operationPermissions` 读取 `configured`、`protocolReady` 和 `protocolGap`。上表 15 项均已接通协议入口，仍需单独核对授权和业务条件。提交时还要通过各自的业务检查。

程序按源码中的操作清单 `libs/domain/OperationGrants.h` 逐项核对。配置名区分大小写，未知、重复、跨席和编号错配都阻止启动连接。切换 `official` 与 `simulation` 不改变清单。

此处记录的是本机允许发起的操作范围。实际操作还要满足身份、阶段、数据时效和业务条件，结果以裁判系统或设备反馈为准。收到数据或 MQTT 确认都不能证明已获得操作权限。通用键鼠、步兵性能选择和机关激活沿用官方侧入口。

## 重装装配

有本席授权并在个人配置登记 `assembly` 后，从工作台“重装装配”选择操作。每次先点“已核实现场，检查条件”，再看清难度和操作名点“确认发送”。点选、同步回填或重新打开页面都不会发布。失败会显示首个阻断原因，纠正后重新核实。失焦、断线、换局、切席后重新输入。

- **开始装配** 选 1～4 级。核实装配区已激活、对方未占用本档。等待核心报告可选上限、位置和未放入状态。一级允许尚无成功记录，其他档需上一级已完成。
- **确认装配** 核对本机请求的难度、到位和所需步骤。中途接入时按现场实际难度选择。检卡中断连续 15 秒会导致失败。三级、四级分别核对两轴，四级还要核对双核心到位后 45 秒总窗和步骤 2、3、5、6 各自 5 秒间隔。确认后不得再干预单元。确认失败才填写失败时刻，至少等待 1 秒。
- **取消装配** 核实本次仍需取消并允许回收。抓取后战亡需手动取消，按比赛时钟填写实际战亡时刻，15 秒内撤离。战亡和确认失败均填写比赛已用毫秒，剔除暂停时间。不能用本机收到通知的时间代替。

本机显示 MQTT 已确认后，仍要核对核心实际动作。下方“科技核心运动状态”分列本局最近结果和进入缓冲通知，不能据通知推定是哪一笔请求成功。

## 重装单次输入

在已获准且已隔离机械动作的环境，给重装本机配置登记 `customControl`。等本席身份、正局号、比赛阶段和未暂停状态有效，在总览输入十六进制字节，点“核对字节”，比对长度与内容后点“确认发送一次”。留空代表显式零字节，不能夹杂非十六进制字符或超过 60 字节。修改、失焦或换局须重新核对。

UI 可先调 `inspectHeavyControl(hex)`，再在 `canSendHeavyControl` 有效且操作手确认后调用 `sendHeavyControlOnce(draftContext, hex)`，读取返回说明。手动提交不排队，不重试。不得将未确认格式的字节直接用于机器人动作。

## 重装有线控制器

在重装总览填写自备电脑上实际的 COM 号与波特率，按设备选择数据位（7/8）、校验（无/奇/偶）及停止位（1/2），点“只读打开”。选框初值 8N1 仅为编辑起点。程序不启用软硬流控，不向串口写数据。收数时显示累计字节与距上次收数的毫秒数，点“关闭串口”或停止数据源会释放端口。出错后检查 Windows 错误码、占用、驱动和接线，再手动打开。

重装窗口的 `controller` 提供 `open(name, baud, dataBits, parity, stopBits)`、`close()`、`busy`、`online` 和 `status`。串口打开不证明设备在线或控制帧有效。采集接口 `libs/application/ControllerPort.h`只交付二进制分段。队内确认成帧、校验、静默判据和机端保护后，才能接入完整帧。当前不自动转发串口内容，手动单次输入独立确认。

## 指挥标记

指挥席已获准后登记 `mapClick`，在总览点“标记草稿”。指定己方地面编号用逗号分隔，亦可选两种广播。选类型和地图米值或对方地面编号，核对后点“确认发送标记”。当前指定列表限同方 1、3、4、7（蓝方加 100）且不重复，实际目标资格与投递需现场核对。广播及未选模式的可选字段省略，待确认官方兼容性。

先调用 `checkMapDraft` 核对，操作手确认后把相同参数交给 `sendMapClick`（范围 0–2，类型 1–4，目标 1/2）。非空返回值是本地拒绝原因，空串表示已提交。`commandStates.mapClick` 含本地请求号 `requestId`、传输 `delivery`、业务观察 `observation`、`detail` 和显示文本 `text`。收 MQTT 回执仅代表传输确认，3 秒观察期限内收到相同内容只标 `observed`。不同内容仍显示在场地页，未知结果不自动重试。

## 哨兵控制方式

在指挥席 6 或 106 的个人配置中，确认获准后将 `sentryMode` 加入本席 `permissions.actions`。连接后看总览上方的“哨兵控制方式”。准备阶段主动点“自动”或“半自动”，检查确认按钮的名称，再点“确认选择”。再点同一方式可以撤销未提交的选择。切页、失焦、换局、暂停或到达自检阶段须重新核对，截止后不能再提交。

不选择就不发送。按规则未选开赛默认自动，界面仍以实际下行为准。观察“本机选择”和“实收”两栏，MQTT 回执只说明传输。即使两栏相符也不能确定由本机触发。同步被拒订、过期或没有方式字段时核实官方端。此许可不含干预。

本地联调时两端选择相同的空中编号。模拟器网页的“MQTT 下行补充控制”有独立的“哨兵控制方式同步样本”。点“0 自动”或“1 半自动”再保存，每秒发送一次。留空保存空包可观察缺项，清除样本会停发。客户端的上行选择只进入模拟器观察记录，不会自动修改这份下行样本。

## 哨兵干预

指挥席登记 `sentryControl` 后，在总览展开“核对干预费用”。选择 1、3～12 号指令，逐项核对本局的控制方式、金币、存活、补给条件、复活资格或姿态冷却。1、3、6 号需填写现场原价（整金币，不含干预附加费）。按实际方式确认条件，再点“确认干预”。手动核对不会替哨兵选择方式。有[可核对的实收方式](../handbook/UiData.md#指挥席哨兵方式)时，确认的方式与其冲突将被拦截。同步失效或无法归属时，仍需指挥手在官方端核实实际方式。

`sendSentryControl(draftContext, commandId, verifiedMode, baseCoins, conditionsChecked)` 的方式填 `automatic` 或 `semiAutomatic`，其他指令的原价填空字符串。每次确认只使用一次，非空返回值说明拒绝原因。`sentryCommandStates[指令号]` 分开保留不同指令的提交、传输和观察状态。实收 `resultCode` 显式 0 表示该指令成功，非零表示失败。缺码或超时保持未知，不能凭同号反馈推断发起席。

## 重装复活

免费复活使用 `confirmRespawn`，立即复活使用 `immediateRespawn`。总览按实收读条、许可和余额显示可核对的一项，先核对价格或免费条件，再点“确认复活”。条件变化、换局或失焦会撤回本地确认。付费只认服务器当前报价，即便本地规则估算不同。

UI 读取 `respawnOffer` 后冻结当次 `draftContext`、`key` 和 `price`，确认时调用 `requestRespawn(context, key, price)`。免费报价为空字符串，付费传十进制整金币字符串。非空返回值是拒绝原因。通过 `commandStates[key]` 分开查看传输与存活同步，进度读满和 MQTT 回执都不能认定已存活。

## 普通兑换

重装按实际获准的口径登记 `exchange17mm` 或 `exchange42mm`。在总览填写**本次发数**，点对应口径核对报价。17 mm 每 10 发 10 金币，42 mm 每 1 发 10 金币。按官方记录填写本局该口径**全队还能兑换的发数**，包括本次。不能用自己的余弹、增益数值或全队上限代填。核实已在允许兑换的增益点且当前口径有资格，点“已核实增益点和额度”，再确认兑换。缺少依据时保留报价即可。

UI 线程先用 `checkAmmoExchange(calibreMm, rounds)` 核价，确认后调用 `requestAmmoExchange(draftContext, calibreMm, rounds, teamRoundsLeft, fieldConfirmed)`。口径传整数 17 或 42，两个发数传十进制文本，最后一项仅在现场已核实时传真。空串表示已提交，其他文字为本地拒绝原因。通过 `commandStates.exchange17mm` 或 `commandStates.exchange42mm` 观察后续同步。当前允许发弹量没有口径和请求号，数值吻合也要核对官方账目。两种口径共用等待状态，未知结果不自动重发。

## 远程补弹

重装按授权口径登记 `remoteAmmo17mm` 或 `remoteAmmo42mm`。在总览确认本机脱战、允许远程补弹、单机余量与本方金币均已同步。填写本局对应口径**全队剩余额度**，选择口径核对，再确认显示的发数和金币。17 mm 一次 100 发、42 mm 一次 10 发，每次 150 金币。全队额度按官方记录核实，模拟联调可查模拟器重装场地卡。

UI 调 `reviewRemoteAmmo(calibreMm, teamRoundsLeft)`，输入口径整数和额度文本。返回 `error` 时不提交。核实 `rounds`、`coins` 后用返回的 `context`、`calibreMm`、`teamRoundsLeft` 原样调用 `requestRemoteAmmo`。空串表示已提交。查 `commandStates.remoteAmmo17mm` 或 `commandStates.remoteAmmo42mm`，`delayRemainingSeconds` 是距最早可能生效的估计秒数。归零仍要等实收，未知结果请先核对官方记录，程序不自动补发。

## 远程回血

重装获准后登记 `remoteHeal`。在总览查看远程回血的费用和按当前基地、血量上限估算的效果，点“核对远程回血”，确认本次金额。费用会随比赛时间变化，报价改变后须重新核对。操作要求本机存活、脱战、获准远程回血且余额充足。

UI 在同一线程调用 `reviewRemoteHeal()`。有 `error` 就显示原因，操作手核对后按原值调用 `requestRemoteHeal(context, coins)`，空串表示已提交。观察 `commandStates.remoteHeal` 和动态血量。请求传基准 60%，服务器按生效时的后勤和血量条件结算。成功确认后 6 秒内战亡则失效，不退金币。单次血量增加不能证明来自本次兑换。

## 选择飞镖目标

指挥席获准后登记 `dartTarget`。在总览的飞镖状态下试选目标，核对后点击“确认选择”。仅试选不会发布。比赛进行中、未暂停且已确认闭闸时可更换目标，申请不附带开闸或发射。

UI 线程用 `dartTargets` 的下标加一得到目标编号，试选时保存 `draftContext`，用 `checkDartTarget(target)` 读条件。确认时调用 `selectDartTarget(context, target)`，返回空串表示已提交。查看 `commandStates.dartTarget` 的传输状态和后续同步，实际目标仍看 `dartReading.target`。换局、重连或身份失效后重新试选。

## 同次开闸命中后改选

目标仍是前哨站且闸门已开启时，试选一个基地目标。取得本次完全开启的比赛已过秒数，核实己方在本次开闸期间已命中前哨站，且尚未改选，再确认。此项也需要 `dartTarget`。每次开启只允许一次改选。上次提交结果不明时，先核对官方记录。

UI 用 `dartTargetAction(target)` 区分普通选择 `select` 和本项 `retarget`，空串表示暂不提供入口。确认时用 `retargetDartAfterHit(context, target, openedAtSeconds, verifiedOutpostHit, verifiedUnused)`，时刻传十进制文本，最后两项分别为当次命中与未用改选机会的核实结论。结果仍看 `commandStates.dartTarget`。

## 申请开闸

指挥席获准后登记 `dartGate`。先看总览的实收目标和闸门，向官方端核实实际剩余机会和冷却。仅选择核实过的剩余次数，确认无冷却后点开闸。首次关闸后冷却 15 秒。没有可靠依据时不要提交，限时及机会由官方系统判定。

UI 线程用 `dartReading.targetId` 和试核时的 `draftContext` 调用 `openDartGate(context, target, remaining, cooldownClear)`。后两项是现场核实的剩余次数和当前无冷却结论，负数表示未核实次数。返回空串表示已提交。查看 `commandStates.dartGate` 和后续 `dartReading.gateCode`，0 为关闭、1 为开启中、2 为已开启。缺项、过期或无效时无对应编号。`generatedCount` 只表示累计产生次数，`reviewOpening` 只用于展示核对入口。

## 单次发射确认

指挥席登记实际获准的 `dartLaunch`。在总览核对实收目标和已开启门态。只有能从官方记录确认本次完全开启的比赛已过秒数、当前仍在 30 秒发射窗内及实际余镖时才填写。点“已核实当前窗口与余镖”，再次核对目标，点“确认发射一次”。没有正式记录时保持未知。不可用开闸申请时刻或门态收包时间代替完全开启时刻。

UI 线程调用 `confirmDartLaunch(context, previousId, target, openedAtSeconds, remainingDarts, confirmed)`。核实时保存 `draftContext`、`commandStates.dartLaunch.requestId`（首次用字符串 `"0"`）和 `dartReading.targetId`。秒数和枚数填十进制文本，最后一个参数仅在操作手主动确认时为真。空串表示已提交。结果查 `commandStates.dartLaunch`，MQTT 回执不能证明实际发出，先核实上次结果再操作。
