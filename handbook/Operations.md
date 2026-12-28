# 接入操作与结果

先按[操作许可和工作台步骤](../configs/Permissions.md)核对实际席位、编号和逐项许可。示例里的 `vm` 是根窗口注入的 `viewModel`，见 [UI 接入](UiData.md)。所有调用在 UI 线程进行。步兵保持只读。指挥与重装默认没有任何操作许可。

## 从核对到提交

1. 枚举 `vm.operationPermissions`。`key` 对应配置名，`configured` 表示本机已登记，`protocolReady` 表示协议入口已实现，`protocolGap` 说明仍缺少的依据。`vm.requestBusinessAction()` 等同于工作台 F6，结果在 `vm.actionFeedback`，不会发布。
2. 在用户开始填写时保存 `vm.draftContext`。它是本次操作的代次字符串，空串或变化时须丢弃旧草稿。`vm.operationAccessError(key)` 返回公共阻断原因，空串时仍需核对各项业务条件。提交前会话会再次校验。
3. 只有用户核对并主动确认后才调用一次发送方法。**离散操作**返回空串表示已提交，非空为本地拒绝原因。发生拒绝时保留该提示，不能把上次成功的状态当成本次结果。单次控制的返回值另见下表。
4. 按许可键查 `vm.commandStates` 最新一项，缺键表示当前没有可引用的提交。`requestId` 是本地十进制字符串，仅用于本机关联。每次显示都检查当前代次和请求号。失焦、身份变化、换局、断线重连后重新核实条件，禁止自动补发旧操作。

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
| `dartTarget` 改选 | `vm.retargetDartAfterHit(ctx, target, openedAt, hit, unused)` | `retarget` 时核实同次完全开启的比赛已过秒数、命中前哨和未使用改选机会。 |
| `dartGate` | `vm.openDartGate(ctx, target, remaining, cooldownClear)` | 目标用实收编号。剩余机会是整数，冷却解除须另行核实。 |
| `dartLaunch` | `vm.confirmDartLaunch(ctx, previousId, target, openedAt, remainingDarts, checked)` | 保存上一笔请求号，首次传字符串 `"0"`。完全开启的比赛已过秒数与实际余镖都用十进制文本。 |
| `assembly` | `vm.checkAssemblyOrder(ctx, previousId, action, level, checked, paired, timeMs)` → `vm.submitAssemblyOrder(…)` | 保存核对时的全部参数，提交时原样传入。`previousId` 取上笔装配请求号字符串，首笔用 `"0"`。`start`、`confirm`、`cancel` 分别发操作 0、1、2，均带实际等级 1～4。 |
| `assembly` 时限 | `vm.reviewAssemblyTiming(ctx, rule, firstMs, secondMs, step)` | 只读核对。同次动作的时间取比赛已用毫秒。 |
| `sentryMode` | `vm.reviewSentryMode(mode)` → `vm.selectSentryMode(ctx, previousId, mode)` | 指挥席 6/106 主动选择 `automatic` 或 `semiAutomatic`。核对有 `error` 就停下。显示 `label`，确认时原样传回 `context`、`previousId` 和 `mode`。查看[方式反馈和附加费](UiData.md#指挥席哨兵方式)。 |

[装配操作](../configs/Permissions.md#重装装配)的 `checked` 代表本次现场条件已核实，`paired` 仅在核实了四级双核心协作时为真。`timeMs` 为十进制字符串，重试填确认失败时刻，战亡取消填战亡时刻，其他情况传空串。确认和取消用当次难度，不能按可选上限或后勤等级代填。查看[本机请求与无编号结果](UiData.md#重装装配的请求与实收)。

重装根窗口还注入 `controller`。可调 `controller.open(name, baud, dataBits, parity, stopBits)` 和 `controller.close()`，用 `controller.busy`、`controller.online`、`controller.status` 了解收数。波特率用十进制文本，校验用 N、O、E。串口按原始分段只读。队内的帧长、校验、静默判据和机端保护待定，程序不会将串口分段直接发送给机器人。

## 回执与限频

- `delivery` 分为 `submitted`、`acknowledged`、`failed`。MQTT 确认只反映传输。`observation` 单独给出 `waiting`、`observed`、`confirmed`、`rejected` 或 `unknown`。`observed` 表示看到了匹配同步，仍须核对归属。`text` 用于直接展示，`detail` 保留原因。
- 哨兵各指令按十进制编号字符串查 `vm.sentryCommandStates`。同编号串行。`resultCode` 缺失时保持未知，显式 0 与缺项须区分。
- `CommonCommand` 下的不同业务共享 10 Hz 上限。`AssemblyCommand`、`RobotPerformanceSelectionCommand`、`DartCommand` 和 `SentryCtrlCommand` 各自按整条 Topic 限制为 10 Hz。当前指挥标记提交按枪手来源保持至少 500 ms 间隔。`CustomControl` 另走重装控制调度。UI 不要另建补发队列。
- 客户端从最早可能生效的时刻起观察 3 秒，`delayRemainingSeconds` 归零后仍要等实收。超时保留未知结果，请先查询官方记录。不可依据超时推断扣费、复活、开闸或物理发射。
- 从 `libs/presentation/ClientViewModel.h` 查调用签名，在 `libs/application/SessionActions.cpp` 查许可和提交入口，在 `SessionCommands.cpp` 查限频与回执，在 `libs/protocol` 查编码。重装单次输入见 `HeavyControlInput.cpp`，分席操作参考 `apps/client/qml/components`。
