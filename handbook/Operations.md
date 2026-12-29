# 接入操作与结果

先按[操作许可和工作台步骤](../configs/Permissions.md)核对实际席位、编号和逐项许可。示例里的 `vm` 是工作台注入的 `viewModel`，只在当前[工作台生命周期](UiData.md#工作台对象何时失效)内有效。所有调用在 UI 线程进行。

| 按哪个属性展示 | 可接的内容 | 需要防止的误操作 |
| --- | --- | --- |
| `vm.infantrySeat` | 两台步兵均只接数据、地图查看与连接管理，性能看 `vm.performanceReading`，机关看 `vm.runeReading` | 不显示操作许可、F6、控车、性能提交或机关激活，准备期也不例外。两种环境业务零发布。 |
| `vm.heavySeat` | 重装控制、装配、兑换、复活、补弹、回血 | 初次无许可。装配由操作手选本次难度，不使用步兵性能选择。 |
| `vm.commanderSeat` | 指挥标记、哨兵方式、哨兵干预、飞镖 | 初次无许可。方式选择和赛中干预分开授权，不替其他席位提交。 |

三席均不提交底盘或发射机构性能。正式与模拟共用操作流程，不能按地址、环境或是否能收到下行推断权限。

## 从核对到提交

1. 枚举 `vm.operationPermissions`，按 `key` 和 `title` 展示本席项目。`configured` 表示本次会话的本机登记，`protocolReady` 表示协议入口已实现，`protocolGap` 说明缺口。步兵列表为空。重装和指挥的 F6 调用 `vm.requestBusinessAction()` 查询许可，结果在 `vm.actionFeedback`，不发布。
2. 绑定 `vm.sessionReading.accessErrors[key]` 展示公共阻断原因，主动查询可用 `vm.operationAccessError(key)`。空串时仍需核对各项业务条件。开始填写时保存 `vm.draftContext`，只当作不透明字符串使用。空串或变化时丢弃旧输入和确认结果。提交前会话再次校验。
3. 只有用户核对并主动确认后才调用一次发送方法。**离散操作**返回空串表示已提交，非空为本地拒绝原因。发生拒绝时保留该提示，不能把上次成功的状态当成本次结果。单次控制的返回值另见下表。
4. 按许可键查 `vm.commandStates` 最新一项，缺键表示当前没有可引用的提交。`requestId` 是本地十进制字符串，仅用于本机关联。每次显示都检查当前代次和请求号。失焦、身份变化、换局、断线重连后重新核实条件，禁止自动补发旧操作。暂停位变化（含缺失）和进出五秒倒计时也会作废草稿。本局已发请求保留，恢复后重新打开任务、核实资格。

带许可的会话在定时更新和实际提交前复核本机设置。若文件已修改、被删除或无法读取，清除许可和旧草稿，仍可查看已提交的请求。提示操作手「断开并重选」，重新核对设置。数据源重启、文件改回原样都不能恢复本次会话的发送许可。

### 两次点击完成一次远程回血申请

下面的组件用于获准的重装席。第一步只取得当时报价，第二步取走这份报价并提交，防止重复点击。由父页面绑定 `vm: root.viewModel`。

```qml
import QtQuick
import QtQuick.Controls
import RM27.Client 1.0

Column {
  id: panel
  required property ClientViewModel vm
  property var quote: null
  property string feedback: ""
  readonly property var latest: vm.commandStates.remoteHeal
  visible: vm.heavySeat

  Connections {
    target: panel.vm
    function onDraftContextChanged()
    {
      panel.quote = null
      panel.feedback = ""
    }
  }
  Button {
    text: "核对远程回血"
    enabled: panel.vm.draftContext.length > 0
             && panel.vm.sessionReading.accessErrors?.remoteHeal === ""
    onClicked: {
      const q = panel.vm.reviewRemoteHeal()
      panel.quote = q.error ? null : q
      panel.feedback = q.error || ("本次费用 " + q.coins + " 金币")
    }
  }
  Label { text: panel.feedback }
  Button {
    text: "确认申请一次"
    enabled: panel.quote !== null && panel.quote.context === panel.vm.draftContext
    onClicked: {
      const q = panel.quote
      panel.quote = null
      const reason = panel.vm.requestRemoteHeal(q.context, q.coins)
      panel.feedback = reason || "已提交，等待同步"
    }
  }
  Label { text: panel.latest ? "最近一笔 " + panel.latest.text : "" }
}
```

## 选择入口

以下用 `ctx` 表示核对时保存的代次。十进制文本不要用浮点数转写。`checked` 代表操作者已核实相应条件，不能硬编码。每个许可键对应的工作台步骤和字段取值见[操作许可](../configs/Permissions.md)。

| 许可键 | 核对与提交 | 参数与结果 |
| --- | --- | --- |
| `customControl` | `vm.inspectHeavyControl(hex)` → `vm.sendHeavyControlOnce(ctx, hex)` | 原样核对 0～60 字节的十六进制文本。空串是有意发送零字节。核对返回 `ok`、`detail`。检查 `vm.canSendHeavyControl`，发送方法直接返回提示文本。此通道使用 QoS 0，结果不走离散回执。 |
| `confirmRespawn`、`immediateRespawn` | `vm.respawnOffer` → `vm.requestRespawn(ctx, key, price)` | 保存报价中的许可键和价格。免费价格为空串，收费为整金币文本。观察实际存活状态。 |
| `exchange17mm`、`exchange42mm` | `vm.checkAmmoExchange(mm, rounds)` → `vm.requestAmmoExchange(ctx, mm, rounds, teamLeft, checked)` | 口径为整数 17 或 42。本次发数和本局该口径全队剩余额度为十进制文本。还要核实增益点与当前资格。 |
| `remoteAmmo17mm`、`remoteAmmo42mm` | `vm.reviewRemoteAmmo(mm, teamLeft)` → `vm.requestRemoteAmmo(ctx, mm, teamLeft)` | 有 `error` 就停下。核实发数和费用后按返回的 `context`、`calibreMm`、`teamRoundsLeft` 提交。 |
| `remoteHeal` | `vm.reviewRemoteHeal()` → `vm.requestRemoteHeal(ctx, coins)` | 提交核对时返回的代次及金币文本。报价变化时重新核对。 |
| `mapClick` | `vm.reviewMapDraft(ctx, scope, ids, style, icon, type, x, y, opponent)` → `vm.sendMapClick(ctx, scope, ids, style, icon, type, x, y, opponent)` | 不预选。核对返回的 `error` 与 `vm.sessionReading.mapClickError` 均为空。范围 0 指定、1 广播不含哨兵、2 广播含哨兵。指定时用逗号分隔编号。图标类型 1～4，目标类型 1 坐标、2 敌方编号。X、Y 用场地米值文本。 |
| `sentryControl` | `vm.sendSentryControl(ctx, id, mode, baseCoins, checked)` | 指令 1、3～6。方式为 `automatic` 或 `semiAutomatic`。1、3、6 填不含附加费的原价文本。 |
| `sentryControl` 姿态 | `vm.reviewSentryTiming(id, postureMs, poweredMs, sinceSwitchMs)` → `vm.sendSentryPosture(ctx, id, mode, checked, postureMs, poweredMs, sinceSwitchMs)` | 指令 7～12，填该姿态累计、该姿态强化累计、距上次生效的毫秒文本。未知留空，核实依据后才可确认。 |
| `dartTarget` | `vm.dartTargetAction(target)`、`vm.checkDartTarget(target)` → `vm.selectDartTarget(ctx, target)` | 目标 1～5。普通选择对应 `select`，闭闸后按实收目标核对。 |
| `dartTarget` 改选 | `vm.retargetDartAfterHit(ctx, target, openedAt, hit, unused)` | `retarget` 时[分别核实](../apps/client/qml/components/DartRetarget.qml)同次完全开启的比赛已过秒数、命中前哨和未使用改选机会。 |
| `dartGate` | `vm.openDartGate(ctx, target, remaining, cooldownClear)` | 目标用实收编号。剩余机会是整数，冷却解除须另行核实。 |
| `dartLaunch` | `vm.reviewDartLaunch(target, openedAt, remainingDarts)` → `vm.confirmDartLaunch(ctx, previousId, target, openedAt, remainingDarts, checked)` | 保存上一笔请求号，首次传字符串 `"0"`。完全开启的比赛已过秒数与实际余镖都用十进制文本。 |
| `assembly` | `vm.checkAssemblyOrder(ctx, previousId, action, level, checked, paired, timeMs)` → `vm.submitAssemblyOrder(…)` | 保存核对时的全部参数，提交时原样传入。`previousId` 取上笔装配请求号字符串，首笔用 `"0"`。`start`、`confirm`、`cancel` 分别发操作 0、1、2，均带实际等级 1～4。 |
| `assembly` 时限 | `vm.reviewAssemblyTiming(ctx, rule, firstMs, secondMs, step)` | 只读核对。同次动作的时间取比赛已用毫秒。 |
| `sentryMode` | `vm.reviewSentryMode(mode)` → `vm.selectSentryMode(ctx, previousId, mode)` | 指挥席 6/106 主动选择 `automatic` 或 `semiAutomatic`。核对有 `error` 就停下。显示 `label`，确认时原样传回 `context`、`previousId` 和 `mode`。查看[方式反馈和附加费](UiData.md#指挥席哨兵方式)。 |

[装配操作](../configs/Permissions.md#重装装配)的 `checked` 代表本次现场条件已核实，`paired` 仅在核实了四级双核心协作时为真。`timeMs` 为十进制字符串，重试填确认失败时刻，战亡取消填战亡时刻，其他情况传空串。确认和取消用当次难度，不能按可选上限或后勤等级代填。查看[本机请求与无编号结果](UiData.md#重装装配的请求与实收)。

[哨兵方式](../configs/Permissions.md#哨兵控制方式)只在三分钟准备阶段开始后、十五秒自检开始前选择。初始无选择，确认自动要显式写 `sentry_control = 0`，半自动写 1。客户端只编码该字段，未选择、取消、切页以及收到同步都不发。赛中干预单独核对 `vm.sentryReading.interventionError`，没有可归属的实收结果时保持未知。

## 重装有线控制器

只在重装窗口的 UI 线程借用 `controller`，换机即失效。接线、格式和停发条件见[重装有线控制器](../configs/Permissions.md#重装有线控制器)。

- `portNames()` 列出 Windows COM 名。`openBoardLink(name, baud, dataBits, parity, stopBits, header, tail, timeoutMs)` 异步只读打开。波特率和超时毫秒数为十进制文本，校验用 N、O、E，头尾各填一个十六进制字节或都留空。旧接口 `open(name, baud, dataBits, parity, stopBits)` 使用自动识别和 `defaultTimeoutMs`。重建面板时从 `settings` 回填。
- `busy` 包括打开和关闭过程，`online` 表示串口已开，`status` 显示收数和驱动错误。`validFrame` 表示当前有未过期的有效帧，`frameStatus` 和 `dataPreview` 用于人工核对。无有效帧时显示的串口末段只用于排查。
- 由操作手确认后调用 `startForwarding()`，以 `canForward` 提示可用性，以 `forwarding`、`forwardStatus` 查看结果及阻断原因。转发期间停用手动字节入口。`stopForwarding()` 退回只读，`close()` 同时释放串口，等 `busy` 变假再开。均无返回值。不可在连接、切页或恢复信号中自动启用。

## 回执与限频

- `delivery` 分为 `submitted`、`acknowledged`、`failed`。MQTT 确认只反映传输。`observation` 单独给出 `waiting`、`observed`、`confirmed`、`rejected` 或 `unknown`。`observed` 表示看到了匹配同步，仍须核对归属。`text` 用于直接展示，`detail` 保留原因。
- 主图[干预表单](../apps/client/qml/components/SentryIntervention.qml)在 QML 线程调用 `vm.reviewSentryControl(id, mode, baseCoins)`。这是现场条件满足时的试算。原价为不含附加费的整金币文本，自动计价传空。`vm.sentryCommands` 中弹量报价的 `minimumRounds`、`minimumCoins` 只代表 17 mm 最小档，不能用来代填实价。`respawn` 标明复活类指令，和其他指令一样只在 `needsCost` 为真时填写原价。读取 `baseCoins`、`surchargeCoins`、`totalCoins` 和 `balance`，金额均为金币。错误、失效或报价变化时重新核对。提交前再次核对 `context`、`previousId` 和金额，操作手主动核实资格后才能走原提交接口。
- 哨兵各指令按十进制编号字符串查 `vm.sentryCommandStates`。同编号串行。[干预结果](../apps/client/qml/components/SentryResultPanel.qml)把本机请求与 `vm.sentryResultReading.items` 的实收历史分开显示。`resultCode` 缺失时保持未知，显式 0 与缺项须区分。
- `CommonCommand` 下的不同业务共享 10 Hz 上限。`AssemblyCommand`、`RobotPerformanceSelectionCommand`、`DartCommand` 和 `SentryCtrlCommand` 各自按整条 Topic 限制为 10 Hz。当前指挥标记提交按枪手来源保持至少 500 ms 间隔。`CustomControl` 另走重装控制调度。UI 不要另建补发队列。
- 客户端从最早可能生效的时刻起观察 3 秒，`delayRemainingSeconds` 归零后仍要等实收。超时保留未知结果，请先查询官方记录。不可依据超时推断扣费、复活、开闸或物理发射。

## 改一项操作时从哪里查

先看 `libs/presentation/ClientViewModel.h` 中的参数、单位和返回值。许可定义集中在 `libs/domain/OperationGrants.h`，公共复核与提交在 `libs/application/SessionActions.cpp`。下表按文件名定位，QML 位于 `apps/client/qml/components`，会话位于 `libs/application`。

| 入口 | 页面与会话 | 结果去向 |
| --- | --- | --- |
| 装配 | `AssemblyTask.qml`、`AssemblySubmission.qml` → `SessionAssemblyOrders.cpp`、`SessionAssembly.cpp` | `vm.commandStates.assembly` 和 `vm.techCoreReading`，事件 15 不含本机请求号 |
| 哨兵 | `SentryModeControl.qml` → `SessionSentryMode.cpp`，`SentryIntervention.qml` → `SessionCommander.cpp` | 方式查 `vm.sentryReading.modeReport`，干预按编号查 `vm.sentryCommandStates`，另看 `vm.sentryResultReading` |
| 指挥标记与飞镖 | `MarkEditor.qml` → `MapClickValidation.cpp`，从 `DartDesk.qml` 进入操作，`SessionDart.cpp` 复核与提交，`DartReceipts.qml` 回看 | 提交状态查 `vm.commandStates`。收到标记或飞镖状态时单独显示实际数据 |
| 重装资源与输入 | B 进入 `SupplyTask.qml`，R 进入 `RespawnTask.qml`，经 `HeavyResources.cpp` → `SessionAmmo.cpp`、`SessionResources.cpp`，`ControllerPanel.qml`、`ManualControl.qml` → `HeavyControlInput.cpp` | 申请和报价分开。单次控制另看 `vm.heavyControlText` 和返回提示 |

编码见 `libs/protocol`。离散请求的限频、回执与超时见 `SessionCommands.cpp`，向 UI 交付的结构见 `libs/presentation/CommandStates.cpp`。
