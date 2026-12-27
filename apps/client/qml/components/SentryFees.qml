import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

ColumnLayout {
  id: root
  required property ClientViewModel viewModel

  // 价格和条件来自同一席位的会话。这里只选择要显示哪段说明。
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
      return viewModel.sentryHealTotal + " 实际方式和哨兵许可未知，不发送指令。"
    default:
      const comparison = viewModel.sentryPostureChecks[commandId] ?? ""
      return comparison + command.model[command.currentIndex].detail
        + " 实际方式未知，仅比较附加费，不发送指令。"
    }
  }

  function resetDraft()
  {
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
      Component.onCompleted: root.resetDraft()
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
}
