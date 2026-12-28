import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

ColumnLayout {
  id: root
  required property ClientViewModel viewModel

  readonly property string accessError: viewModel.operationAccessError("sentryControl")
  readonly property bool needsCost: command.currentIndex >= 0 && command.model[command.currentIndex].needsCost
  readonly property var selectedState: viewModel.sentryCommandStates[command.currentValue]
  property string verifiedMode: ""
  property string refusal: ""

  // 确认只用于这一次点击，更换参数或折叠面板后须重新核对。
  function costDetail()
  {
    if (command.currentIndex < 0) {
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

  function submit()
  {
    const mode = verifiedMode
    const amount = needsCost ? cost.text : ""
    clearConfirmation()
    cost.clear()
    refusal = viewModel.sendSentryControl(viewModel.draftContext, command.currentValue,
                                          mode, amount, mode.length > 0)
  }

  function resetDraft()
  {
    clearConfirmation()
    cost.clear()
    compare.checked = false
    command.currentIndex = command.indexOfValue(ClientViewModel.SentryAttack)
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
      onCheckedChanged: {
        if (!checked) {
          cost.clear()
          root.clearConfirmation()
        }
      }
    }
    ComboBox {
      id: command
      visible: compare.checked
      objectName: "sentryFeeCommand"
      Accessible.id: objectName
      Accessible.name: "待核对的哨兵操作"
      model: root.viewModel.sentryCommands
      textRole: "label"
      valueRole: "id"
      implicitContentWidthPolicy: ComboBox.WidestText
      onActivated: {
        cost.clear()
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
    visible: compare.checked
    color: "#526078"
    text: root.costDetail()
  }

  FeeLabel {
    visible: compare.checked
    text: root.accessError || "请在官方端核对实际方式、增益点、脱战、复活资格或姿态冷却等适用条件。以下确认不改变哨兵方式。"
  }
  TextField {
    id: cost
    Layout.fillWidth: true
    visible: compare.checked && !root.accessError && root.needsCost
    objectName: "sentryBaseCoins"
    Accessible.id: objectName
    Accessible.name: "现场核对的操作原价"
    placeholderText: "实际操作原价（金币，不含干预附加费）"
    onTextChanged: root.clearConfirmation()
  }
  Flow {
    Layout.fillWidth: true
    visible: compare.checked && !root.accessError
    spacing: 8
    Button {
      objectName: "verifyAutomatic"
      Accessible.id: objectName
      text: root.verifiedMode === "automatic" ? "已核对 · 自动" : "核对为自动且条件满足"
      onClicked: root.verifiedMode = "automatic"
    }
    Button {
      objectName: "verifySemiAutomatic"
      Accessible.id: objectName
      text: root.verifiedMode === "semiAutomatic" ? "已核对 · 半自动" : "核对为半自动且条件满足"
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
    visible: compare.checked
    text: root.selectedState ? command.currentText + " · " + root.selectedState.text : "此指令尚未提交"
  }

  onVisibleChanged: if (!visible) clearConfirmation()
  Component.onCompleted: resetDraft()
}
