import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import RM27.Client 1.0

ColumnLayout {
  id: root
  required property ClientViewModel viewModel
  property var healOrder: null
  property string healError: ""

  function clearDrafts()
  {
    healOrder = null
    healError = ""
  }

  function reviewHeal()
  {
    const review = viewModel.reviewRemoteHeal()
    healOrder = review.error ? null : review
    healError = review.error || ""
  }

  function sendHeal()
  {
    const order = healOrder
    healOrder = null
    if (order) {
      healError = viewModel.requestRemoteHeal(order.context, order.coins)
    }
  }

  onVisibleChanged: if (!visible) clearDrafts()

  Connections {
    target: root.viewModel

    function onDraftContextChanged()
    {
      root.clearDrafts()
    }

    function onRemoteHealChanged()
    {
      // 报价、血量或许可变化都要求重新核对，不能替换操作手已确认的金额。
      root.healOrder = null
    }

    function onHeavyBalanceChanged()
    {
      root.healOrder = null
    }
  }

  component ResourceLine: Label {
    Accessible.id: objectName
    Accessible.name: text
    textFormat: Text.PlainText
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    wrapMode: Text.Wrap
  }

  ResourceLine {
    objectName: "heavyRemoteHeal"
    text: "远程回血 · " + root.viewModel.remoteHealText
  }
  Flow {
    Layout.fillWidth: true
    Layout.minimumWidth: 0
    spacing: 8
    Button {
      objectName: "reviewRemoteHeal"
      Accessible.id: objectName
      text: "核对远程回血"
      enabled: !root.healOrder
      onClicked: root.reviewHeal()
    }
    Button {
      objectName: "submitRemoteHeal"
      Accessible.id: objectName
      enabled: !!root.healOrder
      text: root.healOrder ? "确认回血 · " + root.healOrder.coins + " 金币" : "确认远程回血"
      onClicked: root.sendHeal()
    }
  }
  ResourceLine {
    objectName: "remoteHealRefusal"
    visible: text.length > 0
    text: root.healError
    color: "#8B3B0F"
  }
  ResourceLine {
    objectName: "remoteHealProgress"
    visible: text.length > 0
    text: root.viewModel.commandStates.remoteHeal?.text ?? ""
  }
}
