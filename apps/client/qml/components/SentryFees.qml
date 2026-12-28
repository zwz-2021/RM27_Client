import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

ColumnLayout {
  id: root
  required property ClientViewModel viewModel

  readonly property string accessError: viewModel.sentryReading.interventionError ?? "等待指挥席身份"
  readonly property bool selected: command.currentIndex >= 0
  readonly property bool canVerify: compare.checked && selected && !accessError
  readonly property bool needsCost: selected && command.model[command.currentIndex].needsCost
  readonly property var selectedState: selected ? viewModel.sentryCommandStates[command.currentValue] : null
  readonly property bool posture: selected && command.model[command.currentIndex].posture
  readonly property var timing: posture && compare.checked && viewModel.draftContext
                                ? viewModel.reviewSentryTiming(command.currentValue, postureMs.text,
                                                             poweredMs.text, sinceSwitchMs.text)
                                : ({})
  readonly property bool timingBlocked: !!timing.error || !!timing.blocked
  readonly property string syncedMode: viewModel.sentryReading.modeReport?.comparableMode ?? ""
  property string verifiedMode: ""
  onSyncedModeChanged: clearConfirmation()
  onAccessErrorChanged: clearConfirmation()
  property string refusal: ""

  // 确认只用于这一次点击，更换参数或折叠面板后须重新核对。
  function costDetail()
  {
    if (!selected) {
      return ""
    }
    const commandId = command.currentValue
    switch (commandId) {
    case ClientViewModel.SentryOrdinaryAmmo:
    case ClientViewModel.SentryRemoteAmmo:
      return viewModel.sentryAmmoTotals[commandId] ?? ""
    case ClientViewModel.SentryRemoteHeal:
      return viewModel.sentryHealTotal + " 请核对脱战状态与哨兵许可。"
    default:
      const comparison = viewModel.sentryPostureChecks[commandId] ?? ""
      return comparison + command.model[command.currentIndex].detail
        + " 仅按实际方式收取相应附加费。"
    }
  }

  function clearConfirmation()
  {
    verifiedMode = ""
    refusal = ""
  }

  function clearTiming()
  {
    postureMs.clear()
    poweredMs.clear()
    sinceSwitchMs.clear()
  }

  function submit()
  {
    if (!canVerify || !verifiedMode) return
    const mode = verifiedMode
    const amount = needsCost ? cost.text : ""
    clearConfirmation()
    cost.clear()
    if (posture) {
      // 读数仅对应本次核对的目标，切换姿态后不能沿用另一种强化累计。
      refusal = viewModel.sendSentryPosture(viewModel.draftContext, command.currentValue, mode,
                                            mode.length > 0, postureMs.text, poweredMs.text, sinceSwitchMs.text)
      if (!refusal) {
        clearTiming()
      }
    } else {
      refusal = viewModel.sendSentryControl(viewModel.draftContext, command.currentValue,
                                            mode, amount, mode.length > 0)
    }
  }

  function clearOrder()
  {
    clearConfirmation()
    cost.clear()
    clearTiming()
    command.currentIndex = -1
  }

  function resetDraft()
  {
    compare.checked = false
    clearOrder()
  }

  Connections {
    target: root.viewModel
    function onDraftContextChanged()
    {
      root.resetDraft()
    }
  }

  component FeeLabel: Label {
    Accessible.id: objectName
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    wrapMode: Text.Wrap
  }

  FeeLabel {
    objectName: "sentryStock"
    Accessible.name: text
    text: root.viewModel.sentryStockText
  }
  RowLayout {
    Button {
      id: compare
      objectName: "sentryCompareButton"
      Accessible.id: objectName
      checkable: true
      text: checked ? "收起干预费用" : "核对干预费用"
      onCheckedChanged: if (!checked) root.clearOrder()
    }
    ComboBox {
      id: command
      visible: compare.checked
      objectName: "sentryFeeCommand"
      Accessible.id: objectName
      Accessible.name: "待核对的哨兵操作"
      model: root.viewModel.sentryCommands
      currentIndex: -1
      displayText: root.selected ? currentText : "请选择干预指令"
      textRole: "label"
      valueRole: "id"
      implicitContentWidthPolicy: ComboBox.WidestText
      onActivated: {
        cost.clear()
        root.clearTiming()
        root.clearConfirmation()
      }
    }
  }
  FeeLabel {
    objectName: "sentrySurcharge"
    visible: compare.checked
    text: root.viewModel.sentrySurcharge
  }
  FeeLabel {
    objectName: "sentryCostDetail"
    visible: compare.checked && root.selected
    color: "#526078"
    text: root.costDetail()
  }

  FeeLabel {
    objectName: "sentryInterventionHint"
    Accessible.name: text
    visible: compare.checked
    text: root.accessError || (!root.selected ? "请选择本次干预指令，选择后再核对条件。"
          : "请在官方端核对实际方式、增益点、脱战、复活资格或姿态冷却等适用条件。以下确认不改变哨兵方式。")
  }
  component TimingInput: TextField {
    width: 216
    inputMethodHints: Qt.ImhDigitsOnly
    Accessible.id: objectName
    Accessible.name: placeholderText
  }

  FeeLabel {
    visible: compare.checked && root.posture
    text: "填写本局已核实的目标姿态时长，未知项留空。每种强化单独累计，实际效果以裁判同步为准。"
  }
  Flow {
    visible: compare.checked && root.posture
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    spacing: 8
    TimingInput {
      id: postureMs
      objectName: "sentryPostureMs"
      placeholderText: "该姿态累计（毫秒）"
      onTextChanged: root.clearConfirmation()
    }
    TimingInput {
      id: poweredMs
      objectName: "sentryPoweredMs"
      placeholderText: "该姿态强化累计（毫秒）"
      onTextChanged: root.clearConfirmation()
    }
    TimingInput {
      id: sinceSwitchMs
      objectName: "sentrySinceSwitchMs"
      placeholderText: "距上次切换生效（毫秒）"
      onTextChanged: root.clearConfirmation()
    }
  }
  FeeLabel {
    objectName: "sentryTimingReview"
    visible: compare.checked && root.posture && text.length > 0
    Accessible.name: text
    color: root.timingBlocked ? "#8b3b0f" : "#29486b"
    text: root.timing.error || ((root.timing.text ?? "") + (root.timing.blocked ? "。当前时限不允许切换。" : ""))
  }
  TextField {
    id: cost
    Layout.fillWidth: true
    visible: root.canVerify && root.needsCost
    objectName: "sentryBaseCoins"
    Accessible.id: objectName
    Accessible.name: "现场核对的操作原价"
    placeholderText: "实际操作原价（金币，不含干预附加费）"
    onTextChanged: root.clearConfirmation()
  }
  Flow {
    Layout.fillWidth: true
    visible: root.canVerify
    enabled: !root.timingBlocked
    spacing: 8
    Button {
      objectName: "verifyAutomatic"
      Accessible.id: objectName
      text: root.verifiedMode === "automatic" ? "已核对 · 自动" : "核对为自动且条件满足"
      enabled: !root.syncedMode || root.syncedMode === "automatic"
      onClicked: root.verifiedMode = "automatic"
    }
    Button {
      objectName: "verifySemiAutomatic"
      Accessible.id: objectName
      text: root.verifiedMode === "semiAutomatic" ? "已核对 · 半自动" : "核对为半自动且条件满足"
      enabled: !root.syncedMode || root.syncedMode === "semiAutomatic"
      onClicked: root.verifiedMode = "semiAutomatic"
    }
    Button {
      objectName: "sendSentryControl"
      Accessible.id: objectName
      text: "确认干预 · " + command.currentText
      enabled: root.verifiedMode.length > 0 && (!root.needsCost || cost.text.length > 0)
      onClicked: root.submit()
    }
  }
  FeeLabel {
    objectName: "sentryControlRefusal"
    visible: compare.checked && text.length > 0
    color: "#8B3B0F"
    text: root.refusal
  }
  FeeLabel {
    objectName: "sentryControlProgress"
    Accessible.name: text
    visible: compare.checked && root.selected
    text: root.selectedState ? command.currentText + " · " + root.selectedState.text : "此指令尚未提交"
  }

  onVisibleChanged: if (!visible) resetDraft()
  Component.onCompleted: resetDraft()
}
