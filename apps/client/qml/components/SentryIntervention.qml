import QtQuick
import QtQuick.Layouts
import RM27.Client 1.0
import "Theme.js" as Theme

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  required property var operation
  readonly property var reading: viewModel.sentryReading
  readonly property var request: viewModel.sentryCommandStates[String(operation.id)]
  readonly property string accessError: reading.interventionError ?? "请等待本席有效身份。"
  readonly property string syncedMode: reading.modeReport?.comparableMode ?? ""
  readonly property bool posture: operation.posture === true
  readonly property var times: posture ? timing.confirmed : null
  readonly property bool checkingTimes: posture && !times && !submitted
  readonly property bool ammo: operation.minimumRounds !== undefined
  readonly property bool heal: operation.id === ClientViewModel.SentryRemoteHeal
  readonly property string baseInput: operation.needsCost ? cost.text : ""
  readonly property string action: operation.label ?? ""
  readonly property string confirmation: operation.respawn
                                         ? (operation.needsCost ? "确认付费复活" : "确认复活")
                                         : "确认" + (operation.name ?? "")
  readonly property string feeHint: {
    if (posture)
      return times?.hint ?? ""
    if (operation.respawn)
      return "零血量不能证明已取得复活资格。请核对官方端。"
    if (heal)
      return "成功后 " + (reading.healDelaySeconds ?? "—") + " 秒生效，以官方实际结果为准。"
    if (operation.id === ClientViewModel.SentryRemoteAmmo)
      return "指令不带发数，成功后 " + operation.delaySeconds + " 秒生效。"
    return "指令不带发数，实际发数须核实。"
  }
  readonly property string conditionText: {
    if (posture)
      return operation.poweredPosture ? "已核实冷却和本局强化余量" : "已核实当前姿态与切换冷却"
    if (operation.respawn)
      return operation.needsCost ? "已核实付费复活资格与原价" : "已核实复活进度及资格"
    if (heal)
      return "已核实哨兵脱战且可远程回血"
    if (operation.id === ClientViewModel.SentryRemoteAmmo)
      return "已核实脱战、补弹资格与原价"
    return "已核实兑换增益点激活及原价"
  }
  property string mode: ""
  property string refusal: ""
  property var submitted: null
  signal back()
  spacing: 8

  readonly property var quote: {
    if (accessError || !mode || reading.health === undefined || request?.observation === "waiting")
      return {}
    return viewModel.reviewSentryControl(operation.id, mode, baseInput)
  }
  readonly property string blocker: accessError
                                   || (request?.observation === "waiting" ? "上次同号指令仍在等待同步。" : "")
                                   || (reading.health === undefined ? "请等待有效的己方哨兵血量。" : "")
                                   || (!mode ? "请在官方端核对当前控制方式。" : "")
                                   || quote.error || ""
  readonly property bool allowed: !submitted && !checkingTimes && !blocker && quote.totalCoins !== undefined

  // 任一已核对的金额、读数或本机请求改变都需重新确认。方式实收不会替操作手勾选。
  readonly property string terms: [mode, baseInput, reading.health, quote.context, quote.previousId,
                                    quote.balance, quote.baseCoins, quote.surchargeCoins, blocker].join("|")
  onTermsChanged: {
    conditions.checked = false
    refusal = ""
  }
  onTimesChanged: mode = ""
  onSyncedModeChanged: mode = ""
  onAccessErrorChanged: mode = ""

  function submit() {
    if (!allowed || !conditions.checked)
      return
    conditions.checked = false
    const checked = viewModel.reviewSentryControl(operation.id, mode, baseInput)
    if (checked.error || checked.context !== quote.context || checked.previousId !== quote.previousId
        || checked.totalCoins !== quote.totalCoins || checked.balance !== quote.balance) {
      refusal = checked.error || "费用或本机申请已变化，请重新核对。"
      return
    }
    const error = posture
      ? viewModel.sendSentryPosture(checked.context, operation.id, mode, true,
                                    times.postureMs, times.poweredMs, times.sinceSwitchMs)
      : viewModel.sendSentryControl(checked.context, operation.id, mode, baseInput, true)
    // 报文可能在核对后到达。撤回方式和资格确认，保留原价供复核，不自动补发。
    if (error) {
      mode = ""
      refusal = "本次未发送  ·  " + error + " 请重新核实方式和条件。"
      return
    }
    submitted = checked
  }

  TaskValue {
    caption: "己方哨兵 " + (root.viewModel.draftField.sentryId ?? "—")
    value: root.submitted ? "已提交" : root.action
    ink: Theme.aqua
  }
  SentryTimingReview {
    id: timing
    Layout.fillWidth: true
    visible: root.checkingTimes
    viewModel: root.viewModel
    operation: root.operation
    accessError: root.accessError
  }
  ColumnLayout {
    Layout.fillWidth: true
    visible: !root.submitted && !root.checkingTimes
    spacing: 8
    TaskValue {
      caption: "血量 / 金币"
      value: (root.reading.health ?? "—") + "  /  " + (root.reading.balance ?? "—")
    }
    TaskValue { caption: "实收方式"; value: root.reading.modeReport?.text ?? "等待同步" }
    RowLayout {
      Layout.fillWidth: true
      spacing: 8
      GlassButton {
        objectName: "verifySentryAuto"
        Layout.fillWidth: true
        text: "核实为自动"
        enabled: !root.accessError && (!root.syncedMode || root.syncedMode === "automatic")
        selected: root.mode === "automatic"
        onClicked: root.mode = selected ? "" : "automatic"
      }
      GlassButton {
        objectName: "verifySentrySemi"
        Layout.fillWidth: true
        text: "核实为半自动"
        enabled: !root.accessError && (!root.syncedMode || root.syncedMode === "semiAutomatic")
        selected: root.mode === "semiAutomatic"
        onClicked: root.mode = selected ? "" : "semiAutomatic"
      }
    }
    Rectangle { Layout.fillWidth: true; height: 1; color: Theme.rule }
    TaskValue {
      visible: root.ammo
      caption: "17 mm 最小档"
      value: (root.operation.minimumRounds ?? "—") + " 发 / " + (root.operation.minimumCoins ?? "—") + " 金币"
    }
    GlassField {
      id: cost
      objectName: "sentryOrderBase"
      Accessible.name: "核实原价，整金币"
      visible: root.operation.needsCost === true
      enabled: !root.accessError
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      inputMethodHints: Qt.ImhDigitsOnly
      placeholderText: "现场原价（不含附加费）"
    }
    TaskValue {
      caption: "基础费 + 附加费"
      value: (root.quote.baseCoins ?? (root.heal ? root.reading.healBaseCoins : undefined) ?? "—") + " + "
             + (root.quote.surchargeCoins ?? "—")
    }
    TaskValue {
      caption: "预计合计"
      value: (root.quote.totalCoins ?? "—") + " 金币"
      ink: root.allowed ? Theme.aqua : Theme.muted
    }
    TaskText {
      text: root.refusal || root.blocker || root.feeHint
      color: root.refusal || root.blocker ? Theme.amber : Theme.muted
      font.pixelSize: 14
    }
    GlassCheck {
      id: conditions
      objectName: "sentryConditions"
      Layout.fillWidth: true
      Layout.minimumWidth: 0
      enabled: root.allowed
      text: root.conditionText
    }
    GlassButton {
      objectName: "confirmSentryOrder"
      Layout.fillWidth: true
      text: root.confirmation + (root.allowed && root.width >= 215
              ? "  ·  " + root.quote.totalCoins + " 金币" : "")
      highlighted: true
      enabled: root.allowed && conditions.checked
      onClicked: root.submit()
    }
  }
  ColumnLayout {
    visible: !!root.submitted
    Layout.fillWidth: true
    spacing: 10
    TaskValue { caption: "提交时估价"; value: (root.submitted?.totalCoins ?? "—") + " 金币" }
    CommandReceipt { command: root.request; actionText: root.action }
    TaskText {
      visible: root.request?.observation !== "observed"
      text: "按指令号比对，同号回报不能证明由本机触发。"
      color: Theme.muted
      font.pixelSize: 14
    }
  }
  RowLayout {
    Layout.fillWidth: true
    spacing: 8
    GlassButton {
      objectName: "reviseSentrySwitch"
      Layout.fillWidth: true
      text: "重核时长"
      visible: !!root.times && !root.submitted
      onClicked: timing.confirmed = null
    }
    GlassButton {
      objectName: "backFromSentryOrder"
      Layout.fillWidth: true
      text: root.submitted ? "返回哨兵" : "放弃并返回"
      onClicked: root.back()
    }
  }
}
